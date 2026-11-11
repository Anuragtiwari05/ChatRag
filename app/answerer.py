# answerer.py
# Job of this file: turn retrieved chunks into a written answer with citations.
# This is the only place in the project where an LLM writes the final text.
# (guardrails.py also calls Gemini, but only to judge an answer, not to write one.)
#
# The flow is split in three steps, so the normal answer and the streamed answer share
# every guardrail and cannot drift apart:
#
#   prepare_answer()  input guardrail -> rewrite the question into the document's language
#                     -> retrieve + rerank -> distance threshold -> build the prompt.
#                     Returns a ready prompt, or a refusal (nothing is generated).
#   generate          Gemini writes the answer: all at once (answer_question) or piece by
#                     piece (answer_question_stream).
#   finish_answer()   split off the citations -> output guardrail (fake citation check +
#                     groundedness judge) -> the final answer, or a safe refusal.
#
# The model writes the answer text first and, on a last line, its citations:
#     ...the answer...
#     @@CITATIONS@@ Page 4; Page 9
# That keeps the text free of "(Page 4)" clutter and still lets the guardrail check every
# citation against the chunks that were really retrieved.

import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Callable

from google import genai
from google.genai import errors, types

from app.config import GEMINI_API_KEY, CHAT_MODEL, GEMINI_TIMEOUT_SECONDS, TOP_K
from app.i18n import noun, refusal_text, reply_language, unverified_answer
from app.language import rewrite_for_search
from app.locations import (
    CITATION_EXAMPLE,
    SOURCE_NOUN,
    extract_cited_locations,
    sort_key,
    strip_inline_citations,
)
from app.retriever import retrieve
from app.guardrails import check_input, check_output, REFUSAL_PREFIX   # input + output guardrails
from app.store import get_source_info

# observe marks functions as steps, get_client lets us add extra details
from langfuse import observe, get_client

logger = logging.getLogger(__name__)

# The timeout is in milliseconds. Without it a stuck request would wait forever.
client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_SECONDS * 1000),
)
langfuse = get_client()   # Langfuse client (reads keys from .env)

# A chunk returned by the retriever: {"text", "location", "distance", ...}
Hit = dict[str, Any]

# Anything further away than this, we treat as "not in the document".
# Chosen from real measurements: answerable questions came back around
# 0.70 to 0.76, the France question came back at 1.03 and above.
DISTANCE_THRESHOLD = 0.95

# Judge verdicts turned into numbers for the Langfuse "groundedness" score
GROUNDEDNESS_SCORES = {"supported": 1.0, "partial": 0.5, "unsupported": 0.0}

CITES_MARKER = "@@CITATIONS@@"
_MARKER_RE = re.compile(r"@@\s*CITATIONS\s*@@", re.IGNORECASE)

# How the reply language is asked for. "auto" follows the question.
LANGUAGE_RULES = {
    "auto": "Reply in the same language and script as the QUESTION: English, Hindi in Devanagari, "
            "or Hinglish (Hindi in Roman letters).",
    "english": "Reply in English.",
    "hindi": "Reply in Hindi, written in Devanagari script.",
    "hinglish": "Reply in Hinglish: Hindi written in Roman (English) letters, the way people text "
                'in India, for example "Is video mein main point kya hai?".',
}


def build_system_prompt(source: str, language: str, reply_lang: str) -> str:
    kind = SOURCE_NOUN[source]
    example = CITATION_EXAMPLE[source]
    return f"""You are a question answering assistant for a {kind}.

Rules:
1. Answer ONLY using the context below. Never use outside knowledge. The context may be in a
   different language than the question: read it, and answer from it.
2. {LANGUAGE_RULES[language]} Keep names, technical terms, product names and numbers exactly as
   they appear in the context.
3. If the context does not contain the answer, write one short sentence saying so in the reply
   language (for example: "{refusal_text(source, reply_lang)}") and end with the line:
   {CITES_MARKER} NOT_FOUND
4. Write the answer in Markdown:
   - Start with a direct answer in one or two sentences.
   - Then structure the rest to fit the question: bullet points ("- ") for lists, short bold
     labels for grouped items (for example "**Programming:** Python, SQL"), a Markdown table
     when comparing things, and short paragraphs for explanations.
   - Put every list item on its own line. Never merge a list into one paragraph.
   - Do NOT write locations such as ({example}) inside the answer text.
5. After the answer, on a new last line, write exactly {CITES_MARKER} followed by every location
   you used, exactly as it is labelled in the context, separated by semicolons. Example:
   {CITES_MARKER} {example}; {example}
   A block labelled [summary] is an overview of the whole {kind}: cite it as "summary".
   Never translate the location labels.
6. Do not guess, do not pad, do not apologise. Be direct.
7. If the context partly answers it, give what is there and say what is missing.
"""


