# chunker.py
# Job of this file: cut a source into overlapping word chunks and keep a
# "location" label on each one (a page, a timestamp or a section).
#
# Every function returns chunks shaped like:
#   {"chunk_id": 0, "location": "Page 1", "text": "..."}
# PDF chunks also carry "page" (a number), kept for the evaluation scripts.

from typing import Any

from app.config import CHUNK_SIZE, CHUNK_OVERLAP, VIDEO_CHUNK_SIZE, VIDEO_CHUNK_OVERLAP
from app.locations import SUMMARY_LOCATION, page_label, section_label, time_label


def _windows(words: list[str], size: int, overlap: int) -> list[str]:
    """Cuts a word list into overlapping pieces and glues each back into a string."""
    pieces = []
    start = 0
    while start < len(words):
        pieces.append(" ".join(words[start:start + size]))
        # The overlap: step back a little so a sentence cut in half survives
        # whole in one of the two neighbouring chunks.
        start += size - overlap
    return pieces


def chunk_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Takes: [{"page": 1, "text": "..."}, ...]
    Gives: [{"chunk_id": 0, "location": "Page 1", "page": 1, "text": "..."}, ...]
    """
    chunks = []
    for page in pages:
        # split() with no arguments splits on any whitespace and drops the
        # empty bits, which cleans up messy line breaks from the PDF.
        words = page["text"].split()
        for text in _windows(words, CHUNK_SIZE, CHUNK_OVERLAP):
            chunks.append({
                "chunk_id": len(chunks),
                "location": page_label(page["page"]),
                "page": page["page"],
                "text": text,
            })
    return chunks


def chunk_transcript(lines: list[tuple[int, str]]) -> list[dict[str, Any]]:
    """
    Takes transcript lines: [(seconds, "text"), ...]
    Gives chunks whose location is the time of their first line, e.g. "12:30".

    Lines are never split in the middle, so a chunk always starts at a real
    moment in the video. Each new chunk repeats the last few lines of the
    previous one (the overlap), same idea as in chunk_pages.
    """
    chunks: list[dict[str, Any]] = []
    buffer: list[tuple[int, str]] = []
    new_lines = 0   # lines in the buffer that are not just overlap from the last chunk

    def words_in(items: list[tuple[int, str]]) -> int:
        return sum(len(text.split()) for _, text in items)

    def emit() -> None:
        chunks.append({
            "chunk_id": len(chunks),
            "location": time_label(buffer[0][0]),
            "text": " ".join(text for _, text in buffer),
        })

    for line in lines:
        buffer.append(line)
        new_lines += 1
        if words_in(buffer) < VIDEO_CHUNK_SIZE:
            continue
        emit()
        # Keep the tail of this chunk as the start of the next one.
        tail: list[tuple[int, str]] = []
        for item in reversed(buffer):
            if words_in(tail) >= VIDEO_CHUNK_OVERLAP:
                break
            tail.insert(0, item)
        buffer = tail if len(tail) < len(buffer) else []
        new_lines = 0

    if buffer and new_lines > 0:   # leftover lines that no chunk has covered yet
        emit()
    return chunks


def chunk_sections(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Takes: [{"number": 1, "heading": "Intro", "text": "..."}, ...]
    Gives chunks located by section, e.g. "Section 3". The heading is put at
    the start of the section's first chunk so searches can match on it.
    """
    chunks = []
    for section in sections:
        heading = (section.get("heading") or "").strip()
        body = f"{heading}. {section['text']}" if heading else section["text"]
        for text in _windows(body.split(), CHUNK_SIZE, CHUNK_OVERLAP):
            chunks.append({
                "chunk_id": len(chunks),
                "location": section_label(section["number"]),
                "text": text,
            })
    return chunks


def summary_chunk(chunk_id: int | str, tldr: str, key_points: list[dict[str, str]]) -> dict[str, Any]:
    """
    One extra chunk holding the TL;DR and key points, located as "summary".
    It lets broad questions ("what is this about?") match an overview instead
    of a random passage.
    """
    points = "\n".join(f"- {p['heading']}: {p['detail']}" for p in key_points)
    return {
        "chunk_id": chunk_id,
        "location": SUMMARY_LOCATION,
        "text": f"Summary: {tldr}\n\nKey points:\n{points}",
    }
