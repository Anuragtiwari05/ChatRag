# main.py
# FastAPI app: JSON API under /api, plus the statically exported frontend at /.

import logging
import os
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.answerer import answer_question
from app.chunker import chunk_pages
from app.embedder import embed_chunks
from app.pdf_reader import read_pdf
from app.store import get_collection, store_chunks

logger = logging.getLogger("uvicorn.error")

MAX_UPLOAD_BYTES = 5 * 1024 * 1024    # 5 MB, the free instance has 512 MB of RAM
READ_BLOCK = 1024 * 1024
EMBED_BATCH = 50   # chunks embedded and stored at a time, so vectors never pile up in memory

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "out"

app = FastAPI(title="PDF Chat")


class AskRequest(BaseModel):
    question: str


def clear_collection():
    """Remove every chunk so a new upload replaces the previous document."""
    collection = get_collection()
    ids = collection.get(include=[])["ids"]
    if ids:
        collection.delete(ids=ids)


@app.post("/api/upload")
def upload(file: UploadFile = File(...)):
    filename = file.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only .pdf files are accepted.")

    tmp_path = None
    try:
        # Stream to disk and stop as soon as the size limit is crossed.
        size = 0
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = tmp.name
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

        pages = read_pdf(tmp_path)
        page_count = len(pages)
        chunks = chunk_pages(pages)
        del pages
        if not chunks:
            raise HTTPException(
                status_code=400,
                detail="No readable text found in this PDF. Scanned documents are not supported.",
            )

        # Embed and store one batch at a time, then drop its vectors.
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
def ask(body: AskRequest):
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question must not be empty.")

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
def status():
    count = get_collection().count()
    return {"has_document": count > 0, "chunk_count": count}


@app.get("/api/health")
def health():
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
