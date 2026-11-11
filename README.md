# ChatRag

Ask a PDF, a YouTube video or an article. ChatRag reads it, writes a structured summary, and answers your questions with the **page, timestamp or section** each answer came from. If the answer isn't in the source, it says so instead of guessing.

**Live demo: https://chatwithpdf-1-r55u.onrender.com/**

> The demo runs on Render's free plan. After 15 minutes without traffic it goes to sleep, so the first visit can take about a minute to wake up. Nothing is kept across restarts: every visit starts empty.

![ChatRag home page](docs/screenshots/home.png)

## What it does

- **Three sources, three pages.** PDF (`/pdf`), YouTube (`/youtube`) and Article (`/article`). Each has its own vector collection, so loading a video never wipes your PDF.
- **Structured summaries.** Videos and articles are summarized when you add them. A PDF is summarized when you press **Summarize** (chat works without it). Every summary has the same shape: TL;DR, overview, key points (a bold heading, the details, and a chip showing where it comes from), notable details, takeaways, an outline and suggested questions.
- **Answers you can check.** Answers are written in Markdown (a direct answer, then bullets, bold labels or a table to fit the question). Citation pills sit under each answer: `Page 4` for PDFs, a clickable `12:30` for videos, `Section 3` for articles.
- **Guardrails.** Malicious or oversized questions are blocked before retrieval. Answers with fake citations, or that a judge finds ungrounded, are blocked after.
- **Mobile ready.** Tested from 360 px up. A compact segmented nav, a chat box that sticks to the bottom of the screen and respects the iPhone home bar, 16 px inputs, 44 px touch targets, and tables that scroll inside their own box.
- **Motion that means something.** One entrance moment on the home page, a staged loader while a summary is written, and a section by section reveal of the summary. All of it respects `prefers-reduced-motion`.

| PDF chat | PDF summary |
| --- | --- |
| ![Chatting with a PDF](docs/screenshots/pdf-chat.png) | ![PDF summary overview](docs/screenshots/pdf-summary.png) |

| YouTube summary | Article summary |
| --- | --- |
| ![YouTube summary](docs/screenshots/youtube-summary.png) | ![Article summary](docs/screenshots/article-summary.png) |

On a phone:

<p>
  <img src="docs/screenshots/mobile-home.png" alt="Home on a phone" width="30%">
  <img src="docs/screenshots/mobile-pdf.png" alt="PDF page on a phone" width="30%">
  <img src="docs/screenshots/mobile-youtube.png" alt="YouTube page on a phone" width="30%">
</p>

## How it works

```
PDF     -> read pages            -> chunk ("Page 4")   \
YouTube -> Gemini watches video  -> chunk ("12:30")     > embed (Gemini) -> store (Chroma, one collection each)
Article -> trafilatura extracts  -> chunk ("Section 3") /

question -> input guardrail -> vector search (top 20) -> rerank (Cohere, top 5)
         -> distance check -> answer (Gemini, Markdown + citations) -> output guardrail
         -> answer + citation pills
```

| Step | What it does | Code |
| --- | --- | --- |
| Read | PDF: text page by page with PyMuPDF. YouTube: Gemini watches the video from its link and writes a timestamped transcript. Article: trafilatura extracts the text, split into sections | `app/pdf_reader.py`, `app/youtube.py`, `app/article.py` |
| Chunk | 250-word chunks with 50 words of overlap (150 for video transcripts). Each chunk keeps a location label: `Page 4`, `12:30` or `Section 3` | `app/chunker.py`, `app/locations.py` |
| Summarize | One Gemini call returns the structured summary as JSON (validated, retried once if invalid). The TL;DR and key points are also stored as an extra chunk located `summary`, so broad questions like "what is this about?" get answered | `app/summarizer.py`, `app/pdf_summary.py` |
| Embed + store | `gemini-embedding-001` vectors saved in local Chroma collections | `app/embedder.py`, `app/store.py` |
| Retrieve + rerank | Pull 20 candidates by vector search, rerank with Cohere `rerank-v3.5`, keep 5 | `app/retriever.py`, `app/reranker.py` |
| Answer | Gemini answers from those chunks only. It returns the Markdown text and the citations as separate fields, so the text has no "(Page 4)" clutter | `app/answerer.py` |
| Guardrails | Blocks bad questions before retrieval, and answers with fake citations or that the judge finds ungrounded | `app/guardrails.py` |
| Tracing | Optional Langfuse traces and a groundedness score per answer | `app/answerer.py` |

## Tech stack

- **Backend:** Python 3.11, FastAPI, Uvicorn
- **Frontend:** Next.js (static export), React, Tailwind CSS, Framer Motion
- **AI:** Google Gemini (video, embeddings, summaries, answers), Cohere (reranking)
- **Vector store:** ChromaDB
- **Observability:** Langfuse (optional)
- **Deployment:** Docker on Render

## Project structure

```
app/                FastAPI app and the RAG pipeline
frontend/           Next.js UI (app/ routes, components/, lib/)
docs/screenshots/   Images used in this README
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
| `POST` | `/api/upload` | Upload a PDF (max 5 MB). Replaces the earlier PDF |
| `POST` | `/api/summarize` | Body `{"source": "pdf"}`. Writes the summary of the loaded PDF |
| `POST` | `/api/ingest-url` | Body `{"url": "...", "source": "youtube" or "article"}`. Reads, summarizes and indexes it, returns the summary. Videos are capped at 60 minutes |
| `POST` | `/api/ask` | Body `{"question": "...", "source": "pdf" or "youtube" or "article"}`. Returns `answer` (Markdown), `sources` (each with a `location`) and `rejected` |
| `GET` | `/api/status?source=...` | Whether that source has something loaded, its title and its summary |
| `GET` | `/api/health` | Health check used by Render |

The local vector store lives in `chroma_db/` and is never committed. Delete that folder any time to start completely fresh.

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
- RAM is 512 MB, so PDF uploads are limited to 5 MB and articles are cut at about 16,000 words.
- Storage is ephemeral. A restart wipes every loaded document and summary, and the pages simply start empty.
- Scanned PDFs without a text layer are not supported.
- Video summaries use Gemini's video input, which has a daily limit on the free tier. When it is reached the UI says so.
- Some sites block automated readers or sit behind a paywall. The UI says the article could not be read.

Step-by-step instructions, including a manual Web Service setup, are in [DEPLOY.md](DEPLOY.md).
