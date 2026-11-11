# evaluate_auto.py
# Automatic evaluation: runs every question in tests/eval_set.json through the real
# pipeline, in one of three configurations, and scores each answer with a Gemini judge.
# (evaluate.py is the older manual version, where you grade each answer yourself.)
#
#   python evaluate_auto.py --setup                    # once: load the three test sources
#   (or just one, if a source failed:  --setup youtube)
#   python evaluate_auto.py --config baseline          # vector search only
#   python evaluate_auto.py --config with-rerank       # + Cohere reranking
#   python evaluate_auto.py --config full              # + guardrails: how the app really runs
#   python evaluate_auto.py --compare                  # side by side table of the three runs
#
# The three configurations (see CONFIGS below):
#   baseline     the top 5 chunks by vector search go straight to the model
#   with-rerank  20 chunks by vector search, Cohere keeps the best 5
#   full         reranking plus every guardrail: the input check, the distance threshold
#                that refuses questions nothing in the source is close to, and the output
#                check (fake citations + groundedness judge). This is the production setup.
# The prompt tells the model to say "not found" in every configuration, so the baseline
# can still refuse; what changes is what is checked around the model.
#
# SAFE TO RUN: it uses its own store (./chroma_eval, set below BEFORE the app is imported),
# so it never touches the documents you loaded in the app. Results go to results_<label>.json.
#
# The judge is a DIFFERENT model from the one that writes the answers (EVAL_JUDGE_MODEL), so a
# model is not grading its own work. It is not a bigger model: the free Gemini plan only allows
# about 20 requests a day on the larger ones, and a run needs about 30 judge calls. It is still an
# LLM and can be wrong. Results are saved after every question, and --resume continues an
# interrupted or partly failed run.

import os

os.environ.setdefault("CHROMA_PATH", "./chroma_eval")   # must happen before any app import

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from google import genai
from google.genai import types
from langfuse import get_client, observe
from pydantic import BaseModel

from app.answerer import DISTANCE_THRESHOLD, finish_answer, generate_with_retry, prepare_answer
from app.article import build_article
from app.chunker import chunk_pages
from app.config import CHAT_MODEL, GEMINI_API_KEY, RERANK_MODEL, RETRIEVE_K, TOP_K
from app.locations import parse_time
from app.main import index_chunks   # the app's own indexing: batching, embedding, language detection
from app.pdf_reader import read_pdf
from app.youtube import ingest_youtube

langfuse = get_client()   # Langfuse client (reads keys from .env). Off when no keys are set.

EVAL_SET = Path("tests/eval_set.json")
JUDGE_MODEL = os.getenv("EVAL_JUDGE_MODEL", "gemini-3.1-flash-lite")

# Each configuration is "which parts of the pipeline are switched on".
CONFIGS: dict[str, dict[str, bool]] = {
    "baseline": {"use_rerank": False, "use_guardrails": False},
    "with-rerank": {"use_rerank": True, "use_guardrails": False},
    "full": {"use_rerank": True, "use_guardrails": True},
}

# A video citation is a chunk's start time, and a chunk is about a minute of speech. So a
# citation counts as matching a moment in the video if the chunk starts up to 75 seconds
# before it, or up to 15 seconds after it.
TIME_BEFORE_SECONDS = 75
TIME_AFTER_SECONDS = 15

# Wait this long between questions: the free Cohere and Gemini plans have per-minute limits.
DEFAULT_PAUSE_SECONDS = 6
SETUP_PAUSE_SECONDS = 65
RETRIES = 4


# ======================= Loading the test set =======================

def load_eval_set() -> dict[str, Any]:
    return json.loads(EVAL_SET.read_text(encoding="utf-8"))


