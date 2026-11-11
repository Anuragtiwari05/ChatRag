# locations.py
# Every chunk has a "location" label that says where in the source it came from:
#   PDF      "Page 4"
#   YouTube  "12:30"  (or "1:02:03" after the first hour)
#   Article  "Section 3"
#   all      "summary" for the extra overview chunk made at ingest time
# This file builds those labels, finds them in a written answer, and sorts them.
# answerer.py and guardrails.py use it to check that cited locations are real.

import re

SUMMARY_LOCATION = "summary"

# Used in prompts and messages: "I could not find that in the video."
SOURCE_NOUN = {"pdf": "document", "youtube": "video", "article": "article"}

# An example citation for each source, shown to the model in the prompt.
CITATION_EXAMPLE = {"pdf": "Page 4", "youtube": "12:30", "article": "Section 3"}

# "page 4", and also lists like "pages 2, 16 and 34". Group 1 holds the whole run of numbers.
_LIST = r"(\d+(?:\s*(?:,|and|&|-|–)\s*\d+)*)\b"
_PAGE_RE = re.compile(r"\bpages?\s+" + _LIST, re.IGNORECASE)
_SECTION_RE = re.compile(r"\bsections?\s+" + _LIST, re.IGNORECASE)
_DIGITS = re.compile(r"\d+")
# 12:30 or 1:02:03, but not part of a longer run of digits and colons.
_TIME_RE = re.compile(r"(?<![\d:])(\d{1,2}):(\d{2})(?::(\d{2}))?(?![\d:])")
_SUMMARY_RE = re.compile(r"\(\s*summary\s*\)", re.IGNORECASE)


def page_label(number: int) -> str:
    return f"Page {number}"


def section_label(number: int) -> str:
    return f"Section {number}"


def time_label(seconds: int) -> str:
    """90 -> '01:30', 3725 -> '1:02:05'."""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def parse_time(text: str) -> int | None:
    """'12:30' -> 750, '1:02:03' -> 3723. Returns None if it is not a timestamp."""
    match = _TIME_RE.fullmatch(text.strip().strip("[]()"))
    if not match:
        return None
    first, second, third = match.groups()
    if third is None:                       # MM:SS
        minutes, secs = int(first), int(second)
        if secs > 59:
            return None
        return minutes * 60 + secs
    hours, minutes, secs = int(first), int(second), int(third)   # H:MM:SS
    if minutes > 59 or secs > 59:
        return None
    return hours * 3600 + minutes * 60 + secs


def extract_cited_locations(answer: str, source: str) -> list[str]:
    """
    Finds every location the answer cites and returns them as labels in the same
    format the chunks use, so they can be compared directly.

    Only the format that belongs to the source is looked for. That way a PDF
    answer that mentions "10:30 am" is not mistaken for a citation.
    "(summary)" is accepted for every source.
    """
    found: set[str] = set()
    if source == "pdf":
        found.update(page_label(int(n)) for run in _PAGE_RE.findall(answer) for n in _DIGITS.findall(run))
    elif source == "article":
        found.update(section_label(int(n)) for run in _SECTION_RE.findall(answer) for n in _DIGITS.findall(run))
    elif source == "youtube":
        for match in _TIME_RE.finditer(answer):
            seconds = parse_time(match.group(0))
            if seconds is not None:
                found.add(time_label(seconds))
    if _SUMMARY_RE.search(answer):
        found.add(SUMMARY_LOCATION)
    return sorted(found, key=lambda loc: sort_key(loc))


def sort_key(location: str) -> int:
    """Orders labels the way a reader expects: by page, time or section. Summary last."""
    if location == SUMMARY_LOCATION:
        return 10**9
    seconds = parse_time(location)
    if seconds is not None:
        return seconds
    digits = re.search(r"\d+", location)
    return int(digits.group()) if digits else 10**8


# A parenthesised group that holds only locations, like "(Page 4)", "(Pages 4, 5)",
# "(12:30)" or "(Section 3 and Section 4)".
_ONE = (
    r"(?:(?:pages?|sections?)\s+\d+(?:\s*(?:,|and|&|-|–)\s*\d+)*"
    r"|\d{1,2}:\d{2}(?::\d{2})?|summary)"
)
_INLINE_CITATION_RE = re.compile(
    r"[ \t]*\(\s*" + _ONE + r"(?:\s*(?:,|;|and|&)\s*" + _ONE + r")*\s*\)",
    re.IGNORECASE,
)


def strip_inline_citations(answer: str) -> str:
    """
    Removes "(Page 4)" style markers from the text of an answer. The citation pills
    already show where the answer came from, so the markers would only repeat it.
    """
    cleaned = _INLINE_CITATION_RE.sub("", answer)
    return re.sub(r"[ \t]+([.,;:!?])", r"\1", cleaned).strip()
