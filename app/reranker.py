# reranker.py
# Job of this file: take 20 roughly relevant chunks and pick the best 5.
#
# Why this is different from the vector search:
# Embeddings are made INDEPENDENTLY. The question becomes a vector, each chunk
# becomes a vector, and only then are the two compared. Neither ever "saw" the
# other.
# A reranker reads the question and the chunk TOGETHER and scores how well that
# specific chunk answers that specific question. Slower per item, far more
# accurate. So you use the cheap method to narrow 68 chunks down to 20, and the
# expensive method to narrow 20 down to 5.

import cohere
from langfuse import observe   # NEW: Langfuse decorator for tracing

from app.config import COHERE_API_KEY, RERANK_MODEL, TOP_K

client = cohere.ClientV2(api_key=COHERE_API_KEY)


# NEW: records the rerank step separately, so you can see its time and which
# chunks it picked, compared to what the retriever sent in.
@observe(name="rerank")
def rerank(question, hits, top_k=TOP_K):
    """
    Takes the retrieved hits, returns the best top_k, reordered.
    Adds a "rerank_score" to each one. Higher is better, which is the
    opposite of Chroma's distance where lower is better. Easy to mix up.
    """

    # Guard against an empty list. Sending nothing to the API would error,
    # and an empty result is a perfectly valid thing to pass straight through.
    if not hits:
        return []

    documents = [h["text"] for h in hits]

    response = client.rerank(
        model=RERANK_MODEL,
        query=question,
        documents=documents,
        top_n=top_k,
    )

    reranked = []
    for item in response.results:
        # item.index points back into the list we sent, which is how we recover
        # the page number and distance. Cohere only ever saw the raw text and
        # knows nothing about pages, so that mapping has to happen here.
        original = hits[item.index]
        reranked.append({
            "text": original["text"],
            "page": original["page"],
            "distance": original["distance"],
            "rerank_score": item.relevance_score,
            "original_rank": item.index + 1,   # where it ranked BEFORE reranking
        })

    return reranked