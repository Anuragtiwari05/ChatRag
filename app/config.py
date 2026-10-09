# config.py
# One place for every setting in this project.
# Nothing here does real work. It just holds values other files import.

import os                          # lets Python read environment variables
from dotenv import load_dotenv     # reads the .env file into those variables

# Reads .env from the project root and loads its contents.
# Without this line, .env is just a text file nobody opens.
load_dotenv()

# ---- API keys ----
# Fail fast: if a key is missing, stop here with a clear message instead of
# failing 200 lines later with a confusing error from the provider.

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is missing. Check your .env file.")

COHERE_API_KEY = os.getenv("COHERE_API_KEY")
if not COHERE_API_KEY:
    raise ValueError("COHERE_API_KEY is missing. Check your .env file.")

# ---- Models. Three jobs, three models. ----

EMBEDDING_MODEL = "gemini-embedding-001"   # text to numbers, for searching
CHAT_MODEL = "gemini-3.5-flash-lite"            # writes the final answer
RERANK_MODEL = "rerank-v3.5"               # reorders chunks by true relevance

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