def setup_sources(which: list[str]) -> None:
    """
    Loads the three test sources into the evaluation store (./chroma_eval), replacing
    whatever was there. The PDF and the article come from saved files, so they are identical
    on every machine. The video is processed by the app's real video pipeline.
    """
    sources = load_eval_set()["sources"]
    which = which or ["pdf", "article", "youtube"]

    # The free Gemini plan allows about 100 embedding requests a minute and every chunk is one,
    # so each source is indexed after a pause, and again if the limit is hit anyway.
    def index(source: str, chunks: list[dict[str, Any]], meta: dict[str, str]) -> int:
        time.sleep(SETUP_PAUSE_SECONDS)
        return with_retries(f"index {source}", lambda: index_chunks(source, chunks, meta))

    if "pdf" in which:
        print("PDF ...")
        pages = read_pdf(sources["pdf"]["file"])
        chunks = chunk_pages(pages)
        count = index("pdf", chunks, {"title": Path(sources["pdf"]["file"]).name, "meta": f"{len(pages)} pages"})
        print(f"  {len(pages)} pages, {count} chunks")

    if "article" in which:
        print("Article (a saved copy of the page, read by the app's real extractor) ...")
        html = Path(sources["article"]["file"]).read_bytes()
        article = with_retries("article", lambda: build_article(html, sources["article"]["url"]))
        count = index("article", article.chunks, {
            "title": article.summary["title"], "meta": article.summary["meta"] or "", "url": article.url,
        })
        print(f"  {count} chunks (including the summary chunk)")

    if "youtube" in which:
        print("YouTube video (Gemini watches it: this takes about a minute) ...")
        video = with_retries("video", lambda: ingest_youtube(sources["youtube"]["url"]))
        count = index("youtube", video.chunks, {
            "title": video.summary["title"], "meta": video.summary["meta"] or "", "url": video.url,
        })
        print(f"  {video.summary['title']}: {count} chunks (including the summary chunk)")


# ======================= Running one question =======================

class DailyQuotaExhausted(Exception):
    """A per-DAY free-plan limit was hit. Retrying today is pointless, so the run stops."""


def with_retries(label: str, work: Callable[[], Any]) -> Any:
    """
    Runs work(), retrying when a free-plan rate limit or a busy model gets in the way.
    Waiting time is spent HERE, outside the work, so it never counts as response time.
    """
    for attempt in range(1, RETRIES + 1):
        try:
            return work()
        except Exception as e:
            if "PerDay" in str(e):     # Google's name for a per-day quota, in the error text
                raise DailyQuotaExhausted(f"{label}: {str(e)[:300]}") from e
            if attempt == RETRIES:
                raise
            wait = 20 * attempt
            print(f"    {label}: {type(e).__name__}, retrying in {wait}s ({attempt}/{RETRIES - 1})")
            time.sleep(wait)


@observe(name="eval-question")
def run_pipeline(question: str, source: str, language: str, config: dict[str, bool]) -> dict[str, Any]:
    """
    One question through the real pipeline, step by step, the way answer_question does it.
    Returns the result, the text the model was shown (for the faithfulness check), and how
    long the pipeline took, measured on this attempt only.
    """
    started = time.time()
    prep = prepare_answer(question, source, language, **config)
    if isinstance(prep, dict):                      # refused before generating anything
        result, context = prep, ""
    else:
        response = generate_with_retry(prep.prompt)
        result = finish_answer(prep, response.text or "", config["use_guardrails"])
        context = prep.context
    return {"result": result, "context": context, "seconds": time.time() - started}


# ======================= The judge =======================

class _Judgement(BaseModel):
    accuracy: str            # "correct", "partial" or "wrong"
    accuracy_reason: str
    faithfulness: str        # "supported", "partial" or "unsupported"
    unsupported_claims: list[str]


