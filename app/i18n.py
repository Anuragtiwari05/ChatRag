# i18n.py
# Everything about languages that needs no network call:
#   - the language options the app understands
#   - guessing the language of a piece of text (English, Hindi, Hinglish) from its
#     script and its most common words
#   - the fixed sentences the app writes itself (refusals, guardrail messages) in each language
#
# The three languages:
#   english   English
#   hindi     Hindi in Devanagari script:      "इस वीडियो का मुख्य बिंदु क्या है?"
#   hinglish  Hindi in Roman letters, as people text in India: "Is video mein main point kya hai?"
# and "auto", which is not a language but a rule: reply in the language the user wrote in.

import re
from typing import Literal

Language = Literal["auto", "english", "hindi", "hinglish"]
LANGUAGES = ("auto", "english", "hindi", "hinglish")

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_LETTER = re.compile(r"[^\W\d_]", re.UNICODE)
_WORD = re.compile(r"[a-z']+")

# Common English words that are short and everywhere. Enough to tell English from Hinglish.
_ENGLISH = frozenset("""
the a an is are was were be been what which who whom how why when where does do did of in on at
and or for with this that these those it its can could should would will from about into than then
there their they them he she his her you your i my me we our not no yes as by if so but also have
has had more most some any all each other such only own same very just over under between
""".split())

# Hindi words that are written in Roman letters and are NOT also common English words
# ("is", "main", "to", "par" are left out on purpose: they exist in both languages).
_HINGLISH = frozenset("""
mein me hai hain hoon ho tha thi hota hoti hote raha rahi rahe kya kaise kaun kaunsa kitna kitni kitne
kab kahan kyun kyu kyunki ka ki ke ko se aur ya yeh ye woh wo iska iski uska uski inka unka
batao bataiye batayein bataye samjhao samjhaiye bolo likho dikhao nahi nahin mat bhi hi sirf
liye wala wali wale sabse bahut kuch koi mujhe mera meri mere tum aap hum kar karo karna kare
karte karta karti diya diye gaya gayi gaye mila mili hua hui hue jaise lekin magar isliye toh
agar phir abhi yahan wahan upar neeche bad pehle baad saath bina andar bahar
""".split())


def script_ratio(text: str) -> float:
    """The share of letters in the text that are Devanagari."""
    letters = _LETTER.findall(text)
    if not letters:
        return 0.0
    return sum(1 for c in letters if _DEVANAGARI.match(c)) / len(letters)


def guess_language(text: str) -> str | None:
    """
    Guesses "english", "hindi" or "hinglish" from the script and the common words.
    Returns None when it cannot tell (a short or unusual text); the caller may ask
    Gemini in that case.
    """
    if script_ratio(text) > 0.25:
        return "hindi"

    words = _WORD.findall(text.lower())
    if not words:
        return None
    hindi_hits = sum(1 for w in words if w in _HINGLISH)
    english_hits = sum(1 for w in words if w in _ENGLISH)

    # Short texts (questions): a couple of Hindi words is decisive.
    if len(words) <= 25:
        if hindi_hits >= 2 or (hindi_hits == 1 and english_hits == 0):
            return "hinglish"
        if english_hits >= 1 and hindi_hits == 0:
            return "english"
        if english_hits > hindi_hits:
            return "english"
        return None

    # Long texts (documents): compare shares of the words.
    if hindi_hits / len(words) > 0.08 and hindi_hits > english_hits * 0.5:
        return "hinglish"
    if english_hits / len(words) > 0.12:
        return "english"
    return None


def question_language(question: str) -> str:
    """The language a question was written in. Defaults to English when unsure."""
    return guess_language(question) or "english"


def reply_language(question: str, language: str) -> str:
    """Turns the user's choice into a concrete language: "auto" means the question's own."""
    return question_language(question) if language == "auto" else language


# ---------- Fixed sentences ----------

_NOUN = {
    "english": {"pdf": "document", "youtube": "video", "article": "article"},
    "hindi": {"pdf": "दस्तावेज़", "youtube": "वीडियो", "article": "लेख"},
    "hinglish": {"pdf": "document", "youtube": "video", "article": "article"},
}

_NOT_FOUND = {
    "english": "I could not find that in the {noun}.",
    "hindi": "मुझे यह {noun} में नहीं मिला।",
    "hinglish": "Mujhe yeh {noun} mein nahi mila.",
}

_UNVERIFIED = {
    "english": "I couldn't find a reliable answer to that in the {noun}.",
    "hindi": "मुझे {noun} में इसका भरोसेमंद उत्तर नहीं मिला।",
    "hinglish": "Mujhe {noun} mein iska bharosemand jawab nahi mila.",
}

_GUARDRAIL = {
    "too_long": {
        "english": "Your question is too long. Please keep it under {limit} characters.",
        "hindi": "आपका प्रश्न बहुत लंबा है। कृपया इसे {limit} अक्षरों से कम रखें।",
        "hinglish": "Aapka sawal bahut lamba hai. Kripya ise {limit} characters se kam rakhein.",
    },
    "no_text": {
        "english": "Please ask a question using words.",
        "hindi": "कृपया शब्दों में प्रश्न पूछें।",
        "hinglish": "Kripya shabdon mein sawal poochein.",
    },
    "prompt_injection": {
        "english": "I can only answer questions about the content you loaded.",
        "hindi": "मैं केवल आपके द्वारा लोड की गई सामग्री के बारे में प्रश्नों का उत्तर दे सकता हूँ।",
        "hinglish": "Main sirf aapke load kiye gaye content ke baare mein sawalon ka jawab de sakta hoon.",
    },
}


def noun(source: str, language: str = "english") -> str:
    return _NOUN[language][source]


def refusal_text(source: str, language: str = "english") -> str:
    """The sentence shown when the answer is not in the source."""
    return _NOT_FOUND[language].format(noun=noun(source, language))


def unverified_answer(source: str, language: str = "english") -> str:
    """The sentence shown when the output guardrail blocks an answer."""
    return _UNVERIFIED[language].format(noun=noun(source, language))


def guardrail_message(reason: str, language: str = "english", **values: object) -> str:
    return _GUARDRAIL[reason][language].format(**values)


def hinglish_word_count(text: str) -> int:
    """How many words of the text are Hindi words written in Roman letters."""
    return sum(1 for w in _WORD.findall(text.lower()) if w in _HINGLISH)
