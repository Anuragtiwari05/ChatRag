# answerer.py
# Job of this file: turn retrieved chunks into a written answer with citations.
# This is the only place in the project where an LLM writes the final text.
# (guardrails.py also calls Gemini, but only to judge an answer, not to write one.)
#
# Full flow of answer_question():
#   input guardrail -> retrieve + rerank -> distance threshold -> Gemini answer
#   -> output guardrail (fake citation check + judge) -> answer with sources
#
# The same flow serves all three sources. What changes is the collection that is
# searched and the kind of location the answer cites: (Page 4), (12:30), (Section 3).

import json
import logging
import time
from typing import Any

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from app.config import GEMINI_API_KEY, CHAT_MODEL, GEMINI_TIMEOUT_SECONDS
from app.locations import (
    CITATION_EXAMPLE,
    SOURCE_NOUN,
    extract_cited_locations,
    sort_key,
    strip_inline_citations,
)
from app.retriever import retrieve
from app.guardrails import check_input, check_output   # input + output guardrails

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


def refusal_text(source: str) -> str:
    """
    The exact refusal line for a source. guardrails.py recognises every refusal
    by its start ("I could not find that in the"), so keep the wording in step.
    """
    return f"I could not find that in the {SOURCE_NOUN[source]}."


def unverified_answer(source: str) -> str:
    """Shown to the user when the output guardrail blocks an answer."""
    return f"I couldn't find a reliable answer to that in the {SOURCE_NOUN[source]}."


class _AnswerOut(BaseModel):
    """What Gemini returns: the answer text, and separately the locations it used."""
    answer: str
    citations: list[str]


def build_system_prompt(source: str) -> str:
    noun = SOURCE_NOUN[source]
    example = CITATION_EXAMPLE[source]
    return f"""You are a question answering assistant for a {noun}.

Reply with JSON: {{"answer": "...", "citations": ["..."]}}

Rules:
1. Answer ONLY using the context below. Never use outside knowledge.
2. If the context does not contain the answer, set "answer" to exactly:
   "{refusal_text(source)}"
   and set "citations" to an empty list.
3. Write "answer" in Markdown:
   - Start with a direct answer in one or two sentences.
   - Then structure the rest to fit the question: bullet points ("- ") for lists, short bold
     labels for grouped items (for example "**Programming:** Python, SQL"), a Markdown table
     when comparing things, and short paragraphs for explanations.
   - Put every list item on its own line. Never merge a list into one paragraph.
   - Do NOT write locations such as ({example}) inside the answer text.
4. Put every location you used in "citations", exactly as it is labelled in the context,
   for example ["{example}"]. A block labelled [summary] is an overview of the whole {noun}:
   cite it as "summary".
5. Do not guess, do not pad, do not apologise. Be direct.
6. If the context partly answers it, give what is there and say what is missing.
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


# as_type="generation" tells Langfuse this step is an LLM call,
# so it shows model name, tokens and cost for it.
# capture_input/output=False because we set them ourselves below
# (the raw Gemini response object is messy to display).
@observe(name="gemini-answer", as_type="generation",
         capture_input=False, capture_output=False)
def generate_with_retry(prompt: str, config: types.GenerateContentConfig, attempts: int = 3) -> Any:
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
                config=config,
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


def parse_answer(raw_text: str, source: str) -> tuple[str, list[str]]:
    """
    Splits Gemini's reply into (answer text, cited locations).

    The citations normally come from the separate "citations" list. If the reply
    was not valid JSON, the whole text is used as the answer and any inline
    "(Page 4)" markers are read as citations. Either way, markers are stripped from
    the text the user sees, because the citation pills already show them.
    """
    try:
        data = json.loads(raw_text)
        answer = str(data["answer"])
        listed = [str(c) for c in data.get("citations") or []]
    except (ValueError, KeyError, TypeError, AttributeError):
        answer, listed = raw_text, []

    cited = set(extract_cited_locations(answer, source))   # inline markers, if any slipped in
    for item in listed:
        cited.update(extract_cited_locations(f"({item})", source))
    return strip_inline_citations(answer), sorted(cited, key=sort_key)


def refused(answer: str) -> dict[str, Any]:
    """Builds the result for a question we chose not to answer."""
    return {"answer": answer, "sources": [], "rejected": True}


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


# This is the top level step. Everything it calls appears nested inside it.
@observe(name="answer-question")
def answer_question(question: str, source: str = "pdf") -> dict[str, Any]:
    """
    Full question-to-answer flow, searching only the given source
    ("pdf", "youtube" or "article").
    Returns {"answer": str, "sources": list[{"location": str}], "rejected": bool}.
    """

    # Defence 0: input guardrail. Runs before anything else,
    # so a blocked question costs no embedding, rerank or LLM call.
    check = check_input(question)
    if not check["allowed"]:
        langfuse.update_current_span(
            metadata={"status": "blocked", "reason": check["reason"], "source": source}
        )
        return refused(check["message"])

    hits = retrieve(question, source=source)

    # Defence 1: drop anything too far away to be relevant.
    # This runs before any LLM call, so a bad question costs nothing.
    relevant = [h for h in hits if h["distance"] < DISTANCE_THRESHOLD]

    if not relevant:
        # Mark this run as rejected so it's easy to spot in Langfuse
        langfuse.update_current_span(metadata={"status": "rejected", "source": source})
        return refused(refusal_text(source))

    context = build_context(relevant)
    context_locations = sorted({h["location"] for h in relevant}, key=sort_key)

    # Defence 2: instructions telling the model to stay inside the context.
    prompt = (
        f"{build_system_prompt(source)}\n\nCONTEXT:\n{context}"
        f"\n\nQUESTION: {question}\n\nANSWER:"
    )

    response = generate_with_retry(
        prompt,
        types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_AnswerOut,
        ),
    )

    answer, cited = parse_answer(response.text or "", source)

    # Defence 3: output guardrail. A second Gemini call checks
    # that the answer is actually backed by the retrieved chunks.
    out = check_output(question, answer, context, context_locations, cited)

    record_groundedness(out)

    # The model itself said the answer is not in the source. Report it as a refusal
    # (rejected, no sources) so the UI shows it as "not found", not as an answer.
    if out["verdict"] == "refusal":
        langfuse.update_current_span(metadata={"status": "model_refused", "source": source})
        return refused(answer)

    if not out["allowed"]:
        langfuse.update_current_span(metadata={
            "status": "blocked_output",
            "source": source,
            "verdict": out["verdict"],
            "reason": out["reason"],
        })
        return refused(unverified_answer(source))

    # Mark this run as answered, with the judge result and any fake citations
    langfuse.update_current_span(metadata={
        "status": "answered",
        "source": source,
        "verdict": out["verdict"],
        "bad_citations": out["bad_citations"],
    })

    # Fall back to the retrieved locations if the model cited nothing,
    # so the user is never left with no sources at all.
    # Fake citations are removed, so the user only sees real locations.
    real = [loc for loc in cited if loc in context_locations]
    return {
        "answer": answer,
        "sources": [{"location": loc} for loc in (real or context_locations)],
        "rejected": False,
    }
