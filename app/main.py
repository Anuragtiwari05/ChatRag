# main.py
# The web server. FastAPI serves two things from one process:
#   1. a JSON API under /api (upload, ask, status, health)
#   2. the statically exported Next.js frontend at /
# One server on one origin means no CORS setup is needed.
#
# Start it with:  uvicorn app.main:app --port 8000

import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# config is imported through these modules. It checks the API keys and fails
# at startup with a clear message if GEMINI_API_KEY or COHERE_API_KEY is missing.
from app.answerer import answer_question
from app.chunker import chunk_pages
from app.embedder import embed_chunks
from app.pdf_reader import read_pdf
from app.store import get_collection, store_chunks

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024    # 5 MB, the free instance has 512 MB of RAM
READ_BLOCK = 1024 * 1024              # read the upload 1 MB at a time
EMBED_BATCH = 50   # chunks embedded and stored at a time, so vectors never pile up in memory

# Where `npm run build` puts the static frontend.
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "out"

app = FastAPI(title="PDF Chat")


class AskRequest(BaseModel):
    """The JSON body of POST /api/ask."""
    question: str


def clear_collection() -> None:
    """Remove every chunk so a new upload replaces the previous document."""
    collection = get_collection()
    ids = collection.get(include=[])["ids"]
    if ids:
        collection.delete(ids=ids)


def save_upload_to_temp(file: UploadFile) -> str:
    """
    Streams the uploaded file to a temporary file on disk and returns its path.
    Stops as soon as the size limit is crossed, so a huge file never fills memory.
    The caller must delete the temporary file.
    """
    size = 0
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        try:
            while True:
                block = file.file.read(READ_BLOCK)
                if not block:
                    break
                size += len(block)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="File is too large. The limit is 5 MB.",
                    )
                tmp.write(block)
        except Exception:
            tmp.close()
            os.remove(tmp.name)   # do not leave a half written file behind
            raise
        return tmp.name


def index_chunks(chunks: list[dict[str, Any]]) -> int:
    """
    Replaces the stored document with these chunks and returns the chunk count.
    Embeds and stores one batch at a time, then drops its vectors to save memory.
    """
    clear_collection()
    count = 0
    try:
        for i in range(0, len(chunks), EMBED_BATCH):
            batch = embed_chunks(chunks[i:i + EMBED_BATCH])
            count = store_chunks(batch)
            for c in batch:
                c.pop("vector", None)
    except Exception:
        clear_collection()   # never leave half a document behind
        raise
    return count


@app.post("/api/upload")
def upload(file: UploadFile = File(...)) -> dict[str, Any]:
    """Reads a PDF, chunks it, embeds it and stores it. Replaces any earlier document."""
    filename = file.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only .pdf files are accepted.")

    tmp_path = None
    try:
        tmp_path = save_upload_to_temp(file)

        pages = read_pdf(tmp_path)
        page_count = len(pages)
        chunks = chunk_pages(pages)
        del pages
        if not chunks:
            raise HTTPException(
                status_code=400,
                detail="No readable text found in this PDF. Scanned documents are not supported.",
            )

        count = index_chunks(chunks)

        return {
            "filename": filename,
            "pages": page_count,
            "chunks": count,
            "message": f"Processed {filename}: {page_count} pages, {count} chunks.",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Upload failed")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.post("/api/ask")
def ask(body: AskRequest) -> dict[str, Any]:
    """Answers one question about the loaded document. Returns answer, sources, rejected."""
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question must not be empty.")

    # 409 tells the frontend the document is gone (for example after a restart
    # on the free plan), so it can ask the user to upload again.
    if get_collection().count() == 0:
        raise HTTPException(
            status_code=409,
            detail="No document is loaded. Upload a PDF first.",
        )

    try:
        result = answer_question(question)
    except Exception as e:
        logger.exception("Answering failed")
        raise HTTPException(status_code=500, detail=str(e))

    return {
        "answer": result["answer"],
        "sources": result["sources"],
        "rejected": result["rejected"],
    }


@app.get("/api/status")
def status() -> dict[str, Any]:
    """Tells the frontend whether a document is currently loaded."""
    count = get_collection().count()
    return {"has_document": count > 0, "chunk_count": count}


@app.get("/api/health")
def health() -> dict[str, str]:
    """Cheap check used by Render's health check and by the frontend to wake the server."""
    return {"status": "ok"}


# Mounted last so it never shadows the /api routes above.
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
else:
    logger.warning(
        "Frontend build not found at %s. Serving the API only.", FRONTEND_DIR
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
