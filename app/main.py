# main.py
# The web server. FastAPI serves two things from one process:
#   1. a JSON API under /api (upload, ingest-url, ask, status, health)
#   2. the statically exported Next.js frontend at /
# One server on one origin means no CORS setup is needed.
#
# Start it with:  uvicorn app.main:app --port 8000

import asyncio
import json
import logging
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any, Literal

from google.genai import errors as genai_errors
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope
from pydantic import BaseModel

# config is imported through these modules. It checks the API keys and fails
# at startup with a clear message if GEMINI_API_KEY or COHERE_API_KEY is missing.
from app.answerer import answer_question, answer_question_stream
from app.article import ingest_article
from app.chunker import chunk_pages
from app.embedder import embed_chunks
from app.errors import IngestError
from app.i18n import Language
from app.language import detect_document_language
from app.loaded_summary import summarize_loaded
from app.locations import SOURCE_NOUN
from app.pdf_reader import read_pdf
from app.store import clear_source, get_source_info, store_chunks
from app.youtube import ingest_youtube

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024    # 5 MB, the free instance has 512 MB of RAM
READ_BLOCK = 1024 * 1024              # read the upload 1 MB at a time
EMBED_BATCH = 50   # chunks embedded and stored at a time, so vectors never pile up in memory

# Where `npm run build` puts the static frontend.
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "out"

app = FastAPI(title="ChatRag")

Source = Literal["pdf", "youtube", "article"]

# One job at a time per source. Two uploads or two videos at once would clear and
# refill the same collection and end up with a mix of both.
BUSY_LOCKS = {name: threading.Lock() for name in ("pdf", "youtube", "article")}
BUSY_MESSAGE = "Another file is still being processed. Wait for it to finish and try again."


class FrontendFiles(StaticFiles):
    """
    Serves the exported frontend, and fixes one naming mismatch in Next.js.

    When you hover a link, the browser asks for a small prefetch file such as
    /pdf/__next.pdf.__PAGE__.txt, but the export writes it as
    /pdf/__next.pdf/__PAGE__.txt. Without this the request is a 404 and the
    prefetch is wasted. We look for the nested file when the flat one is missing.
    """

    async def get_response(self, path: str, scope: Scope):
        response = await super().get_response(path, scope)
        if response.status_code == 404:
            nested = re.sub(r"(__next\.[^/.]+)\.([^/]+\.txt)$", r"\1/\2", path)
            if nested != path:
                return await super().get_response(nested, scope)
        return response


class AskRequest(BaseModel):
    """The JSON body of POST /api/ask and POST /api/ask/stream."""
    question: str
    source: Source = "pdf"
    language: Language = "auto"   # "auto" replies in the language the question is written in


class SummarizeRequest(BaseModel):
    """The JSON body of POST /api/summarize."""
    source: Source
    language: Language = "auto"   # "auto" writes the summary in the source's own language


class IngestRequest(BaseModel):
    """The JSON body of POST /api/ingest-url."""
    url: str
    source: Literal["youtube", "article"]
    language: Language = "auto"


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


def index_chunks(source: str, chunks: list[dict[str, Any]], doc_meta: dict[str, str]) -> int:
    """
    Replaces the stored document of one source with these chunks and returns the chunk count.
    Embeds and stores one batch at a time, then drops its vectors to save memory.
    """
    clear_source(source)
    count = 0
    # The document's language is worked out once, here, and stored with every chunk.
    # Questions in another language are rewritten into it before searching.
    sample = " ".join(c["text"] for c in chunks[:3])
    doc_meta = {**doc_meta, "language": detect_document_language(sample)}
    try:
        for i in range(0, len(chunks), EMBED_BATCH):
            batch = embed_chunks(chunks[i:i + EMBED_BATCH])
            count = store_chunks(batch, source, doc_meta)
            for c in batch:
                c.pop("vector", None)
    except Exception:
        clear_source(source)   # never leave half a document behind
        raise
    return count


@app.post("/api/upload")
def upload(file: UploadFile = File(...)) -> dict[str, Any]:
    """Reads a PDF, chunks it, embeds it and stores it. Replaces any earlier PDF."""
    filename = file.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only .pdf files are accepted.")

    if not BUSY_LOCKS["pdf"].acquire(blocking=False):
        raise HTTPException(status_code=429, detail=BUSY_MESSAGE)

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

        count = index_chunks(
            "pdf", chunks, {"title": filename, "meta": f"{page_count} pages"}
        )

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
        BUSY_LOCKS["pdf"].release()
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.post("/api/ingest-url")
def ingest_url(body: IngestRequest) -> dict[str, Any]:
    """
    Reads a YouTube video or an article, summarizes it, and stores it for questions.
    Replaces whatever was loaded for that source. Returns the structured summary.
    """
    url = body.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="Paste a link first.")

    lock = BUSY_LOCKS[body.source]
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=429, detail=BUSY_MESSAGE)

    try:
        ingest = ingest_youtube if body.source == "youtube" else ingest_article
        result = ingest(url, body.language)

        index_chunks(
            body.source,
            result.chunks,
            {
                "title": result.summary["title"],
                "meta": result.summary["meta"] or "",
                "url": result.url,
            },
        )
        return result.summary
    except IngestError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)
    except HTTPException:
        raise
    except Exception:
        # The details go to the log. The visitor gets a message they can act on.
        logger.exception("Ingest failed for %s", body.source)
        raise HTTPException(
            status_code=500,
            detail="Something went wrong while reading that link. Try again in a moment.",
        )
    finally:
        lock.release()


