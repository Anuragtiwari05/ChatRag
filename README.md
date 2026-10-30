# PDF Chat

Upload a PDF, ask questions, get answers with page citations. If the answer isn't in the document, it says so instead of guessing.

**Live demo: https://chatwithpdf-1-r55u.onrender.com/**

> The demo runs on Render's free plan. After 15 minutes without traffic it goes to sleep, so the first visit can take about a minute to wake up. Uploaded documents are not kept across restarts.

## How it works

```
PDF -> read pages -> chunk -> embed (Gemini) -> store (Chroma)
                                                    |
question -> input guardrail -> vector search (top 20) -> rerank (Cohere, top 5)
         -> distance check -> answer (Gemini) -> output guardrail -> answer + page sources
```

| Step | What it does | Code |
| --- | --- | --- |
| Read | Extracts text page by page with PyMuPDF | `app/pdf_reader.py` |
| Chunk | 250-word chunks with 50 words of overlap, page numbers kept | `app/chunker.py` |
| Embed + store | `gemini-embedding-001` vectors saved in a local Chroma collection | `app/embedder.py`, `app/store.py` |
| Retrieve + rerank | Pull 20 candidates by vector search, rerank with Cohere `rerank-v3.5`, keep 5 | `app/retriever.py`, `app/reranker.py` |
| Answer | Gemini writes the answer using only those chunks, citing pages | `app/answerer.py` |
| Guardrails | Blocks malicious or oversized questions before retrieval, and blocks answers with fake citations or that the judge finds ungrounded | `app/guardrails.py` |
| Tracing | Optional Langfuse traces and a groundedness score per answer | `app/answerer.py` |

## Tech stack

- **Backend:** Python 3.11, FastAPI, Uvicorn
- **Frontend:** Next.js (static export), React, Tailwind CSS
- **AI:** Google Gemini (embeddings and answers), Cohere (reranking)
- **Vector store:** ChromaDB
- **Observability:** Langfuse (optional)
- **Deployment:** Docker on Render

## Project structure

```
app/                FastAPI app and the RAG pipeline
frontend/           Next.js UI (app/, components/, lib/api.ts)
tests/questions.py  Question set used by the evaluation scripts
evaluate.py         Interactive evaluation run, saves results_<label>.json
compare_results.py  Compares two saved evaluation runs
run.py              Prints retrieval with and without reranking side by side
Dockerfile          Two-stage build: Node builds the frontend, Python runs everything
render.yaml         Render Blueprint
```

## Environment variables

| Name | Required | Description |
| --- | --- | --- |
| `GEMINI_API_KEY` | yes | Google Gemini key, from [Google AI Studio](https://aistudio.google.com/apikey) |
| `COHERE_API_KEY` | yes | Cohere key, from the [Cohere dashboard](https://dashboard.cohere.com/api-keys) |
| `LANGFUSE_PUBLIC_KEY` | no | Langfuse public key (`pk-lf-...`). Tracing is off without it |
| `LANGFUSE_SECRET_KEY` | no | Langfuse secret key (`sk-lf-...`) |
| `LANGFUSE_HOST` | no | Langfuse region URL, e.g. `https://cloud.langfuse.com` |
| `PORT` | no | Port to listen on. Defaults to `8000`. Render sets it automatically |

The app refuses to start if either required key is missing. For local development, copy `.env.example` to `.env` and fill it in. Never commit `.env`.

## Run locally

### Backend

```bash
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/upload` | Upload a PDF (max 5 MB). Replaces any earlier document |
| `POST` | `/api/ask` | Body `{"question": "..."}`. Returns `answer`, `sources`, `rejected` |
| `GET` | `/api/status` | Whether a document is currently loaded |
| `GET` | `/api/health` | Health check used by Render |

### Frontend

With the backend running on port 8000:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. In development `next.config.js` proxies `/api/*` to `http://127.0.0.1:8000`.

To test the production setup, run `npm run build` in `frontend/`, then start the backend. It serves `frontend/out` at `/`. If that folder doesn't exist the backend logs a warning and serves the API only.

## Evaluation

`evaluate.py` runs the questions in `tests/questions.py` against the loaded PDF and asks you to grade each answer (`y`, `p` for partial, `n`). Results are saved by label so you can compare changes:

```bash
python evaluate.py baseline
python evaluate.py after-reranking
python compare_results.py baseline after-reranking
```

## Deploy on Render

The whole app ships as one Docker container: FastAPI serves the API under `/api` and the statically exported frontend at `/`, so there is one origin and no CORS setup.

1. Push the repository to GitHub.
2. On [render.com](https://render.com), choose **New + > Blueprint** and select the repo. Render reads `render.yaml`.
3. Enter `GEMINI_API_KEY` and `COHERE_API_KEY` (and optionally the Langfuse values) when asked.
4. Deploy. The first build takes several minutes because the frontend is built inside the container.

Free plan notes:

- `autoDeploy` redeploys on every push to `main`.
- The service sleeps after 15 minutes idle and takes about a minute to wake. The UI shows a "Waking up the server" notice meanwhile.
- RAM is 512 MB, so uploads are limited to 5 MB.
- Storage is ephemeral. Chroma writes to the instance's disk, so a restart wipes the document and the UI asks the user to upload again.
- Scanned PDFs without a text layer are not supported.

Step-by-step instructions, including a manual Web Service setup, are in [DEPLOY.md](DEPLOY.md).
