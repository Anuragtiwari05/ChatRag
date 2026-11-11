# store.py
# Job of this file: put chunks and their vectors into Chroma,
# and later, search them. There is one collection per source
# ("pdf", "youtube", "article"), so loading a video never wipes the PDF.

from typing import Any

import chromadb

from app.config import CHROMA_PATH, COLLECTION_NAMES
from app.locations import SUMMARY_LOCATION

# PersistentClient writes to disk, so the data survives after the script ends.
# The alternative, chromadb.Client(), keeps everything in memory and loses it on exit.
# Note: on Render's free plan the disk itself is temporary, so it is wiped on restart.
client = chromadb.PersistentClient(path=CHROMA_PATH)


def get_collection(source: str = "pdf") -> Any:
    """
    A collection is like a table inside the database.
    get_or_create means this is safe to call on every run,
    instead of crashing the second time because it already exists.
    """
    return client.get_or_create_collection(name=COLLECTION_NAMES[source])


def clear_source(source: str) -> None:
    """Removes every chunk of one source so a new document replaces the old one."""
    collection = get_collection(source)
    ids = collection.get(include=[])["ids"]
    if ids:
        collection.delete(ids=ids)


def store_chunks(
    chunks: list[dict[str, Any]],
    source: str = "pdf",
    doc_meta: dict[str, str] | None = None,
) -> int:
    """
    Writes chunks into Chroma and returns the total number of chunks stored.

    Chroma wants four parallel lists, all the same length and in the
    same order. Item 0 of each list describes the same chunk.

    doc_meta (title, meta, url) is copied onto every chunk, which is how
    get_source_info can later tell what is loaded without a separate table.
    A chunk may also carry "extra": more metadata for that one chunk only.
    """
    collection = get_collection(source)
    doc_meta = doc_meta or {}

    ids = [str(c["chunk_id"]) for c in chunks]          # ids must be strings
    documents = [c["text"] for c in chunks]             # the original text
    embeddings = [c["vector"] for c in chunks]          # the numbers we search on
    metadatas = []                                      # extra info we want back later
    for c in chunks:
        meta: dict[str, Any] = {"location": c["location"], **doc_meta, **c.get("extra", {})}
        if "page" in c:
            meta["page"] = c["page"]
        metadatas.append(meta)

    # upsert, not add.
    # add throws an error if an id already exists, so re-running this script
    # would either crash or quietly pile up duplicate chunks.
    # upsert overwrites instead, which makes the script safe to re-run.
    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
    )

    return collection.count()


def get_source_info(source: str) -> dict[str, Any] | None:
    """
    Describes what is loaded for a source, or None when nothing is.
    Returns {"chunk_count", "title", "meta", "url", "language", "summary_json"}; each text
    field is None when it was not stored.
    """
    collection = get_collection(source)
    count = collection.count()
    if count == 0:
        return None

    first = collection.get(limit=1, include=["metadatas"])["metadatas"][0] or {}
    info: dict[str, Any] = {
        "chunk_count": count,
        "title": first.get("title"),
        "meta": first.get("meta"),
        "url": first.get("url"),
        "language": first.get("language") or "english",   # the document's own language
        "summary_json": None,
    }
    found = collection.get(
        where={"location": SUMMARY_LOCATION}, limit=1, include=["metadatas"]
    )["metadatas"]
    if found:
        info["summary_json"] = (found[0] or {}).get("summary_json")
    return info