def build_context(hits: list[Hit]) -> str:
    """
    Turns the list of chunks into one labelled block of text.
    The location labels are what make citation possible: the model can only
    cite a page, timestamp or section if we actually show it one.
    """
    parts = []
    for hit in hits:
        parts.append(f"[{hit['location']}]\n{hit['text']}")
    return "\n\n---\n\n".join(parts)


@dataclass
class Prepared:
    """Everything needed to generate and check one answer."""
    question: str
    source: str
    reply_lang: str            # the concrete language, for the fixed sentences
    prompt: str
    context: str
    context_locations: list[str]


def refused(answer: str) -> dict[str, Any]:
    """Builds the result for a question we chose not to answer."""
    return {"answer": answer, "sources": [], "rejected": True}


def prepare_answer(
    question: str,
    source: str,
    language: str,
    use_rerank: bool = True,
    use_guardrails: bool = True,
) -> Prepared | dict[str, Any]:
    """
    use_rerank and use_guardrails exist only so evaluate_auto.py can measure what each one
    adds. The app always uses the defaults (both on). With use_guardrails off, the input check
    and the distance threshold are skipped; the output check is skipped in finish_answer.

    Steps 1 to 4 of the flow. Returns a refusal dict when nothing should be generated
    (blocked question, or nothing relevant in the source), otherwise a Prepared.
    Runs inside the caller's Langfuse span.
    """
    reply_lang = reply_language(question, language)

    # Defence 0: input guardrail. Runs before anything else,
    # so a blocked question costs no embedding, rerank or LLM call.
    check = check_input(question, reply_lang) if use_guardrails else {"allowed": True}
    if not check["allowed"]:
        langfuse.update_current_span(
            metadata={"status": "blocked", "reason": check["reason"], "source": source}
        )
        return refused(check["message"])

    # Search in the document's own language. The original question is still what gets answered.
    info = get_source_info(source)
    doc_lang = info["language"] if info else "english"
    search_question = rewrite_for_search(question, doc_lang)
    hits = retrieve(search_question, source=source, use_rerank=use_rerank)
    if not use_rerank:
        hits = hits[:TOP_K]   # vector search only: the same number of chunks reach the model

    # Defence 1: drop anything too far away to be relevant.
    # This runs before any LLM call, so a bad question costs nothing.
    relevant = [h for h in hits if h["distance"] < DISTANCE_THRESHOLD] if use_guardrails else hits

    langfuse.update_current_span(metadata={
        "source": source, "language": language, "reply_language": reply_lang,
        "document_language": doc_lang, "search_question": search_question,
    })

    if not relevant:
        # Mark this run as rejected so it's easy to spot in Langfuse
        langfuse.update_current_span(metadata={"status": "rejected", "source": source})
        return refused(refusal_text(source, reply_lang))

    context = build_context(relevant)
    context_locations = sorted({h["location"] for h in relevant}, key=sort_key)

    # Defence 2: instructions telling the model to stay inside the context.
    prompt = (
        f"{build_system_prompt(source, language, reply_lang)}\n\nCONTEXT:\n{context}"
        f"\n\nQUESTION: {question}\n\nANSWER:"
    )
    return Prepared(question, source, reply_lang, prompt, context, context_locations)


def parse_answer_text(raw: str, source: str) -> tuple[str, list[str], bool]:
    """
    Splits the model's text into (answer, cited locations, not_found).

    The citations come from the last "@@CITATIONS@@" line. Any "(Page 4)" style markers
    that slipped into the text are read as citations too, and removed from the text the
    user sees, because the citation pills already show them.
    """
    matches = list(_MARKER_RE.finditer(raw))
    if matches:
        answer, tail = raw[:matches[-1].start()], raw[matches[-1].end():]
    else:
        answer, tail = raw, ""

    not_found = "not_found" in tail.lower().replace(" ", "_")
    cited = set(extract_cited_locations(answer, source))
    if not not_found:
        for piece in re.split(r"[;\n]", tail):
            if piece.strip():
                cited.update(extract_cited_locations(f"({piece.strip()})", source))

    answer = strip_inline_citations(answer)
    if answer.startswith(REFUSAL_PREFIX):   # an English refusal written without the marker
        not_found = True
    return answer, sorted(cited, key=sort_key), not_found


