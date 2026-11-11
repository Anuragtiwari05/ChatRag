# tests/run_multilingual.py
# Runs the Hindi and Hinglish questions from tests/questions.py against a RUNNING server,
# through the streaming endpoint, and checks what comes back. Works the same against your
# own machine and against the deployed Render URL.
#
#   python -m tests.run_multilingual                          # server on http://localhost:8000
#   python -m tests.run_multilingual --base http://localhost:8010
#   python -m tests.run_multilingual --base https://your-app.onrender.com --setup
#
# --setup first loads the three documents the questions assume (see tests/questions.py):
# the sample PDF, the YouTube video and the article. Add --skip-video to leave out the
# video (it uses Gemini's daily video allowance). Without --setup the documents must
# already be loaded.
#
# What it checks, for every question:
#   - the reply arrives as a stream: several "token" events, then "done" or "replace"
#   - the reply is written in the asked script (Devanagari for Hindi, Roman for Hinglish)
#   - an answerable question is answered with citations; an out-of-scope one is refused,
#     and the refusal is in Hindi or Hinglish too
# Then it rewrites two summaries in Hindi and Hinglish and checks that the locations
# (Section 3, Page 3 ...) were left alone. Reading the answers is still up to you:
# the expected answer is printed next to each one.

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

from app.i18n import hinglish_word_count, script_ratio
from tests.questions import MULTILINGUAL_QUESTIONS

VIDEO_URL = "https://www.youtube.com/watch?v=aircAruvnKk"
ARTICLE_URL = "https://www.npr.org/2026/11/11/nx-s1-5979080"

passed = 0
failed = 0


def check(ok: bool, label: str) -> bool:
    global passed, failed
    passed += ok
    failed += not ok
    print(f"    {'PASS' if ok else 'FAIL'}  {label}")
    return ok


def read_stream(client: httpx.Client, base: str, body: dict) -> dict:
    """
    Calls /api/ask/stream and collects the events.
    Returns {"events": [(kind, data)], "first_token_s", "total_s", "json": dict or None}.
    """
    started = time.time()
    events: list[tuple[str, dict]] = []
    first_token = None
    with client.stream("POST", f"{base}/api/ask/stream", json=body, timeout=120) as res:
        if res.status_code != 200:
            return {"events": [], "error": f"HTTP {res.status_code}: {res.read().decode('utf-8', 'replace')[:200]}"}
        if "text/event-stream" not in res.headers.get("content-type", ""):
            # Blocked or nothing relevant: a plain JSON reply, nothing was streamed.
            return {"events": [], "json": json.loads(res.read()), "total_s": time.time() - started}
        kind = None
        for line in res.iter_lines():
            if line.startswith("event:"):
                kind = line[6:].strip()
            elif line.startswith("data:") and kind:
                data = json.loads(line[5:].strip())
                events.append((kind, data))
                if kind == "token" and first_token is None:
                    first_token = time.time() - started
                kind = None
    return {"events": events, "first_token_s": first_token, "total_s": time.time() - started, "json": None}


def final_of(result: dict) -> tuple[str, str, list[str], bool]:
    """(how it ended, the final answer text, the citation labels, rejected)."""
    if result.get("json"):
        j = result["json"]
        return "json", j["answer"], [s["location"] for s in j["sources"]], j["rejected"]
    tokens = "".join(d["text"] for k, d in result["events"] if k == "token")
    for kind, data in reversed(result["events"]):
        if kind in ("done", "replace"):
            return kind, data["answer"], [s["location"] for s in data["sources"]], data["rejected"]
        if kind == "error":
            return "error", data["message"], [], True
    return "none", tokens, [], False


def in_script(text: str, script: str) -> bool:
    if script == "devanagari":
        return script_ratio(text) > 0.3
    return script_ratio(text) < 0.05 and hinglish_word_count(text) >= 2


def setup(client: httpx.Client, base: str, pdf: Path, skip_video: bool) -> None:
    print("Loading the documents the questions assume...")
    with pdf.open("rb") as f:
        r = client.post(f"{base}/api/upload", files={"file": (pdf.name, f, "application/pdf")}, timeout=180)
    print(f"  pdf      {r.status_code} {r.text[:90]}")
    r = client.post(f"{base}/api/ingest-url", json={"url": ARTICLE_URL, "source": "article"}, timeout=180)
    print(f"  article  {r.status_code} {(r.json().get('title') or r.json().get('detail'))[:90]}")
    if not skip_video:
        r = client.post(f"{base}/api/ingest-url", json={"url": VIDEO_URL, "source": "youtube"}, timeout=240)
        print(f"  youtube  {r.status_code} {(r.json().get('title') or r.json().get('detail'))[:90]}")
    print()