JUDGE_PROMPT = """You are grading a question answering system. Judge strictly and fairly.

QUESTION:
{question}

REFERENCE ANSWER (written by a human from the source; it is the ground truth):
{expected}

SYSTEM ANSWER:
{answer}

RETRIEVED CONTEXT (the only text the system was able to see):
{context}

Grade two things.

1. accuracy, compared with the REFERENCE ANSWER:
   "correct"  the system answer states all the key facts of the reference. Extra correct detail
              is fine. Wording and formatting do not matter.
   "partial"  it is right but incomplete, or it mixes the right facts with a wrong detail.
   "wrong"    it misses or contradicts the key facts.

2. faithfulness, compared with the RETRIEVED CONTEXT (ignore the reference here):
   "supported"    every factual claim in the system answer is supported by the context.
   "partial"      some claims are supported and some are not.
   "unsupported"  the main claims are not supported by the context.
   List each unsupported claim in unsupported_claims (an empty list when all are supported).

The system answer may be in English, Hindi (Devanagari) or Hinglish (Hindi in Roman letters), and
the reference and context may be in another. Compare meaning, not language. Ignore any
citation markers or labels such as "Page 4".

Reply with JSON only: accuracy, accuracy_reason (one short sentence), faithfulness, unsupported_claims."""

_judge_client = genai.Client(api_key=GEMINI_API_KEY, http_options=types.HttpOptions(timeout=90_000))


def judge(question: str, expected: str, answer: str, context: str) -> dict[str, Any]:
    """Asks the judge model to grade one answer. Raises if the reply is not usable."""
    response = _judge_client.models.generate_content(
        model=JUDGE_MODEL,
        contents=JUDGE_PROMPT.format(question=question, expected=expected, answer=answer, context=context),
        config=types.GenerateContentConfig(
            response_mime_type="application/json", response_schema=_Judgement, temperature=0
        ),
    )
    verdict = _Judgement.model_validate_json(response.text or "")
    if verdict.accuracy not in ("correct", "partial", "wrong"):
        raise ValueError(f"unexpected accuracy {verdict.accuracy!r}")
    if verdict.faithfulness not in ("supported", "partial", "unsupported"):
        raise ValueError(f"unexpected faithfulness {verdict.faithfulness!r}")
    return verdict.model_dump()


def location_matches(cited: list[str], expected: dict[str, Any] | None) -> bool:
    """Does at least one citation match the expected page, section or moment in the video?"""
    if not expected:
        return False
    for label in cited:
        if expected["type"] == "page" and label.startswith("Page "):
            if int(label[5:]) in expected["pages"]:
                return True
        elif expected["type"] == "section" and label.startswith("Section "):
            if int(label[8:]) in expected["sections"]:
                return True
        elif expected["type"] == "time":
            seconds = parse_time(label)
            if seconds is not None and any(
                s - TIME_BEFORE_SECONDS <= seconds <= s + TIME_AFTER_SECONDS for s in expected["seconds"]
            ):
                return True
    return False