def record_groundedness(out: dict[str, Any]) -> None:
    """Saves the judge's verdict as a "groundedness" score on the current Langfuse trace."""
    if out["verdict"] not in GROUNDEDNESS_SCORES:
        return
    trace_id = langfuse.get_current_trace_id()
    if trace_id:
        langfuse.create_score(
            name="groundedness",
            value=GROUNDEDNESS_SCORES[out["verdict"]],
            trace_id=trace_id,
            comment=out["reason"] or None,
        )


def finish_answer(prep: Prepared, raw_text: str, use_guardrails: bool = True) -> dict[str, Any]:
    """
    (use_guardrails=False is for evaluate_auto.py only: it skips the output check and reports
    the model's own citations unchecked.)

    The last steps, run on the COMPLETE text (so it works the same after a stream):
    split off the citations, run the output guardrail, return the final result.
    Returns {"answer", "sources": [{"location"}], "rejected"}.
    """
    answer, cited, not_found = parse_answer_text(raw_text, prep.source)

    # The model itself said the answer is not in the source. Report it as a refusal
    # (rejected, no sources) so the UI shows it as "not found", not as an answer.
    if not_found or not answer:
        langfuse.update_current_span(metadata={"status": "model_refused", "source": prep.source})
        return refused(answer or refusal_text(prep.source, prep.reply_lang))

    if not use_guardrails:
        return {
            "answer": answer,
            "sources": [{"location": loc} for loc in cited],
            "rejected": False,
        }

    # Defence 3: output guardrail. A second Gemini call checks
    # that the answer is actually backed by the retrieved chunks.
    out = check_output(prep.question, answer, prep.context, prep.context_locations, cited)

    record_groundedness(out)

    if not out["allowed"]:
        langfuse.update_current_span(metadata={
            "status": "blocked_output",
            "source": prep.source,
            "verdict": out["verdict"],
            "reason": out["reason"],
        })
        return refused(unverified_answer(prep.source, prep.reply_lang))

    # Mark this run as answered, with the judge result and any fake citations
    langfuse.update_current_span(metadata={
        "status": "answered",
        "source": prep.source,
        "verdict": out["verdict"],
        "bad_citations": out["bad_citations"],
    })

    # Fall back to the retrieved locations if the model cited nothing,
    # so the user is never left with no sources at all.
    # Fake citations are removed, so the user only sees real locations.
    real = [loc for loc in cited if loc in prep.context_locations]
    return {
        "answer": answer,
        "sources": [{"location": loc} for loc in (real or prep.context_locations)],
        "rejected": False,
    }


# ======================= Generating: all at once =======================

# as_type="generation" tells Langfuse this step is an LLM call,
# so it shows model name, tokens and cost for it.
# capture_input/output=False because we set them ourselves below
# (the raw Gemini response object is messy to display).
@observe(name="gemini-answer", as_type="generation",
         capture_input=False, capture_output=False)
def generate_with_retry(prompt: str, attempts: int = 3) -> Any:
    """
    Retries on 503 with a growing wait between tries.
    This is exponential backoff: wait 1s, then 2s, then 4s.
    Retrying instantly just adds to the overload you are waiting out.

    Note it catches ServerError only. A bare except would also swallow a 404
    from a wrong model name, retry it pointlessly, and hide a real bug.
    """
    for attempt in range(attempts):
        try:
            response = client.models.generate_content(
                model=CHAT_MODEL,
                contents=prompt,
            )

            # Send the useful details of this LLM call to Langfuse
            usage = response.usage_metadata
            langfuse.update_current_generation(
                model=CHAT_MODEL,
                input=prompt,
                output=response.text,
                usage_details={
                    "input": usage.prompt_token_count if usage else 0,
                    "output": usage.candidates_token_count if usage else 0,
                },
                metadata={"attempts_used": attempt + 1},
            )
            return response

        except errors.ServerError:
            if attempt == attempts - 1:
                raise                      # out of attempts, let it fail properly
            wait = 2 ** attempt            # 1, then 2, then 4 seconds
            logger.warning("Model busy, retrying in %ss...", wait)
            time.sleep(wait)


# This is the top level step. Everything it calls appears nested inside it.
@observe(name="answer-question")
def answer_question(
    question: str,
    source: str = "pdf",
    language: str = "auto",
    use_rerank: bool = True,
    use_guardrails: bool = True,
) -> dict[str, Any]:
    """
    Full question-to-answer flow, searching only the given source
    ("pdf", "youtube" or "article").
    Returns {"answer": str, "sources": list[{"location": str}], "rejected": bool}.
    """
    prep = prepare_answer(question, source, language, use_rerank, use_guardrails)
    if isinstance(prep, dict):
        return prep
    response = generate_with_retry(prep.prompt)
    return finish_answer(prep, response.text or "", use_guardrails)


