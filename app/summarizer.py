# summarizer.py
# Job of this file: everything about talking to Gemini while summarizing a video,
# an article or a PDF.
#   generate()       one Gemini call with retries, and Gemini errors turned into
#                    IngestError messages the user can act on
#   summarize_text() text in, the structured summary out (retries once if the JSON is bad)
#   clean_summary()  makes sure the summary has exactly the shape the frontend expects
#
# The summary has the same shape for all three sources:
#   title, meta, tldr, overview, key_points [{heading, detail, location}],
#   notable_details, takeaways, outline [{location, label}], suggested_questions
# "location" is where a point comes from: "04:12" (video), "Page 3" (PDF) or a section name (article).

import logging
import re
import time
from typing import Any

import httpx
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from app.config import GEMINI_API_KEY, CHAT_MODEL, INGEST_TIMEOUT_SECONDS
from app.errors import IngestError
from app.locations import page_label, parse_time, section_label, time_label

logger = logging.getLogger(__name__)

# Its own client, because the normal one gives up after 60 seconds and a long
# video can take longer than that. The timeout is in milliseconds.
ingest_client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=INGEST_TIMEOUT_SECONDS * 1000),
)

MAX_KEY_POINTS = 10
MAX_NOTABLE = 8
MAX_TAKEAWAYS = 5


# ---------- The JSON shape Gemini is asked for ----------
# Gemini follows this schema, which is far more reliable than "please reply in JSON".
# (No default values here: the Gemini schema format does not support them.)

class _KeyPoint(BaseModel):
    heading: str
    detail: str
    location: str


class _OutlineItem(BaseModel):
    location: str
    label: str


class _SummaryOut(BaseModel):
    title: str
    tldr: str
    overview: str
    key_points: list[_KeyPoint]
    notable_details: list[str]
    takeaways: list[str]
    outline: list[_OutlineItem]
    section_headings: list[str]   # articles only: a name for each section that has none
    suggested_questions: list[str]


# ---------- Calling Gemini ----------

def _client_error(e: errors.ClientError, bad_request_message: str) -> IngestError:
    """Turns a 4xx answer from Gemini into a message that says what to do next."""
    text = (e.message or "").lower().replace(" ", "")
    if e.code == 429:
        if "perday" in text or "daily" in text:
            return IngestError(
                "The daily Gemini limit has been reached. Try again tomorrow.", 429
            )
        return IngestError(
            "Gemini is getting too many requests right now. Wait a minute and try again.", 429
        )
    logger.warning("Gemini rejected the request (%s): %s", e.code, e.message)
    return IngestError(bad_request_message, 422)


def generate(
    contents: Any,
    config: types.GenerateContentConfig,
    *,
    bad_request_message: str = "Gemini could not process this. Try a different link.",
    attempts: int = 2,
) -> str:
    """
    One Gemini call. Retries once if Gemini is busy (a 5xx error).
    Every failure becomes an IngestError, so main.py can show the message as is.
    """
    for attempt in range(attempts):
        try:
            response = ingest_client.models.generate_content(
                model=CHAT_MODEL, contents=contents, config=config
            )
            return response.text or ""
        except errors.ClientError as e:
            raise _client_error(e, bad_request_message) from e
        except errors.ServerError as e:
            if attempt < attempts - 1:
                logger.warning("Gemini busy (%s), retrying...", e.code)
                time.sleep(2)
                continue
            raise IngestError("Gemini is busy right now. Try again in a minute.", 503) from e
        except (httpx.TimeoutException, TimeoutError) as e:
            raise IngestError(
                "Summarizing took too long. Try again, or choose something shorter.", 504
            ) from e
    return ""   # not reached, keeps type checkers happy


# ---------- Summary ----------

_RULES = """Write in plain, clear sentences. Use ONLY what is in the material below. Be specific:
include names, numbers, dates and reasons, not vague descriptions.

Return JSON with these fields:
- title: the title, short and clear.
- tldr: 2 to 3 sentences that say what this is and the main takeaway.
- overview: ONE paragraph of 80 to 120 words explaining what this is about and why it matters.
- key_points: 6 to 10 items (6 for short material, 10 for long material). Each item has:
    heading  a short headline of 4 to 8 words,
    detail   2 to 3 sentences with the specifics: names, numbers, dates, reasons,
    location {location_rule}
  Every key point MUST have both a heading and a detail.
- notable_details: 3 to 8 short strings: important facts, figures, names or quotes worth remembering.
- takeaways: 3 to 5 short strings: conclusions or lessons a reader should leave with.
- outline: {outline_rule}
- suggested_questions: exactly 3 questions a curious reader would ask next, each answerable from the material.
- section_headings: {headings_rule}
LANGUAGE: {language_rule} The JSON keys stay in English. Keep names, technical terms, product
names and numbers as they appear in the material. Every "location" field keeps exactly the
label format described above (like "Page 3", "04:12" or "Section 3"): never translate or
rewrite a location.
Do not use emojis anywhere."""