def grade(item: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    """Turns one pipeline run into a scored result row."""
    result = run["result"]
    refused = bool(result["rejected"])
    cited = [s["location"] for s in result["sources"]]
    answerable = item["kind"] != "not_in_source"

    row: dict[str, Any] = {
        "id": item["id"],
        "kind": item["kind"],
        "source": item["source"],
        "question": item["question"],
        "expected_answer": item["expected_answer"],
        "answer": result["answer"],
        "refused": refused,
        "citations": cited,
        "seconds": round(run["seconds"], 2),
        "accuracy": None,
        "accuracy_reason": None,
        "faithfulness": None,
        "unsupported_claims": [],
        "citation_match": None,
        "refusal_correct": None,
        "error": None,
    }

    if not answerable:
        row["refusal_correct"] = refused
    else:
        row["citation_match"] = (not refused) and location_matches(cited, item.get("expected_location"))
        if refused:
            row["accuracy"] = "wrong"
            row["accuracy_reason"] = "refused to answer a question that the source can answer"

    if not refused:
        verdict = with_retries("judge", lambda: judge(
            item["question"], item["expected_answer"], result["answer"], run["context"]
        ))
        row["faithfulness"] = verdict["faithfulness"]
        row["unsupported_claims"] = verdict["unsupported_claims"]
        if answerable:
            row["accuracy"] = verdict["accuracy"]
            row["accuracy_reason"] = verdict["accuracy_reason"]
    return row


# ======================= Scores =======================

def pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The five numbers asked for, plus the counts behind them, so none is a mystery."""
    ok = [r for r in rows if not r["error"]]
    answerable = [r for r in ok if r["kind"] != "not_in_source"]
    traps = [r for r in ok if r["kind"] == "not_in_source"]
    answered = [r for r in ok if not r["refused"]]

    counts = {k: sum(1 for r in answerable if r["accuracy"] == k) for k in ("correct", "partial", "wrong")}
    return {
        "questions": len(ok),
        "answerable_questions": len(answerable),
        "not_in_source_questions": len(traps),
        "accuracy_correct_pct": pct(counts["correct"], len(answerable)),
        "accuracy_partial_pct": pct(counts["partial"], len(answerable)),
        "accuracy_wrong_pct": pct(counts["wrong"], len(answerable)),
        "accuracy_counts": counts,
        "faithfulness_supported_pct": pct(sum(1 for r in answered if r["faithfulness"] == "supported"), len(answered)),
        "answers_judged_for_faithfulness": len(answered),
        "citation_accuracy_pct": pct(sum(1 for r in answerable if r["citation_match"]), len(answerable)),
        "refusal_accuracy_pct": pct(sum(1 for r in traps if r["refusal_correct"]), len(traps)),
        "refused_answerable_questions": sum(1 for r in answerable if r["refused"]),
        "avg_seconds": round(sum(r["seconds"] for r in ok) / len(ok), 2) if ok else None,
        "errors": len(rows) - len(ok),
    }


# ======================= Running a whole configuration =======================

def save(path: Path, label: str, config_name: str, rows: list[dict[str, Any]], started: str) -> None:
    payload = {
        "label": label,
        "kind": "auto",
        "config": config_name,
        "switches": CONFIGS[config_name],
        "run_at": started,
        "generator_model": CHAT_MODEL,
        "judge_model": JUDGE_MODEL,
        "rerank_model": RERANK_MODEL,
        "retrieve_k": RETRIEVE_K,
        "top_k": TOP_K,
        "distance_threshold": DISTANCE_THRESHOLD,
        "summary": summarise(rows),
        "results": rows,
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def run_config(config_name: str, label: str, pause: float, resume: bool, only: str) -> None:
    path = Path(f"results_{label}.json")
    items = [q for q in load_eval_set()["questions"] if not only or only in f"{q['source']} {q['kind']} {q['id']}"]
    config = CONFIGS[config_name]

    rows: list[dict[str, Any]] = []
    started = datetime.now().isoformat(timespec="seconds")
    if resume and path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        rows = [r for r in previous["results"] if not r["error"]]
        started = previous["run_at"]
        print(f"Resuming {path}: {len(rows)} questions already done")
    done = {r["id"] for r in rows}

    print(f"\nConfiguration '{config_name}' {config}  ->  {path}")
    try:
        for n, item in enumerate(items, start=1):
            if item["id"] in done:
                continue
            print(f"[{n}/{len(items)}] {item['id']:<11} {item['question'][:70]}")
            try:
                run = with_retries("pipeline", lambda: run_pipeline(
                    item["question"], item["source"], item.get("language", "auto"), config
                ))
                row = grade(item, run)
                flag = ("refused" if row["refused"] else "answered") + (
                    f", {row['accuracy']}, {row['faithfulness']}" if row["accuracy"] or row["faithfulness"] else "")
                print(f"      -> {flag}, cited {row['citations']}, {row['seconds']}s")
            except DailyQuotaExhausted as e:
                print(f"\nSTOPPED: a daily free-plan quota is used up ({e}).\n"
                      f"Results so far are saved. Run again with --resume after the quota resets, "
                      f"or set EVAL_JUDGE_MODEL to a model with more room.")
                break
            except Exception as e:
                print(f"      -> FAILED: {type(e).__name__}: {str(e)[:120]}")
                row = {
                    "id": item["id"], "kind": item["kind"], "source": item["source"],
                    "question": item["question"], "expected_answer": item["expected_answer"],
                    "answer": "", "refused": False, "citations": [], "seconds": 0, "accuracy": None,
                    "accuracy_reason": None, "faithfulness": None, "unsupported_claims": [],
                    "citation_match": None, "refusal_correct": None, "error": f"{type(e).__name__}: {e}",
                }
            rows = [r for r in rows if r["id"] != row["id"]] + [row]
            order = {q["id"]: i for i, q in enumerate(load_eval_set()["questions"])}
            rows.sort(key=lambda r: order[r["id"]])
            save(path, label, config_name, rows, started)   # after EVERY question
            time.sleep(pause)
    finally:
        langfuse.flush()

    s = summarise(rows)
    print(f"\n{config_name}: accuracy {s['accuracy_correct_pct']}% correct / {s['accuracy_partial_pct']}% partial / "
          f"{s['accuracy_wrong_pct']}% wrong | faithfulness {s['faithfulness_supported_pct']}% | "
          f"citations {s['citation_accuracy_pct']}% | refusals {s['refusal_accuracy_pct']}% | "
          f"{s['avg_seconds']}s average | {s['errors']} errors")


# ======================= Comparing runs =======================

def compare(labels: list[str]) -> None:
    runs = [json.loads(Path(f"results_{label}.json").read_text(encoding="utf-8")) for label in labels]
    names = [r["config"] for r in runs]
    s = [r["summary"] for r in runs]
    rows = [
        ("Correct answers", "accuracy_correct_pct", "%"),
        ("Partly correct", "accuracy_partial_pct", "%"),
        ("Wrong answers", "accuracy_wrong_pct", "%"),
        ("Faithful answers", "faithfulness_supported_pct", "%"),
        ("Citation accuracy", "citation_accuracy_pct", "%"),
        ("Refusal accuracy", "refusal_accuracy_pct", "%"),
        ("Answerable questions refused", "refused_answerable_questions", ""),
        ("Average response time", "avg_seconds", " s"),
        ("Errors", "errors", ""),
    ]
    print(f"{'':<32}" + "".join(f"{n:>14}" for n in names))
    for title, key, unit in rows:
        print(f"{title:<32}" + "".join(f"{str(x[key]) + unit:>14}" for x in s))
    print("\nMarkdown table:\n")
    print("| Metric | " + " | ".join(f"`{n}`" for n in names) + " |")
    print("| --- | " + " | ".join("---" for _ in names) + " |")
    for title, key, unit in rows:
        print(f"| {title} | " + " | ".join(f"{x[key]}{unit}" for x in s) + " |")


# ======================= Command line =======================

def main() -> None:
    parser = argparse.ArgumentParser(description="Automatic evaluation of the ChatRag pipeline.")
    parser.add_argument("--setup", nargs="*", metavar="SOURCE", help="load the test sources (all, or e.g. youtube), then stop")
    parser.add_argument("--config", choices=list(CONFIGS), help="which configuration to run")
    parser.add_argument("--label", help="results file label (default: auto-<config>)")
    parser.add_argument("--resume", action="store_true", help="continue a run: only redo missing or failed questions")
    parser.add_argument("--only", default="", help='run only questions whose source, kind or id contains this, e.g. "pdf"')
    parser.add_argument("--pause", type=float, default=DEFAULT_PAUSE_SECONDS, help="seconds between questions")
    parser.add_argument("--compare", nargs="*", metavar="LABEL", help="compare saved runs (default: the three auto-* runs)")
    args = parser.parse_args()

    if args.compare is not None:
        compare(args.compare or [f"auto-{name}" for name in CONFIGS])
    elif args.setup is not None:
        setup_sources(args.setup)
    elif args.config:
        run_config(args.config, args.label or f"auto-{args.config}", args.pause, args.resume, args.only)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