# ======================= Generating: piece by piece =======================

class CitationSplitter:
    """
    Sits between Gemini's pieces of text and the screen. It passes the answer through
    but holds back the "@@CITATIONS@@ ..." line, which must never be shown.

    Pieces can cut the marker in half ("@" in one, "@CITATIONS@@" in the next), so a
    trailing "@" run that could still turn into the marker is kept back until it is clear.
    """

    def __init__(self) -> None:
        self.pending = ""
        self.in_tail = False

    def feed(self, text: str) -> str:
        """Takes the next piece, returns the part that is safe to show."""
        if self.in_tail:
            return ""
        buf = self.pending + text
        out = ""
        while buf:
            at = buf.find("@")
            if at == -1:
                out += buf
                buf = ""
                break
            out += buf[:at]
            buf = buf[at:]
            if buf.startswith(CITES_MARKER):
                self.in_tail = True
                buf = ""
                break
            if CITES_MARKER.startswith(buf):
                break                    # might still become the marker: wait for more
            out += buf[0]                # an ordinary "@" (an email address, say)
            buf = buf[1:]
        self.pending = buf
        return out

    def flush(self) -> str:
        """At the end of the stream: whatever was held back and is not the marker."""
        out = "" if self.in_tail else self.pending
        self.pending = ""
        return out


@observe(name="gemini-answer", as_type="generation",
         capture_input=False, capture_output=False)
def stream_generation(
    prompt: str, on_text: Callable[[str], None], cancelled: Callable[[], bool]
) -> str:
    """
    Streams the answer from Gemini, calling on_text(piece) for each piece, and returns the
    complete text. Stops early if cancelled() turns true (the user pressed Stop).
    Retries a busy model (503) only if nothing has been sent yet, because a retry after
    the first piece would repeat text the user already saw.
    """
    parts: list[str] = []
    usage = None
    for attempt in range(3):
        started = False
        try:
            for chunk in client.models.generate_content_stream(
                model=CHAT_MODEL,
                contents=prompt,
                # We pass no tools, so automatic function calling would do nothing but log a warning.
                config=types.GenerateContentConfig(
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)
                ),
            ):
                if cancelled():
                    break
                started = True
                if chunk.usage_metadata:
                    usage = chunk.usage_metadata
                text = chunk.text or ""
                if text:
                    parts.append(text)
                    on_text(text)
            break
        except errors.ServerError:
            if started or attempt == 2:
                raise
            time.sleep(2 ** attempt)

    full = "".join(parts)
    langfuse.update_current_generation(
        model=CHAT_MODEL,
        input=prompt,
        output=full,
        usage_details={
            "input": usage.prompt_token_count if usage and usage.prompt_token_count else 0,
            "output": usage.candidates_token_count if usage and usage.candidates_token_count else 0,
        },
        metadata={"streamed": True, "cancelled": cancelled()},
    )
    return full


# Same name as answer_question, so streamed and normal answers appear as one kind of trace.
@observe(name="answer-question")
def answer_question_stream(
    question: str,
    source: str,
    language: str,
    emit: Callable[[str, dict[str, Any]], None],
    cancelled: Callable[[], bool],
) -> None:
    """
    The streamed version of answer_question. It reports progress by calling
    emit(kind, data) instead of returning:

      "rejected"  nothing was generated (blocked question, or nothing relevant). Final.
      "token"     a piece of the answer text, safe to show
      "done"      the answer passed the output guardrail. data: answer, sources, rejected=False
      "replace"   the answer did NOT pass (or the model said it is not in the source).
                  data: the safe message to show instead, rejected=True

    The guardrail needs the whole answer, so it runs after the last piece. That means a
    reader may briefly see text that is then replaced.
    """
    langfuse.update_current_span(metadata={"streamed": True})

    prep = prepare_answer(question, source, language)
    if isinstance(prep, dict):
        emit("rejected", prep)
        return

    splitter = CitationSplitter()

    def on_text(text: str) -> None:
        safe = splitter.feed(text)
        if safe:
            emit("token", {"text": safe})

    raw = stream_generation(prep.prompt, on_text, cancelled)

    if cancelled():
        langfuse.update_current_span(metadata={"status": "cancelled"})
        return

    rest = splitter.flush()
    if rest:
        emit("token", {"text": rest})

    result = finish_answer(prep, raw)
    emit("replace" if result["rejected"] else "done", result)
