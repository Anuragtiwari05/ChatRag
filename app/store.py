# store.py
# Job of this file: put chunks and their vectors into Chroma,
# and later, search them.

from typing import Any

import chromadb

from app.config import CHROMA_PATH, COLLECTION_NAME

# PersistentClient writes to disk, so the data survives after the script ends.
# The alternative, chromadb.Client(), keeps everything in memory and loses it on exit.
# Note: on Render's free plan the disk itself is temporary, so it is wiped on restart.
client = chromadb.PersistentClient(path=CHROMA_PATH)


def get_collection() -> Any:
    """
    A collection is like a table inside the database.
    get_or_create means this is safe to call on every run,
    instead of crashing the second time because it already exists.
    """
    return client.get_or_create_collection(name=COLLECTION_NAME)


def store_chunks(chunks: list[dict[str, Any]]) -> int:
    """
    Writes chunks into Chroma and returns the total number of chunks stored.

    Chroma wants four parallel lists, all the same length and in the
    same order. Item 0 of each list describes the same chunk.
    """
    collection = get_collection()

    ids = [str(c["chunk_id"]) for c in chunks]          # ids must be strings
    documents = [c["text"] for c in chunks]             # the original text
    embeddings = [c["vector"] for c in chunks]          # the numbers we search on
    metadatas = [{"page": c["page"]} for c in chunks]   # extra info we want back later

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
