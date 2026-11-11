# pdf_summary.py
# Job of this file: write the optional summary of the PDF that is already loaded.
#
# The uploaded file is deleted right after indexing, so the text is rebuilt from the
# chunks stored in Chroma. Chunks overlap (each repeats the last CHUNK_OVERLAP words of
# the one before), so when joining chunks of the same page the repeated words are skipped.

import logging
from typing import Any

from langfuse import observe

from app.chunker import summary_chunk
from app.config import CHUNK_OVERLAP, PDF_SUMMARY_CHARS
from app.embedder import embed_chunks
from app.errors import IngestError
from app.ingest import summary_chunk_with_json
from app.locations import SUMMARY_LOCATION, page_label
from app.store import get_collection, get_source_info, store_chunks
from app.summarizer import clean_summary, summarize_text

logger = logging.getLogger(__name__)


def load_pages() -> dict[int, str]:
    """Returns {page number: full text of that page} rebuilt from the stored chunks."""
    data = get_collection("pdf").get(include=["documents", "metadatas"])
    rows = []
    for chunk_id, text, meta in zip(data["ids"], data["documents"], data["metadatas"]):
        if (meta or {}).get("location") == SUMMARY_LOCATION or "page" not in (meta or {}):
            continue
        rows.append((int(chunk_id), int(meta["page"]), text))
    rows.sort()   # by chunk id, which is reading order

    pages: dict[int, list[str]] = {}
    for _, page, text in rows:
        words = text.split()
        # The first chunk of a page is whole; later ones start with the overlap.
        pages.setdefault(page, []).extend(words if page not in pages else words[CHUNK_OVERLAP:])
    return {page: " ".join(words) for page, words in sorted(pages.items())}


def build_material(pages: dict[int, str]) -> str:
    """The pages as one text with [Page N] markers, shortened evenly if it is huge."""
    total = sum(len(t) for t in pages.values())
    keep = min(1.0, PDF_SUMMARY_CHARS / total) if total else 1.0
    return "\n\n".join(
        f"[{page_label(n)}]\n{text[:int(len(text) * keep)]}" for n, text in pages.items()
    )


@observe(name="summarize-pdf", capture_input=False, capture_output=False)
def summarize_loaded_pdf() -> dict[str, Any]:
    """Summarizes the loaded PDF, stores the summary chunk, and returns the summary."""
    info = get_source_info("pdf")
    if info is None:
        raise IngestError("Upload a PDF first.", 409)

    pages = load_pages()
    if not pages:
        raise IngestError("No readable text was found in this PDF.")

    raw = summarize_text("pdf", build_material(pages), info["title"])
    summary = clean_summary(
        raw, source="pdf", title=info["title"], meta=info["meta"], max_page=max(pages)
    )
    if info["title"]:
        summary["title"] = info["title"]   # the file name stays the title

    chunk = summary_chunk_with_json(
        summary_chunk("summary", summary["tldr"], summary["key_points"]), summary
    )
    store_chunks(
        embed_chunks([chunk]),
        "pdf",
        {"title": info["title"] or "", "meta": info["meta"] or ""},
    )   # upsert: summarizing twice just replaces the first summary chunk
    return summary
