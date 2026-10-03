# answerer.py
# Job of this file: turn retrieved chunks into a written answer with citations.
# This is the only place in the project where an LLM writes text.

import re
import time

from google import genai
from google.genai import errors

from app.config import GEMINI_API_KEY, CHAT_MODEL
from app.retriever import retrieve

client = genai.Client(api_key=GEMINI_API_KEY)

# Anything further away than this, we treat as "not in the document".
# Chosen from real measurements: answerable questions came back around
# 0.70 to 0.76, the France question came back at 1.03 and above.
DISTANCE_THRESHOLD = 0.95


SYSTEM_PROMPT = """You are a document question answering assistant.

Rules:
1. Answer ONLY using the context below. Never use outside knowledge.
2. If the context does not contain the answer, say exactly:
   "I could not find that in the document."
3. Cite the page number for every fact, like this: (page 4)
4. Do not guess, do not pad, do not apologise. Be direct.
5. If the context partly answers it, give what is there and say what is missing.
"""


def build_context(hits):
    """
    Turns the list of chunks into one labelled block of text.
    The page labels are what make citation possible: the model can only
    cite a page number if we actually show it one.
    """
    parts = []
    for hit in hits:
        parts.append(f"[page {hit['page']}]\n{hit['text']}")
    return "\n\n---\n\n".join(parts)


def extract_cited_pages(answer_text):
    """
    Finds every "page N" mentioned in the answer and returns the numbers.

    Why this exists: previously we reported every page we RETRIEVED, which
    meant listing pages the answer never used. A user clicking through to an
    irrelevant page loses trust in the whole system. Report what was USED.
    """
    found = re.findall(r"page (\d+)", answer_text)
    return sorted(set(int(n) for n in found))


def generate_with_retry(prompt, attempts=3):
    """
    Retries on 503 with a growing wait between tries.
    This is exponential backoff: wait 1s, then 2s, then 4s.
    Retrying instantly just adds to the overload you are waiting out.

    Note it catches ServerError only. A bare except would also swallow a 404
    from a wrong model name, retry it pointlessly, and hide a real bug.
    """
    for attempt in range(attempts):
        try:
            return client.models.generate_content(
                model=CHAT_MODEL,
                contents=prompt,
            )
        except errors.ServerError:
            if attempt == attempts - 1:
                raise                      # out of attempts, let it fail properly
            wait = 2 ** attempt            # 1, then 2, then 4 seconds
            print(f"Model busy, retrying in {wait}s...")
            time.sleep(wait)


def answer_question(question):
    """
    Full question-to-answer flow.
    Returns a dict with the answer and the pages it cited.
    """

    hits = retrieve(question)

    # Defence 1: drop anything too far away to be relevant.
    # This runs before any LLM call, so a bad question costs nothing.
    relevant = [h for h in hits if h["distance"] < DISTANCE_THRESHOLD]

    if not relevant:
        return {
            "answer": "I could not find that in the document.",
            "sources": [],
            "rejected": True,
        }

    context = build_context(relevant)

    # Defence 2: instructions telling the model to stay inside the context.
    prompt = f"{SYSTEM_PROMPT}\n\nCONTEXT:\n{context}\n\nQUESTION: {question}\n\nANSWER:"

    response = generate_with_retry(prompt)

    cited = extract_cited_pages(response.text)

    return {
        "answer": response.text,
        # Fall back to the retrieved pages if the model cited nothing,
        # so the user is never left with no sources at all.
        "sources": cited if cited else sorted(set(h["page"] for h in relevant)),
        "rejected": False,
    }