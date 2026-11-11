# config.py
# One place for every setting in this project.
# Nothing here does real work. It just holds values other files import,
# plus two start-up jobs: switch on logging and check the API keys.

import logging
import os                          # lets Python read environment variables
from dotenv import load_dotenv     # reads the .env file into those variables

# Reads .env from the project root and loads its contents.
# Without this line, .env is just a text file nobody opens.
# On Render there is no .env file: the dashboard sets real environment
# variables instead, and load_dotenv() simply finds nothing to load.
load_dotenv()

# ---- Logging ----
# One format for every file. Other files do: logger = logging.getLogger(__name__)
# INFO level shows normal events (retries, uploads), WARNING shows problems.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ---- API keys ----
# Fail fast: if a required key is missing, stop here with a clear message
# instead of failing 200 lines later with a confusing error from the provider.

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
COHERE_API_KEY = os.getenv("COHERE_API_KEY")

# Collect ALL missing names first, so one deploy attempt shows the full list
# instead of making you fix them one at a time.
_missing = [
    name
    for name, value in (("GEMINI_API_KEY", GEMINI_API_KEY), ("COHERE_API_KEY", COHERE_API_KEY))
    if not value
]
if _missing:
    raise ValueError(
        f"Missing required environment variable(s): {', '.join(_missing)}. "
        "Set them in your .env file locally, or in the Render dashboard "
        "under Environment."
    )

# ---- Langfuse (optional) ----
# Langfuse only adds tracing. If its keys are missing the app must still start,
# so we switch tracing off instead of raising an error. The @observe decorators
# and score calls in the code then quietly do nothing.
if not os.getenv("LANGFUSE_HOST"):
    os.environ.pop("LANGFUSE_HOST", None)   # an empty value would override the SDK default
LANGFUSE_ENABLED = bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))
if not LANGFUSE_ENABLED:
    os.environ["LANGFUSE_TRACING_ENABLED"] = "false"   # read by the Langfuse SDK
    logger.warning(
        "LANGFUSE_PUBLIC_KEY or LANGFUSE_SECRET_KEY is not set. Tracing is turned off."
    )

# ---- Models. Three jobs, three models. ----

EMBEDDING_MODEL = "gemini-embedding-001"   # text to numbers, for searching
CHAT_MODEL = "gemini-3.5-flash-lite"            # writes the final answer
RERANK_MODEL = "rerank-v3.5"               # reorders chunks by true relevance

# ---- Network timeouts ----
# Without a timeout, one stuck request can hang the whole app forever.
# Generous enough for a slow answer, short enough to fail and let the user retry.
GEMINI_TIMEOUT_SECONDS = 60
COHERE_TIMEOUT_SECONDS = 30

# ---- Chunking ----

CHUNK_SIZE = 250      # words per chunk. Too small loses context, too big wastes tokens.
CHUNK_OVERLAP = 50    # words repeated from the previous chunk, so a sentence
                      # cut in half still appears whole somewhere.

# ---- Retrieval. Retrieve many, keep few. ----
# The vector search is good at NOT missing the answer (recall).
# The reranker is good at picking the best one (precision).

RETRIEVE_K = 20   # how many chunks the vector search pulls
TOP_K = 5         # how many survive reranking and reach the LLM

# ---- Where Chroma keeps its data ----

import os as _os
# The folder is created automatically on first run. CHROMA_PATH is only set by evaluate_auto.py,
# so an evaluation never reads or overwrites the documents you loaded in the app.
CHROMA_PATH = _os.getenv("CHROMA_PATH", "./chroma_db")

# One collection per source, so loading a video never wipes the PDF.
SOURCES = ("pdf", "youtube", "article")
COLLECTION_NAMES = {"pdf": "pdf", "youtube": "youtube", "article": "article"}

# ---- YouTube and article ingestion ----

# Summarizing a video sends it to Gemini, which can take 30 to 90 seconds.
# The normal 60 second timeout would cut that off, so ingestion has its own.
INGEST_TIMEOUT_SECONDS = 170

MAX_VIDEO_SECONDS = 60 * 60       # videos longer than 60 minutes are rejected
MAX_ARTICLE_CHARS = 100_000       # longer articles are cut here (about 16,000 words)
SUMMARY_INPUT_CHARS = 60_000      # how much article text is sent to the summary call
PDF_SUMMARY_CHARS = 300_000       # how much PDF text is sent to the summary call (about 75,000 tokens)
MAX_PAGE_BYTES = 3 * 1024 * 1024  # largest web page we download, protects the 512 MB instance
FETCH_TIMEOUT_SECONDS = 15

# Video transcripts are cut into smaller chunks than PDF pages, so a citation
# like (12:30) points to within about a minute of speech.
VIDEO_CHUNK_SIZE = 150
VIDEO_CHUNK_OVERLAP = 30
