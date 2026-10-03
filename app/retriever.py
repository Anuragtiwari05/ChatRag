# retriever.py
# Job of this file: take a question, return the most relevant chunks.
# No LLM involved here at all. This is pure search.

from app.config import TOP_K
from app.embedder import embed_query
from app.store import get_collection


def retrieve(question, top_k=TOP_K):
    """
    Returns a list of dicts:
    [{"text": "...", "page": 3, "distance": 0.21}, ...]
    Closest match first.
    """

    # Embed the question with the SAME model used for the chunks,
    # and with task_type RETRIEVAL_QUERY instead of RETRIEVAL_DOCUMENT.
    query_vector = embed_query(question)

    collection = get_collection()

    results = collection.query(
        query_embeddings=[query_vector],   # a list, because you can ask several at once
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )

    # Chroma returns lists of lists, one inner list per question asked.
    # We only asked one question, so we take index 0 of each.
    documents = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]

    hits = []
    for text, meta, distance in zip(documents, metadatas, distances):
        hits.append({
            "text": text,
            "page": meta["page"],
            "distance": distance,
        })

    return hits