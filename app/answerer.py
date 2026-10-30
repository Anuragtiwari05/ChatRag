# answerer.py
# Job of this file: turn retrieved chunks into a written answer with citations.
# This is the only place in the project where an LLM writes the final text.
# (guardrails.py also calls Gemini, but only to judge an answer, not to write one.)
#
# Full flow of answer_question():
#   input guardrail -> retrieve + rerank -> distance threshold -> Gemini answer
#   -> output guardrail (fake citation check + judge) -> answer with sources

import logging
import re
import time
from typing import Any

from google import genai
from google.genai import errors, types

from app.config import GEMINI_API_KEY, CHAT_MODEL, GEMINI_TIMEOUT_SECONDS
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

# A chunk returned by the retriever: {"text", "page", "distance", ...}
Hit = dict[str, Any]

# Anything further away than this, we treat as "not in the document".
# Chosen from real measurements: answerable questions came back around
# 0.70 to 0.76, the France question came back at 1.03 and above.
DISTANCE_THRESHOLD = 0.95

# Judge verdicts turned into numbers for the Langfuse "groundedness" score
GROUNDEDNESS_SCORES = {"supported": 1.0, "partial": 0.5, "unsupported": 0.0}

# Shown to the user when the output guardrail blocks an answer
UNVERIFIED_ANSWER = "I couldn't find a reliable answer to that in the document."


SYSTEM_PROMPT = """You are a document question answering assistant.

Rules:
1. Answer ONLY using the context below. Never use outside knowledge.
2. If the context does not contain the answer, say exactly:
   "I could not find that in the document."
3. Cite the page number for every fact, like this: (page 4)
4. Do not guess, do not pad, do not apologise. Be direct.
5. If the context partly answers it, give what is there and say what is missing.
"""


def build_context(hits: list[Hit]) -> str:
    """
    Turns the list of chunks into one labelled block of text.
    The page labels are what make citation possible: the model can only
    cite a page number if we actually show it one.
    """
    parts = []
    for hit in hits:
        parts.append(f"[page {hit['page']}]\n{hit['text']}")
    return "\n\n---\n\n".join(parts)


def extract_cited_pages(answer_text: str) -> list[int]:
    """
    Finds every "page N" mentioned in the answer and returns the numbers.

    Why this exists: previously we reported every page we RETRIEVED, which
    meant listing pages the answer never used. A user clicking through to an
    irrelevant page loses trust in the whole system. Report what was USED.
    """
    found = re.findall(r"page (\d+)", answer_text)
    return sorted(set(int(n) for n in found))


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
def answer_question(question: str) -> dict[str, Any]:
    """
    Full question-to-answer flow.
    Returns {"answer": str, "sources": list[int], "rejected": bool}.
    """

    # Defence 0: input guardrail. Runs before anything else,
    # so a blocked question costs no embedding, rerank or LLM call.
    check = check_input(question)
    if not check["allowed"]:
        langfuse.update_current_span(
            metadata={"status": "blocked", "reason": check["reason"]}
        )
        return refused(check["message"])

    hits = retrieve(question)

    # Defence 1: drop anything too far away to be relevant.
    # This runs before any LLM call, so a bad question costs nothing.
    relevant = [h for h in hits if h["distance"] < DISTANCE_THRESHOLD]

    if not relevant:
        # Mark this run as rejected so it's easy to spot in Langfuse
        langfuse.update_current_span(metadata={"status": "rejected"})
        return refused("I could not find that in the document.")

    context = build_context(relevant)
    context_pages = sorted(set(h["page"] for h in relevant))

    # Defence 2: instructions telling the model to stay inside the context.
    prompt = f"{SYSTEM_PROMPT}\n\nCONTEXT:\n{context}\n\nQUESTION: {question}\n\nANSWER:"

    response = generate_with_retry(prompt)

    cited = extract_cited_pages(response.text)

    # Defence 3: output guardrail. A second Gemini call checks
    # that the answer is actually backed by the retrieved chunks.
    out = check_output(question, response.text, context, context_pages, cited)

    record_groundedness(out)

    if not out["allowed"]:
        langfuse.update_current_span(metadata={
            "status": "blocked_output",
            "verdict": out["verdict"],
            "reason": out["reason"],
        })
        return refused(UNVERIFIED_ANSWER)

    # Mark this run as answered, with the judge result and any fake citations
    langfuse.update_current_span(metadata={
        "status": "answered",
        "verdict": out["verdict"],
        "bad_citations": out["bad_citations"],
    })

    return {
        "answer": response.text,
        # Fall back to the retrieved pages if the model cited nothing,
        # so the user is never left with no sources at all.
        # Fake citations are removed, so the user only sees real pages.
        "sources": [p for p in cited if p in context_pages] or context_pages,
        "rejected": False,
    }
