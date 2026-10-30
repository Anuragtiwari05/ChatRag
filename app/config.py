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

CHROMA_PATH = "./chroma_db"      # folder on disk, created automatically on first run
COLLECTION_NAME = "pdf_chunks"   # like a table name inside that folder