_PER_SOURCE = {
    "youtube": {
        "intro": "You are summarising a video from its timestamped transcript.",
        "location_rule": 'the time of the moment, copied from a transcript line, like "04:12" (or "1:04:12" after an hour).',
        "outline_rule": 'the 8 to 14 main moments, in order. "location" is a time copied from the transcript, "label" is at most 6 words, like "Pricing explained".',
        "headings_rule": "an empty list.",
        "label": "TRANSCRIPT",
    },
    "article": {
        "intro": "You are summarising an article. It is split into numbered sections.",
        "location_rule": 'the number of the section the point comes from, like "Section 3".',
        "outline_rule": "an empty list.",
        "headings_rule": 'exactly {count} strings, one for each section in order. Use the section\'s own heading when it has one. When a section says "(no heading)", write a short heading of at most 6 words that describes it.',
        "label": "ARTICLE",
    },
    "pdf": {
        "intro": "You are summarising a PDF document. The text is marked with [Page N] before each page.",
        "location_rule": 'the page the point comes from, like "Page 3".',
        "outline_rule": 'a page by page outline of the topics, in page order. "location" is like "Page 3", "label" is the topic of that page or run of pages in at most 8 words. Cover the whole document.',
        "headings_rule": "an empty list.",
        "label": "DOCUMENT",
    },
}


LANGUAGE_RULES = {
    "auto": "Write every value in the same language as the material.",
    "english": "Write every value in English.",
    "hindi": "Write every value in Hindi, in Devanagari script.",
    "hinglish": "Write every value in Hinglish: Hindi written in Roman (English) letters, "
                "the way people text in India.",
}


def summarize_text(
    source: str,
    material: str,
    title: str | None,
    section_count: int = 0,
    language: str = "auto",
) -> dict[str, Any]:
    """
    Sends a transcript, numbered sections or page text to Gemini and returns the raw
    summary as a dict. If the reply is not valid JSON for the schema, it asks once more.
    Pass the result through clean_summary() before using it.
    """
    spec = _PER_SOURCE[source]
    rules = _RULES.format(
        location_rule=spec["location_rule"],
        outline_rule=spec["outline_rule"],
        headings_rule=spec["headings_rule"].format(count=section_count),
        language_rule=LANGUAGE_RULES[language],
    )
    prompt = (
        f"{spec['intro']}\n\n{rules}\n\nKnown title: {title or 'unknown'}\n\n"
        f"{spec['label']}:\n{material}\n"
    )
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=_SummaryOut,
        temperature=0.3,
    )

    for attempt in range(2):
        text = generate(prompt, config)
        try:
            return _SummaryOut.model_validate_json(text).model_dump()
        except ValueError:   # includes pydantic's ValidationError
            logger.warning("Summary was not valid (attempt %d): %.200s", attempt + 1, text)
    raise IngestError("The summary could not be written. Try again.", 502)


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _number(value: str) -> int | None:
    match = re.search(r"\d+", value)
    return int(match.group()) if match else None


def clean_summary(
    raw: dict[str, Any],
    *,
    source: str,
    title: str | None,
    meta: str | None,
    max_seconds: int | None = None,
    max_page: int | None = None,
    headings: list[str | None] | None = None,
    language: str = "auto",
) -> dict[str, Any]:
    """
    Returns exactly the shape the frontend expects, whatever Gemini sent.

    - a key point needs both a heading and a detail, or it is dropped
    - locations are rewritten to one format and dropped when they are not real:
        video  "04:12"   (must be inside the video)
        pdf    "Page 3"  (must be a page that exists)
        article the section's name (from its number), or "Section 3" if it has none
    - the outline of an article is built from its real headings, not from Gemini
    - lists are capped, and empty items removed
    """
    # What a section number turns into in an article.
    labels: list[str] = []
    if source == "article" and headings is not None:
        generated = [_text(h) for h in raw.get("section_headings") or []]
        for i, own in enumerate(headings):
            fallback = generated[i] if i < len(generated) else ""
            labels.append(own or fallback or section_label(i + 1))

    def location(value: Any) -> str:
        text = _text(value)
        if not text:
            return ""
        if source == "youtube":
            seconds = parse_time(text)
            if seconds is None or (max_seconds is not None and seconds > max_seconds):
                return ""
            return time_label(seconds)
        number = _number(text)
        if number is None or number < 1:
            return ""
        if source == "pdf":
            return page_label(number) if max_page is None or number <= max_page else ""
        return labels[number - 1] if number <= len(labels) else ""

    tldr = _text(raw.get("tldr"))
    key_points = []
    for item in raw.get("key_points") or []:
        if not isinstance(item, dict):
            continue
        heading, detail = _text(item.get("heading")), _text(item.get("detail"))
        if heading and detail:
            key_points.append({
                "heading": heading,
                "detail": detail,
                "location": location(item.get("location")),
            })
    key_points = key_points[:MAX_KEY_POINTS]

    if not tldr or not key_points:
        raise IngestError("The summary could not be written. Try again.", 502)

    def strings(value: Any, limit: int) -> list[str]:
        return [s for s in (_text(v) for v in value or []) if s][:limit]

    outline: list[dict[str, str]] = []
    if source == "article":
        outline = [{"location": section_label(i + 1), "label": label} for i, label in enumerate(labels)]
    else:
        for item in raw.get("outline") or []:
            if not isinstance(item, dict):
                continue
            loc, label = location(item.get("location")), _text(item.get("label"))
            if loc and label:
                outline.append({"location": loc, "label": label})
        outline.sort(key=lambda o: parse_time(o["location"]) if source == "youtube" else _number(o["location"]) or 0)

    return {
        "title": _text(raw.get("title")) or title or "Untitled",
        "meta": meta,
        "tldr": tldr,
        "overview": _text(raw.get("overview")),
        "key_points": key_points,
        "notable_details": strings(raw.get("notable_details"), MAX_NOTABLE),
        "takeaways": strings(raw.get("takeaways"), MAX_TAKEAWAYS),
        "outline": outline,
        "suggested_questions": strings(raw.get("suggested_questions"), 3),
        "language": language,   # which language was asked for, so the UI can show it
    }
