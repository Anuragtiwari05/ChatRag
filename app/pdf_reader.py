# pdf_reader.py
# Job of this file: take a PDF path, give back its text, one entry per page.
# It does nothing clever. Clever happens later.

from typing import Any

import pymupdf  # this is PyMuPDF. Package name is pymupdf, import name is fitz.


def read_pdf(file_path: str) -> list[dict[str, Any]]:
    """
    Opens a PDF and pulls out the text page by page.

    Returns a list of dicts like:
    [{"page": 1, "text": "..."}, {"page": 2, "text": "..."}]
    """

    doc = pymupdf.open(file_path)   # opens the file and reads its structure
    pages = []

    # enumerate gives us a counter alongside each page.
    # start=1 because humans count pages from 1, not 0.
    for page_number, page in enumerate(doc, start=1):
        text = page.get_text()   # the actual extraction

        # Skip blank pages. Images, dividers and cover pages often have no text.
        # Keeping them would create useless empty chunks later.
        if not text.strip():
            continue

        pages.append({"page": page_number, "text": text})

    doc.close()   # release the file handle
    return pages
