# ingest.py
# What youtube.py and article.py hand back to main.py, plus the one step they share:
# adding the extra "summary" chunk.

import json
from dataclasses import dataclass
from typing import Any

from app.chunker import summary_chunk


@dataclass
class Ingested:
    summary: dict[str, Any]        # what POST /api/ingest-url returns
    chunks: list[dict[str, Any]]   # everything to embed and store, summary chunk included
    url: str                       # the cleaned-up address, stored so a reload can restore it


def summary_chunk_with_json(chunk: dict[str, Any], summary: dict[str, Any]) -> dict[str, Any]:
    """
    Attaches the full summary JSON to the summary chunk's metadata, so the page can
    show the summary card again after a reload without asking Gemini a second time.
    """
    chunk["extra"] = {"summary_json": json.dumps(summary)}
    return chunk


def with_summary_chunk(
    summary: dict[str, Any], chunks: list[dict[str, Any]], url: str
) -> Ingested:
    """Adds the TL;DR and key points as one extra chunk located "summary"."""
    extra = summary_chunk_with_json(
        summary_chunk(len(chunks), summary["tldr"], summary["key_points"]), summary
    )
    return Ingested(summary=summary, chunks=[*chunks, extra], url=url)
