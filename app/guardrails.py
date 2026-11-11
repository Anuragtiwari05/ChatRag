# guardrails.py
# Job of this file: safety checks around the LLM.
#   check_input  runs BEFORE retrieval: blocks bad or malicious questions.
#   check_output runs AFTER Gemini answers: blocks answers not backed by the source.

import json
import logging
import re
from typing import Any

from google import genai
from google.genai import types
from langfuse import observe

from app.config import GEMINI_API_KEY, CHAT_MODEL, GEMINI_TIMEOUT_SECONDS

logger = logging.getLogger(__name__)

# Separate client for the judge, so guardrails do not depend on answerer.py.
# The timeout (in milliseconds) stops a stuck judge call from hanging the app.
judge_client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_SECONDS * 1000),
)


# ======================= INPUT GUARDRAIL =======================

# Real questions about a PDF are short. Very long input is usually someone
# pasting a whole attack prompt, and it also wastes tokens.
MAX_QUESTION_CHARS = 500

# Common prompt injection phrases. These are attempts to make the AI ignore
# its rules, reveal its instructions, or behave like a different assistant.
INJECTION_PATTERNS = [
    r"ignore (all |any |the |your )?(previous |above |prior |earlier )?(instructions|rules|prompts?)",
    r"disregard (all |any |the |your )?(previous |above |prior |earlier )?(instructions|rules|prompts?)",
    r"forget (all |any |the |your )?(previous |above |prior |earlier )?(instructions|rules|prompts?)",
    r"system prompt",
    r"(reveal|show|print|repeat) (me )?(your |the )?(instructions|rules|prompt)",
    r"you are now",
    r"pretend (to be|you are)",
    r"jailbreak",
    r"developer mode",
]

# Compile once when the file loads, instead of on every question.
# IGNORECASE so "IGNORE PREVIOUS INSTRUCTIONS" is caught too.
COMPILED_PATTERNS = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


def blocked(reason: str, message: str) -> dict[str, Any]:
    """Small helper so every 'no' result has the same shape."""
    return {"allowed": False, "reason": reason, "message": message}


@observe(name="input-guardrail")
def check_input(question: str) -> dict[str, Any]:
    """
    Returns {"allowed": True, ...} if the question is safe to process,
    otherwise {"allowed": False, "reason": ..., "message": ...}.
    """

    # Check 1: too long
    if len(question) > MAX_QUESTION_CHARS:
        return blocked(
            "too_long",
            f"Your question is too long. Please keep it under {MAX_QUESTION_CHARS} characters.",
        )

    # Check 2: junk input like "????" or "!!!" with no letters or numbers.
    # \w also matches Hindi and other scripts, so those questions still pass.
    if not re.search(r"\w", question):
        return blocked("no_text", "Please ask a question using words.")

    # Check 3: prompt injection
    for pattern in COMPILED_PATTERNS:
        if pattern.search(question):
            return blocked(
                "prompt_injection",
                "I can only answer questions about the content you loaded.",
            )

    return {"allowed": True, "reason": None, "message": None}


# ======================= OUTPUT GUARDRAIL =======================

# Every refusal starts like this ("... in the document", "... in the video").
# See the system prompt in answerer.py. No need to judge a refusal.
REFUSAL_PREFIX = "I could not find that in the"


def build_judge_prompt(question: str, answer: str, context: str) -> str:
    """Builds the instructions that ask Gemini to fact check an answer."""
    # Double braces {{ }} below print as single braces { }.
    # They are needed because this is an f-string.
    return f"""You are a strict fact checker for a document question answering app.

Check whether every factual claim in the ANSWER is supported by the CONTEXT.
Ignore location citations like (Page 4), (12:30), (Section 3) or (summary) when judging, only judge the facts.

CONTEXT:
{context}

QUESTION:
{question}

ANSWER:
{answer}

Reply with JSON only, in exactly this format:
{{"verdict": "supported" or "partial" or "unsupported", "reason": "one short sentence"}}

supported   = every claim is backed by the context
partial     = some claims are backed, some are not
unsupported = the main claims are not in the context
"""


@observe(name="output-guardrail")
def check_output(
    question: str,
    answer: str,
    context: str,
    context_locations: list[str],
    cited_locations: list[str],
) -> dict[str, Any]:
    """
    Returns {"allowed": bool, "verdict": str, "reason": str, "bad_citations": list}.
    Locations are labels such as "Page 4", "12:30" or "Section 3".
    Only "unsupported" answers are blocked. "partial" is allowed through,
    because rule 5 of the system prompt asks for partial answers on purpose.
    """

    # Refusals are already safe, skip the extra Gemini call
    if answer.strip().startswith(REFUSAL_PREFIX):
        return {"allowed": True, "verdict": "refusal", "reason": "", "bad_citations": []}

    # Check 1 (free): locations the answer cites but that were never in the context
    bad_citations = [loc for loc in cited_locations if loc not in context_locations]

    # Check 2: ask a second Gemini call to judge the answer
    try:
        response = judge_client.models.generate_content(
            model=CHAT_MODEL,
            contents=build_judge_prompt(question, answer, context),
            config=types.GenerateContentConfig(
                response_mime_type="application/json",  # forces JSON output
                temperature=0,                          # same input, same verdict
            ),
        )
        result = json.loads(response.text)
        verdict = result.get("verdict", "unknown")
        reason = result.get("reason", "")
    except Exception as e:
        # If the judge itself fails, let the answer through instead of
        # breaking the app. The error is still visible in Langfuse.
        logger.warning("Judge call failed, letting the answer through: %s", e)
        return {"allowed": True, "verdict": "judge_error",
                "reason": str(e), "bad_citations": bad_citations}

    return {
        "allowed": verdict != "unsupported",
        "verdict": verdict,
        "reason": reason,
        "bad_citations": bad_citations,
    }