@app.post("/api/summarize")
def summarize(body: SummarizeRequest) -> dict[str, Any]:
    """
    Writes the summary of what is already loaded, in the chosen language. For a PDF this is
    the Summarize button (chat works without it). For a video or article it is how a summary
    is rewritten in another language, without downloading or watching anything again.
    """
    lock = BUSY_LOCKS[body.source]
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=429, detail=BUSY_MESSAGE)
    try:
        return summarize_loaded(body.source, body.language)
    except IngestError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)
    except Exception:
        logger.exception("Summary failed")
        raise HTTPException(
            status_code=500,
            detail="Something went wrong while summarizing. Try again in a moment.",
        )
    finally:
        lock.release()


@app.post("/api/ask")
def ask(body: AskRequest) -> dict[str, Any]:
    """Answers one question about one source. Returns answer, sources, rejected."""
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question must not be empty.")

    # 409 tells the frontend the source is gone (for example after a restart
    # on the free plan), so it can ask the user to load it again.
    if get_source_info(body.source) is None:
        raise HTTPException(
            status_code=409,
            detail=f"No {SOURCE_NOUN[body.source]} is loaded. Load one first.",
        )

    try:
        result = answer_question(question, source=body.source, language=body.language)
    except Exception as e:
        logger.exception("Answering failed")
        message = answer_error_message(e)
        raise HTTPException(status_code=429 if message == RATE_LIMITED else 500, detail=message)

    return {
        "answer": result["answer"],
        "sources": result["sources"],
        "rejected": result["rejected"],
    }


RATE_LIMITED = "Gemini is getting too many requests right now. Wait a minute and try again."
ANSWER_FAILED = "The answer could not be generated. Please try again."


def answer_error_message(e: Exception) -> str:
    """The message shown when generating an answer fails: say what to do for a rate limit."""
    if isinstance(e, genai_errors.ClientError) and e.code == 429:
        return RATE_LIMITED
    return ANSWER_FAILED


def sse(kind: str, data: dict[str, Any]) -> str:
    """One Server-Sent Event: an event name and a JSON payload, ended by a blank line."""
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/api/ask/stream")
async def ask_stream(body: AskRequest):
    """
    Like /api/ask, but the answer arrives piece by piece as Server-Sent Events:
      token    {"text"}                         a piece of the answer
      done     {"answer", "sources", "rejected": false}   the answer passed the guardrail
      replace  {"answer", "sources", "rejected": true}    it did not: show this instead
      error    {"message"}                      something failed
    If the question is blocked or nothing relevant is found, nothing is streamed: the
    reply is plain JSON, exactly like /api/ask.

    The whole job runs in one background thread (so tracing and the guardrails behave as
    they do for a normal answer) and hands events to this function through a queue.
    """
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question must not be empty.")

    if await asyncio.to_thread(get_source_info, body.source) is None:
        raise HTTPException(
            status_code=409,
            detail=f"No {SOURCE_NOUN[body.source]} is loaded. Load one first.",
        )

    loop = asyncio.get_running_loop()
    events: asyncio.Queue[tuple[str, dict[str, Any] | None]] = asyncio.Queue()
    stop = threading.Event()   # set when the browser goes away or the user presses Stop

    def emit(kind: str, data: dict[str, Any] | None) -> None:
        loop.call_soon_threadsafe(events.put_nowait, (kind, data))

    def work() -> None:
        try:
            answer_question_stream(question, body.source, body.language, emit, stop.is_set)
        except Exception as e:
            logger.exception("Streaming answer failed")
            emit("error", {"message": answer_error_message(e)})
        finally:
            emit("end", None)

    threading.Thread(target=work, daemon=True).start()

    kind, data = await events.get()   # the first event decides what kind of reply this is
    if kind == "rejected":
        stop.set()
        return JSONResponse({"answer": data["answer"], "sources": [], "rejected": True})
    if kind in ("error", "end"):
        stop.set()
        message = (data or {}).get("message", ANSWER_FAILED)
        raise HTTPException(status_code=429 if message == RATE_LIMITED else 500, detail=message)

    async def stream():
        try:
            yield sse(kind, data or {})
            while True:
                kind_, data_ = await events.get()
                if kind_ == "end":
                    break
                yield sse(kind_, data_ or {})
        finally:
            stop.set()   # the browser disconnected: stop asking Gemini for more

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",   # tells proxies (nginx, Render) not to hold the stream back
        },
    )


@app.get("/api/status")
def status(source: Source = "pdf") -> dict[str, Any]:
    """
    Tells the frontend whether a source has something loaded, and what.
    For a video or article it also returns the summary, so a page reload can
    show the summary card again.
    """
    info = get_source_info(source)
    if info is None:
        return {
            "has_document": False, "chunk_count": 0,
            "title": None, "meta": None, "url": None, "summary": None,
        }

    summary = None
    if info["summary_json"]:
        try:
            summary = json.loads(info["summary_json"])
        except ValueError:
            summary = None
        # A summary saved by an older version has no overview. Treat it as missing.
        if not isinstance(summary, dict) or "overview" not in summary:
            summary = None

    return {
        "has_document": True,
        "chunk_count": info["chunk_count"],
        "language": info["language"],
        "title": info["title"],
        "meta": info["meta"] or None,
        "url": info["url"],
        "summary": summary,
    }


@app.get("/api/health")
def health() -> dict[str, str]:
    """Cheap check used by Render's health check and by the frontend to wake the server."""
    return {"status": "ok"}


# Mounted last so it never shadows the /api routes above.
if FRONTEND_DIR.is_dir():
    app.mount("/", FrontendFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
else:
    logger.warning(
        "Frontend build not found at %s. Serving the API only.", FRONTEND_DIR
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
