# chunker.py
# Job of this file: take the page list from pdf_reader,
# cut it into overlapping word chunks, keep the page number on each one.

from typing import Any

from app.config import CHUNK_SIZE, CHUNK_OVERLAP


def chunk_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Takes: [{"page": 1, "text": "..."}, ...]
    Gives: [{"chunk_id": 0, "page": 1, "text": "..."}, ...]
    """

    chunks = []
    chunk_id = 0

    for page in pages:
        # split() with no arguments splits on any whitespace and
        # throws away the empty bits, which cleans up those messy
        # line breaks we saw in the preview.
        words = page["text"].split()

        start = 0
        while start < len(words):
            end = start + CHUNK_SIZE

            # Take a slice of words and glue them back into a string.
            chunk_text = " ".join(words[start:end])

            chunks.append({
                "chunk_id": chunk_id,
                "page": page["page"],
                "text": chunk_text
            })
            chunk_id += 1

            # This is the overlap. Instead of jumping forward by CHUNK_SIZE,
            # we step back by CHUNK_OVERLAP words, so the next chunk repeats
            # the tail of this one. A sentence cut in half still survives whole
            # in one of the two chunks.
            start = start + CHUNK_SIZE - CHUNK_OVERLAP

    return chunks
