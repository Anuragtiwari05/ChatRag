# retriever.py
# Job of this file: take a question, return the most relevant chunks.
# Two stages: cheap vector search to get 20, then reranking to pick 5.

from typing import Any

from langfuse import observe   # Langfuse decorator for tracing

from app.config import RETRIEVE_K
from app.embedder import embed_query
from app.reranker import rerank
from app.store import get_collection


# @observe records this function as a step called "retrieve" in Langfuse.
# It automatically saves the input (question) and output (the hits) and the time taken.
@observe(name="retrieve")
def retrieve(
    question: str,
    source: str = "pdf",
    top_k: int = RETRIEVE_K,
    use_rerank: bool = True,
) -> list[dict[str, Any]]:
    """
    Returns a list of dicts, best match first. Searches only the collection of
    the given source ("pdf", "youtube" or "article").

    use_rerank is a switch so you can run the same question both ways and
    compare. Without it you would have to edit code to A/B test, which means
    you would not bother.
    """

    query_vector = embed_query(question)
    collection = get_collection(source)

    results = collection.query(
        query_embeddings=[query_vector],
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )

    documents = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]

    hits = []
    for text, meta, distance in zip(documents, metadatas, distances):
        hits.append({
            "text": text,
            "location": meta["location"],
            "distance": distance,
        })

    if use_rerank:
        return rerank(question, hits)

    return hits
