# loaded_summary.py
# Job of this file: write (or rewrite) the summary of a source that is ALREADY loaded.
# It is used in two places:
#   - the PDF page's Summarize button (a PDF is not summarized automatically)
#   - changing the language of an existing summary (video, article or PDF)
#
# Nothing is downloaded or watched again. The original file is gone after indexing, so the
# text is rebuilt from the chunks stored in Chroma. Chunks overlap (each repeats the last
# CHUNK_OVERLAP words of the one before), so when joining chunks of the same page or section
# the repeated words are skipped.

import json
import logging
from typing import Any

from langfuse import observe

from app.chunker import summary_chunk
from app.config import CHUNK_OVERLAP, PDF_SUMMARY_CHARS
from app.embedder import embed_chunks
from app.errors import IngestError
from app.ingest import summary_chunk_with_json
from app.locations import SUMMARY_LOCATION, parse_time, section_label
from app.store import get_collection, get_source_info, store_chunks
from app.summarizer import clean_summary, summarize_text

logger = logging.getLogger(__name__)

NOTHING_LOADED = {
    "pdf": "Upload a PDF first.",
    "youtube": "Add a video first.",
    "article": "Add an article first.",
}


def load_blocks(source: str) -> list[tuple[str, str]]:
    """
    Returns the stored text as [(location, text), ...] in reading order.
    PDF and article chunks of one page or section are joined back into one block.
    """
    data = get_collection(source).get(include=["documents", "metadatas"])
    rows = []
    for chunk_id, text, meta in zip(data["ids"], data["documents"], data["metadatas"]):
        location = (meta or {}).get("location")
        if location and location != SUMMARY_LOCATION and chunk_id.isdigit():
            rows.append((int(chunk_id), location, text))
    rows.sort()   # by chunk id, which is reading order

    if source == "youtube":
        return [(location, text) for _, location, text in rows]

    blocks: dict[str, list[str]] = {}
    for _, location, text in rows:
        words = text.split()
        # The first chunk of a page or section is whole; later ones start with the overlap.
        blocks.setdefault(location, []).extend(words if location not in blocks else words[CHUNK_OVERLAP:])
    return [(location, " ".join(words)) for location, words in blocks.items()]


def _shorten(blocks: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Cuts every block by the same share if the whole text is huge."""
    total = sum(len(t) for _, t in blocks)
    keep = min(1.0, PDF_SUMMARY_CHARS / total) if total else 1.0
    return [(loc, text[:int(len(text) * keep)]) for loc, text in blocks]


def _number(location: str) -> int:
    return int("".join(c for c in location if c.isdigit()) or 0)


@observe(name="summarize-loaded", capture_input=False, capture_output=False)
def summarize_loaded(source: str, language: str = "auto") -> dict[str, Any]:
    """Summarizes what is loaded for a source, stores the summary chunk, returns the summary."""
    info = get_source_info(source)
    if info is None:
        raise IngestError(NOTHING_LOADED[source], 409)

    blocks = _shorten(load_blocks(source))
    if not blocks:
        raise IngestError("No readable text was found. Try loading it again.")

    options: dict[str, Any] = {}
    if source == "pdf":
        material = "\n\n".join(f"[{loc}]\n{text}" for loc, text in blocks)
        options["max_page"] = max(_number(loc) for loc, _ in blocks)
    elif source == "youtube":
        material = "\n".join(f"[{loc}] {text}" for loc, text in blocks)
        options["max_seconds"] = max(parse_time(loc) or 0 for loc, _ in blocks) + 180
    else:
        # The article's own section names live in the earlier summary's outline.
        earlier = json.loads(info["summary_json"]) if info["summary_json"] else {}
        names = {o["location"]: o["label"] for o in earlier.get("outline", [])}
        headings = [names.get(loc) for loc, _ in blocks]
        material = "\n\n".join(
            f"[{loc}: {names.get(loc) or '(no heading)'}]\n{text}" for loc, text in blocks
        )
        options["headings"] = [h or None for h in headings]
        options["section_count"] = len(blocks)

    raw = summarize_text(
        source, material, info["title"],
        section_count=options.pop("section_count", 0), language=language,
    )
    summary = clean_summary(
        raw, source=source, title=info["title"], meta=info["meta"], language=language, **options
    )
    if info["title"]:
        summary["title"] = info["title"]   # the title stays as it is in the source

    # Replace the old summary chunk if there is one, otherwise add it.
    collection = get_collection(source)
    existing = collection.get(where={"location": SUMMARY_LOCATION}, include=[])["ids"]
    chunk = summary_chunk_with_json(
        summary_chunk(existing[0] if existing else "summary", summary["tldr"], summary["key_points"]),
        summary,
    )
    doc_meta = {k: info[k] for k in ("title", "meta", "url", "language") if info.get(k)}
    store_chunks(embed_chunks([chunk]), source, doc_meta)
    return summary
