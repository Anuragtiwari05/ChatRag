# embedder.py
# Job of this file: turn text into vectors using Gemini.
# Documents and questions are embedded slightly differently, hence two functions.

import logging
import math
from typing import Any

from google import genai
from google.genai import types

from app.config import GEMINI_API_KEY, EMBEDDING_MODEL, GEMINI_TIMEOUT_SECONDS

logger = logging.getLogger(__name__)

# One client, created once when this file is first imported.
# Creating a client per call would be slow and wasteful.
# The timeout (in milliseconds) stops a stuck request from hanging forever.
client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_SECONDS * 1000),
)

OUTPUT_DIM = 768   # shrink from the default 3072. Smaller is faster and cheaper.


def normalise(vector: list[float]) -> list[float]:
    """
    Scales a vector so its length is exactly 1.

    Why this is needed: cosine similarity only cares about DIRECTION,
    not magnitude. Gemini returns length-1 vectors at the full 3072
    dimensions, but once you shrink the output, that guarantee is gone.
    Without this, a plain dot product is no longer cosine similarity
    and your scores come out small and squashed together.
    """
    length = math.sqrt(sum(x * x for x in vector))
    return [x / length for x in vector]


def embed_texts(texts: list[str], task_type: str) -> list[list[float]]:
    """
    Takes a list of strings, returns a list of normalised vectors.
    task_type tells Gemini whether this text is a document or a question.
    """

    response = client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=texts,
        config=types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=OUTPUT_DIM,
        ),
    )

    # response.embeddings is a list of objects. We want the raw numbers,
    # normalised so they are safe to compare and safe to store.
    return [normalise(e.values) for e in response.embeddings]


def embed_chunks(chunks: list[dict[str, Any]], batch_size: int = 50) -> list[dict[str, Any]]:
    """
    Embeds a list of chunk dicts and attaches the vector to each one.
    Sends them in batches instead of one by one, which is far faster
    and uses far fewer API calls.
    """

    for i in range(0, len(chunks), batch_size):
        batch = chunks[i:i + batch_size]
        texts = [c["text"] for c in batch]

        vectors = embed_texts(texts, task_type="RETRIEVAL_DOCUMENT")

        # zip pairs each chunk with its matching vector, in order.
        for chunk, vector in zip(batch, vectors):
            chunk["vector"] = vector

        logger.info("Embedded %d / %d", min(i + batch_size, len(chunks)), len(chunks))

    return chunks


def embed_query(question: str) -> list[float]:
    """
    Embeds a single question. Returns one vector, not a list of them.
    """
    return embed_texts([question], task_type="RETRIEVAL_QUERY")[0]
