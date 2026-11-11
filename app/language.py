# language.py
# The two small Gemini calls that language support needs:
#
#   detect_document_language()  run ONCE when a document is loaded. The result is stored
#                               with its chunks, so no question ever pays for it again.
#   rewrite_for_search()        run on a question that is not in the document's language.
#                               The rewritten question is used for searching and
#                               reranking; the original question is still what gets answered.
#
# Both try a free check first (script and common words, see i18n.py) and only call
# Gemini when that cannot decide. Both fall back safely if Gemini fails.

import logging

from google import genai
from google.genai import types
from langfuse import observe

from app.config import CHAT_MODEL, GEMINI_API_KEY, GEMINI_TIMEOUT_SECONDS
from app.i18n import guess_language, question_language

logger = logging.getLogger(__name__)

# The timeout (in milliseconds) stops a stuck call from hanging a question.
client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_SECONDS * 1000),
)

# How each language is described to the model.
DESCRIPTION = {
    "english": "English",
    "hindi": "Hindi, written in Devanagari script",
    "hinglish": "Hinglish: Hindi written in Roman (English) letters, the way people text in India",
}


@observe(name="detect-language")
def detect_document_language(sample: str) -> str:
    """
    Returns "english", "hindi", "hinglish" or "other" for the text of a document.
    Never raises: when unsure it says "english", which is what most documents are.
    """
    sample = sample[:2000]
    guess = guess_language(sample)
    if guess:
        return guess
    try:
        response = client.models.generate_content(
            model=CHAT_MODEL,
            contents=(
                "What is the main language of this text? Answer with exactly one word: "
                "english, hindi (Devanagari script), hinglish (Hindi in Roman letters) "
                f"or other.\n\nTEXT:\n{sample}"
            ),
            config=types.GenerateContentConfig(temperature=0),
        )
        answer = (response.text or "").strip().lower()
        for name in ("hinglish", "hindi", "english", "other"):
            if name in answer:
                return name
    except Exception as e:
        logger.warning("Language detection failed, assuming English: %s", e)
    return "english"


@observe(name="rewrite-for-search")
def rewrite_for_search(question: str, document_language: str) -> str:
    """
    Returns the question in the document's language, ready for searching.
    Returns it unchanged when it is already in that language, when the document's
    language is not one we handle, or when the rewrite fails.
    """
    if document_language not in DESCRIPTION:
        return question
    if question_language(question) == document_language:
        return question

    try:
        response = client.models.generate_content(
            model=CHAT_MODEL,
            contents=(
                f"Rewrite this question in {DESCRIPTION[document_language]}, so it can be used "
                "to search a document written in that language. Keep names, technical terms, "
                "product names and numbers unchanged. Reply with the rewritten question only.\n\n"
                f"QUESTION: {question}"
            ),
            config=types.GenerateContentConfig(temperature=0),
        )
        rewritten = (response.text or "").strip().strip('"').strip()
        return rewritten or question
    except Exception as e:
        logger.warning("Question rewrite failed, searching with the original: %s", e)
        return question