def run_questions(client: httpx.Client, base: str, skip_video: bool, only: str, pause: float) -> None:
    for item in MULTILINGUAL_QUESTIONS:
        if only and only not in f"{item['source']}/{item['language']}/{item['category']}":
            continue
        time.sleep(pause)   # the free Gemini plan has a per-minute limit
        if skip_video and item["source"] == "youtube":
            print(f"[{item['source']}/{item['language']}] {item['q']}\n    skipped (--skip-video)\n")
            continue
        print(f"[{item['source']} / {item['language']} / {item['category']}] {item['q']}")
        result = read_stream(client, base, {"question": item["q"], "source": item["source"], "language": item["language"]})
        if result.get("error"):
            check(False, result["error"])
            print()
            continue
        how, answer, cites, rejected = final_of(result)
        tokens = sum(1 for k, _ in result["events"] if k == "token")
        print(f"    expected: {item['expected']}")
        print("    answer:   " + answer.replace("\n", "\n              ")[:700])
        print(f"    ended: {how}  |  citations: {cites}  |  {tokens} token events  |  first token "
              f"{(result.get('first_token_s') or 0):.1f}s, total {result['total_s']:.1f}s")

        check(in_script(answer, item["script"]), f"reply is written in {item['script']} script")
        if item["category"] == "out_of_scope":
            check(rejected, "refused (rejected = true)")
            check(not cites, "no citations on a refusal")
        else:
            check(not rejected and how == "done", "answered and passed the guardrail")
            check(len(cites) > 0, "has citations")
            check("(Page" not in answer and "(Section" not in answer, "no inline citation clutter in the text")
            if how == "done":
                check(tokens >= 1, "arrived as a stream (token events, then done)")
        print()


def run_summaries(client: httpx.Client, base: str) -> None:
    print("Summaries in another language")
    for source, language, script in [("article", "hindi", "devanagari"), ("pdf", "hinglish", "roman")]:
        r = client.post(f"{base}/api/summarize", json={"source": source, "language": language}, timeout=240)
        print(f"[{source} -> {language}] HTTP {r.status_code}")
        if r.status_code != 200:
            check(False, r.text[:200])
            continue
        s = r.json()
        print(f"    tldr: {s['tldr'][:220]}")
        print(f"    first key point: {s['key_points'][0]['heading']}  ({s['key_points'][0]['location']})")
        check(in_script(s["tldr"] + " " + s["overview"], script), f"tldr and overview are in {script} script")
        check(list(s) == ["title", "meta", "tldr", "overview", "key_points", "notable_details",
                          "takeaways", "outline", "suggested_questions", "language"], "JSON keys are still the English keys")
        check(s["language"] == language, "summary says which language it is in")
        prefix = "Section " if source == "article" else "Page "
        locs = [o["location"] for o in s["outline"]] + [k["location"] for k in s["key_points"] if k["location"]]
        check(all(loc.startswith(prefix) or loc.replace(":", "").isdigit() for loc in locs) or source == "article",
              "locations still look like 'Page 3' / 'Section 3'")
        if source == "article":
            check(all(o["location"].startswith("Section ") for o in s["outline"]), "outline locations are still 'Section N'")
        print()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://localhost:8000")
    parser.add_argument("--setup", action="store_true", help="load the PDF, article and video first")
    parser.add_argument("--pdf", default="data/sample.pdf")
    parser.add_argument("--skip-video", action="store_true")
    parser.add_argument("--no-summaries", action="store_true")
    parser.add_argument("--only", default="", help='run only questions matching e.g. "pdf/hinglish" or "out_of_scope"')
    parser.add_argument("--pause", type=float, default=0, help="seconds to wait between questions")
    args = parser.parse_args()
    base = args.base.rstrip("/")

    with httpx.Client() as client:
        if args.setup:
            setup(client, base, Path(args.pdf), args.skip_video)
        run_questions(client, base, args.skip_video, args.only, args.pause)
        if not args.no_summaries:
            run_summaries(client, base)

    print(f"{passed} checks passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
