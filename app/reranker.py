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

import logging
import time
from typing import Any

import cohere
import httpx
from cohere.errors import (
    GatewayTimeoutError,
    InternalServerError,
    ServiceUnavailableError,
    TooManyRequestsError,
)
from langfuse import observe   # Langfuse decorator for tracing

from app.config import COHERE_API_KEY, COHERE_TIMEOUT_SECONDS, RERANK_MODEL, TOP_K

logger = logging.getLogger(__name__)

# timeout is in seconds. max_retries=0 turns off the SDK's own hidden retries,
# so rerank_with_retry below is the only retry policy and its timing is clear.
client = cohere.ClientV2(
    api_key=COHERE_API_KEY,
    timeout=COHERE_TIMEOUT_SECONDS,
    max_retries=0,
)

# A hit from the retriever: {"text", "location", "distance"}
Hit = dict[str, Any]

# Errors that are worth retrying because they usually go away by themselves:
# the service is overloaded (500, 503, 504), we are going too fast (429), or
# the network timed out or dropped.
# Errors NOT in this list (400 bad request, 401 wrong key, 404 wrong model name)
# are our own mistakes. Retrying them would only repeat the same failure.
TEMPORARY_ERRORS = (
    InternalServerError,
    ServiceUnavailableError,
    GatewayTimeoutError,
    TooManyRequestsError,
    httpx.TimeoutException,
    httpx.TransportError,
)


def rerank_with_retry(question: str, documents: list[str], top_k: int, attempts: int = 3) -> Any:
    """
    Calls Cohere rerank, retrying temporary errors with exponential backoff:
    wait 1s, then 2s, then give up. Same idea as generate_with_retry in answerer.py.
    Permanent errors (like a wrong model name) are raised immediately.
    """
    for attempt in range(attempts):
        try:
            return client.rerank(
                model=RERANK_MODEL,
                query=question,
                documents=documents,
                top_n=top_k,
            )
        except TEMPORARY_ERRORS as e:
            if attempt == attempts - 1:
                raise                      # out of attempts, let it fail properly
            wait = 2 ** attempt            # 1, then 2 seconds
            logger.warning("Cohere rerank failed (%s), retrying in %ss...", type(e).__name__, wait)
            time.sleep(wait)


# Records the rerank step separately in Langfuse, so you can see its time and
# which chunks it picked, compared to what the retriever sent in.
@observe(name="rerank")
def rerank(question: str, hits: list[Hit], top_k: int = TOP_K) -> list[Hit]:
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

    response = rerank_with_retry(question, documents, top_k)

    reranked = []
    for item in response.results:
        # item.index points back into the list we sent, which is how we recover
        # the location and distance. Cohere only ever saw the raw text and
        # knows nothing about pages or timestamps, so that mapping has to happen here.
        original = hits[item.index]
        reranked.append({
            "text": original["text"],
            "location": original["location"],
            "distance": original["distance"],
            "rerank_score": item.relevance_score,
            "original_rank": item.index + 1,   # where it ranked BEFORE reranking
        })

    return reranked
