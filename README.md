# ChatRag

Ask a PDF, a YouTube video or an article. ChatRag reads it, writes a structured summary, and answers your questions with the **page, timestamp or section** each answer came from. If the answer isn't in the source, it says so instead of guessing.

**Live demo: https://chatwithpdf-1-r55u.onrender.com/**

> The demo runs on Render's free plan. After 15 minutes without traffic it goes to sleep, so the first visit can take about a minute to wake up. Nothing is kept across restarts: every visit starts empty.

![ChatRag home page](docs/screenshots/home.png)

## What it does

- **Three sources, three pages.** PDF (`/pdf`), YouTube (`/youtube`) and Article (`/article`). Each has its own vector collection, so loading a video never wipes your PDF.
- **Structured summaries.** Videos and articles are summarized when you add them. A PDF is summarized when you press **Summarize** (chat works without it). Every summary has the same shape: TL;DR, overview, key points (a bold heading, the details, and a chip showing where it comes from), notable details, takeaways, an outline and suggested questions.
- **Answers you can check.** Answers are written in Markdown (a direct answer, then bullets, bold labels or a table to fit the question). Citation pills sit under each answer: `Page 4` for PDFs, a clickable `12:30` for videos, `Section 3` for articles.
- **Streaming.** Answers appear word by word with a blinking cursor, and a **Stop** button cuts them short. The guardrail runs on the finished answer: if it fails, the text is smoothly swapped for a calm "not found" note. If streaming is blocked by a network or proxy, the app falls back to a normal answer by itself.
- **English, हिंदी and Hinglish.** Pick Auto, English, हिंदी (Devanagari) or Hinglish (Hindi in Roman letters, like "Is video mein main point kya hai?"). Ask in any of them about a source in any language: the question is rewritten into the document's language for searching, and the answer comes back in yours. Changing the language of a summary rewrites it, and the choice is remembered for the session.
- **Guardrails.** Malicious or oversized questions are blocked before retrieval. Answers with fake citations, or that a judge finds ungrounded, are blocked after.
- **Mobile ready.** Tested from 360 px up. A compact segmented nav, a chat box that sticks to the bottom of the screen and respects the iPhone home bar, 16 px inputs, 44 px touch targets, and tables that scroll inside their own box.
- **Motion that means something.** One entrance moment on the home page, a staged loader while a summary is written, and a section by section reveal of the summary. All of it respects `prefers-reduced-motion`.

| PDF chat | PDF summary |
| --- | --- |
| ![Chatting with a PDF](docs/screenshots/pdf-chat.png) | ![PDF summary overview](docs/screenshots/pdf-summary.png) |

![The same question answered in English and in Hindi, with the language picker](docs/screenshots/hindi-answer.png)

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

question -> input guardrail -> rewrite into the document's language (only if it differs)
         -> vector search (top 20) -> rerank (Cohere, top 5) -> distance check
         -> answer (Gemini, streamed as Markdown) -> output guardrail on the finished text
         -> citation pills (or a safe replacement message)
```

### How the streaming guardrail works

Everything that can reject a question happens **before** a single word is streamed: the input guardrail, retrieval, reranking and the distance check. If any of them says no, the server answers with a plain JSON refusal and nothing is streamed.

Otherwise Gemini's words are passed to the browser as they are written (Server-Sent Events). The output guardrail (the citation check and the groundedness judge) needs the *whole* answer, so it runs right after the last word. If it passes, the server sends `done` with the final text and the citations. If it fails, the server sends `replace` with a safe message instead, and the screen swaps the streamed text for it. That means a reader can briefly see an answer that is then withdrawn. That is the price of showing words early, and the swap is kept calm so it does not look like an error.

The model ends its answer with a `@@CITATIONS@@ Page 4; Page 9` line. The server hides that line from the stream, and uses it to check every citation against the chunks that were really retrieved.

| Step | What it does | Code |
| --- | --- | --- |
| Read | PDF: text page by page with PyMuPDF. YouTube: Gemini watches the video from its link and writes a timestamped transcript. Article: trafilatura extracts the text, split into sections | `app/pdf_reader.py`, `app/youtube.py`, `app/article.py` |
| Chunk | 250-word chunks with 50 words of overlap (150 for video transcripts). Each chunk keeps a location label: `Page 4`, `12:30` or `Section 3` | `app/chunker.py`, `app/locations.py` |
| Summarize | One Gemini call returns the structured summary as JSON (validated, retried once if invalid). The TL;DR and key points are also stored as an extra chunk located `summary`, so broad questions like "what is this about?" get answered | `app/summarizer.py`, `app/pdf_summary.py` |
| Embed + store | `gemini-embedding-001` vectors saved in local Chroma collections | `app/embedder.py`, `app/store.py` |
| Retrieve + rerank | Pull 20 candidates by vector search, rerank with Cohere `rerank-v3.5`, keep 5 | `app/retriever.py`, `app/reranker.py` |
| Language | The document's language is detected once at ingest and stored. A question in another language is rewritten into it for searching; the original question is what gets answered, in the language you picked | `app/language.py`, `app/i18n.py` |
| Answer | Gemini answers from those chunks only, streamed. The citations come on a separate last line, so the text has no "(Page 4)" clutter | `app/answerer.py` |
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
| `POST` | `/api/summarize` | Body `{"source": "pdf" or "youtube" or "article", "language": "auto"}`. Writes, or rewrites in another language, the summary of what is loaded. This is the PDF Summarize button |
| `POST` | `/api/ingest-url` | Body `{"url": "...", "source": "youtube" or "article", "language": "auto"}`. Reads, summarizes and indexes it, returns the summary. Videos are capped at 60 minutes |
| `POST` | `/api/ask` | Body `{"question": "...", "source": "pdf" or "youtube" or "article", "language": "auto"}`. Returns `answer` (Markdown), `sources` (each with a `location`) and `rejected` |
| `POST` | `/api/ask/stream` | Same body. Answers as Server-Sent Events: `token` (a piece of text), then `done` (final answer and citations) or `replace` (safe message), or `error`. A blocked question gets a plain JSON reply instead. `/api/ask` stays as the fallback |
| `GET` | `/api/status?source=...` | Whether that source has something loaded, its title and its summary |
| `GET` | `/api/health` | Health check used by Render |

`language` is `auto` (reply in the language the question is written in; a summary in the source's own language), `english`, `hindi` or `hinglish`.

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

## Tests

```bash
python -m tests.test_language_streaming          # offline: stream splitter, citation parsing, language checks
python -m tests.run_multilingual --base http://localhost:8000 --setup
```

The first needs no network. The second runs 5 Hindi and 5 Hinglish questions (`tests/questions.py`) against a running server, **through the streaming endpoint**, and checks that the reply arrives as a stream, is written in the right script, has citations, and that an out-of-scope question is refused in Hindi or Hinglish. It then rewrites a summary in Hindi and one in Hinglish and checks the locations were left alone. Point `--base` at your Render URL to test the deployed app. Add `--skip-video` to spare Gemini's daily video allowance and `--pause 7` to stay under the free plan's per-minute limit.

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
