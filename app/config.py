# config.py
# One place for every setting in this project.
# Nothing here does real work. It just holds values other files import.

import os                          # lets Python read environment variables
from dotenv import load_dotenv     # reads the .env file into those variables

# Reads .env from the project root and loads its contents.
# Without this line, .env is just a text file nobody opens.
load_dotenv()

# Pull the key out of the environment.
# os.getenv returns None if the name is not found, instead of crashing.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Fail fast.
# If the key is missing, stop right here with a clear message,
# instead of failing 200 lines later with a confusing error from Google.
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is missing. Check your .env file.")

# Two different models, because they do two different jobs.
EMBEDDING_MODEL = "gemini-embedding-001"   # turns text into numbers, used for searching
CHAT_MODEL = "gemini-2.5-flash"            # writes the final answer in English

# ---- Tuning knobs. These change answer quality. ----

CHUNK_SIZE = 250      # words per chunk. Too small loses context, too big wastes tokens.
CHUNK_OVERLAP = 50   # words repeated from the previous chunk, so a sentence
                      # cut in half still appears whole somewhere.
TOP_K = 5             # how many chunks to retrieve per question.
                      # Too few misses the answer, too many adds noise and cost.

# ---- Where Chroma keeps its data ----

CHROMA_PATH = "./chroma_db"      # folder on disk, created automatically on first run
COLLECTION_NAME = "pdf_chunks"   # like a table name inside that folder