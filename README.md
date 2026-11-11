# ChatRag

**Ask a PDF, a YouTube video or an article. Get a clear summary, then ask questions and see exactly where each answer came from.**

**Live demo: https://chatwithpdf-1-r55u.onrender.com/**

> The demo runs on a free server that goes to sleep after 15 minutes without visitors. The first visit can take about a minute to wake up. Nothing is kept between restarts, so every visit starts empty.

<!-- DEMO VIDEO HERE -->

![ChatRag home page](docs/screenshots/home.png)

## What it does

1. **Add a source.** Upload a PDF, or paste a YouTube link or an article link.
2. **Read the summary.** A short summary, key points, takeaways and an outline, each point showing where it comes from.
3. **Ask questions.** Answers appear word by word, with the page, timestamp or section underneath. If the answer is not in the source, ChatRag says so instead of guessing.

It works in English, Hindi and Hinglish (Hindi written in Roman letters), and on a phone.

## Key features

- **Chat with a PDF.** Upload a text PDF up to 5 MB and ask anything about it. A summary is optional and one button away.
- **YouTube summaries.** Paste a link to a public or unlisted video of up to 60 minutes. Gemini watches the video, so no transcript library is needed.
- **Article summaries.** Paste a link to a public article. ChatRag pulls out the clean text and its section structure.
- **Structured summaries.** Every summary has a TL;DR, an overview, 6 to 10 key points (a heading, the details and a chip showing the page, time or section), notable details, takeaways, an outline, and three suggested questions. It can be copied as clean Markdown.
- **Answers with citations.** Pills under each answer show `Page 4`, a clickable `12:30` that opens the video at that moment, or `Section 3`.
- **Honest refusals.** Questions the source cannot answer get a calm "not found" note, not an invented answer.
- **Streaming answers.** Text appears as it is written, with a Stop button to cut it short.
- **English, Hindi and Hinglish.** Choose Auto, English, हिंदी or Hinglish for answers and summaries. You can ask in one language about a source written in another.
- **Mobile friendly.** Designed and tested from 360 px wide: compact navigation, a chat box that stays at the bottom of the screen, large touch targets and tables that scroll inside their own box.
- **Privacy.** Document text is sent to Google Gemini and Cohere to be processed. Nothing is kept after the server restarts. Anonymous usage counts go to Umami: only event names, the source type and the language, never file names, links, questions or answers.

## Screenshots

| PDF chat | PDF summary |
| --- | --- |
| ![Chatting with a PDF](docs/screenshots/pdf-chat.png) | ![PDF summary overview](docs/screenshots/pdf-summary.png) |

| YouTube summary | Article summary |
| --- | --- |
| ![YouTube summary](docs/screenshots/youtube-summary.png) | ![Article summary](docs/screenshots/article-summary.png) |

![The same question answered in English and in Hindi, with the language picker](docs/screenshots/hindi-answer.png)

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

In plain words:

- **Reading.** Each source is cut into overlapping chunks of about 250 words (150 for video). Every chunk remembers where it came from: a page, a timestamp or a section.
- **Searching.** A question is turned into numbers and compared with the chunks. The 20 closest are re-scored by a second model, and the best 5 go to the answer step.
- **Answering.** Gemini answers from those 5 chunks only, writing Markdown (a direct answer, then bullets, bold labels or a table).
- **Checking.** Before and after the answer, guardrails block bad questions and answers that the source does not support.

## Tech stack

| Area | Technology |
| --- | --- |
| Backend | Python 3.11, FastAPI, Uvicorn |
| Frontend | Next.js 16 (static export), React 19, Tailwind CSS, Framer Motion, react-markdown with remark-gfm |
| AI | Google Gemini (video understanding, embeddings, summaries, answers, answer checking), Cohere `rerank-v3.5` |
| Reading sources | PyMuPDF (PDF), trafilatura (articles), httpx (downloading) |
| Vector store | ChromaDB, one collection per source |
| Observability | Langfuse tracing (optional), Umami analytics |
| Deployment | One Docker container on Render |

## Engineering highlights

- **Two-stage retrieval.** A fast vector search finds 20 candidates, then Cohere reranks them and keeps 5. A distance threshold (0.95, chosen from measured distances) rejects questions that nothing in the source is close to, before any answer is written.
- **Guardrails on both sides.** The input guardrail blocks very long questions, questions without words and prompt-injection attempts, with patterns in English, Hinglish and Hindi. The output guardrail drops citations that were never retrieved and asks a second Gemini call whether the answer is supported by the chunks. Unsupported answers are blocked; partial ones are allowed on purpose.
- **Groundedness check across languages.** The judge is told to compare meaning, not wording, so a Hindi or Hinglish answer is checked fairly against English source text.
- **One collection per source.** Loading a video never wipes your PDF. Each source has its own store, its own title and its own saved summary.
- **Streaming with a guardrail fallback.** Everything that can reject a question runs before the first word is sent. The answer check needs the whole answer, so it runs after the last word. If it passes, the server sends `done`; if not, it sends `replace` and the screen swaps the streamed text for a safe message. If the stream is cut by a network or proxy, the app falls back to a normal request by itself.
- **Citations kept out of the text.** The model ends its answer with a hidden `@@CITATIONS@@` line. The server strips it from the stream and checks every location against the retrieved chunks, so answers read cleanly and pills stay trustworthy.
- **Multilingual retrieval.** A document's language is detected once when it is loaded and stored. A question in a different language is rewritten into the document's language for searching and reranking, while the original question is what gets answered, in the language you chose.
- **Validated summaries.** Summaries come back as JSON against a schema, are validated, and are retried once if invalid. Locations that are not real (a timestamp past the end of the video, a page that does not exist) are dropped.
- **Safe article fetching.** Because the server downloads links that visitors paste, it only fetches public addresses, checks every redirect, and caps the page size at 3 MB.
- **Built for a 512 MB server.** Uploads are streamed to disk with a 5 MB limit, chunks are embedded in batches of 50, the article reader is loaded only when needed, and only one upload or summary runs per source at a time.
- **Langfuse tracing.** Each question is one trace with its retrieval, rerank, generation and guardrail steps. Every answer that reaches the judge gets a groundedness score, and the evaluation script adds a human grade. Tracing switches itself off when no keys are set.
- **Umami analytics.** Ten named events, such as `question_asked` and `summary_copied`. The allowed data for each event is typed, so a file name, link or question cannot be sent by mistake.
- **Evaluation setup.** A graded question set with categories, runs saved by label and compared side by side, a multilingual runner that works against a local or deployed URL, and offline tests for the stream splitter, citation parsing and language checks.
- **One origin, no CORS.** FastAPI serves both the API and the statically exported frontend. The frontend respects the reduced-motion setting and has a skip link, labelled controls and visible keyboard focus.

## Evaluation

`evaluate.py` runs the questions in `tests/questions.py` against the loaded PDF and asks you to grade each answer (`y`, `p` for partial, `n`). Results are saved by label so you can compare changes:

```bash
python evaluate.py baseline
python evaluate.py after-reranking
python compare_results.py baseline after-reranking
```

Saved runs in this repository (7 questions each: 4 synthesis, 1 contradiction, 2 out of scope, graded by hand):

| Run | Date | Score | Average time | Notes |
| --- | --- | --- | --- | --- |
| `baseline` (`results_baseline.json`) | 2026-10-05 | 1 / 7 | 0.1 s | 6 of the 7 questions crashed, so this shows a broken run, not answer quality |
| `langfuse-test` (`results_langfuse-test.json`) | 2026-10-10 | 7 / 7 | 2.1 s | Most recent saved run, from before the multi-source, streaming and language work |

Multilingual run (`python -m tests.run_multilingual`, 5 Hindi and 5 Hinglish questions about an English PDF, a video and an article, plus a Hindi and a Hinglish summary rewrite):

| Where | Date | Automated checks passed | Notes |
| --- | --- | --- | --- |
| Local | 2026-11-11 | 55 / 55 | All 10 questions and both summaries |
| Deployed on Render | 2026-11-11 | 45 / 45 | Video questions skipped to save Gemini's daily video allowance |

These checks confirm that each reply arrives as a stream, is in the right script (Devanagari for Hindi, Roman letters for Hinglish), has citations, and that out-of-scope questions are refused in Hindi or Hinglish. The expected answers are printed beside each reply for you to read.

### Automated evaluation (in progress)

`evaluate_auto.py` runs 30 questions through the real pipeline and scores every answer with a Gemini judge, with no hand grading. The questions are in `tests/eval_set.json`: 20 normal questions, 5 in Hindi or Hinglish, and 5 whose answer is not in the source (the system should refuse). They cover one PDF, one YouTube video and one Wikipedia article, kept in `tests/fixtures/`.

The evaluation can switch reranking and the guardrails on or off, without changing how the app runs:

- **`baseline`**: vector search only. The 5 closest chunks go straight to the model.
- **`full`**: reranking plus every guardrail. This is how the app really runs.
- **`with-rerank`**: reranking without guardrails. It is built, but not being run for now.

What is measured:

- **Correct, partly correct, wrong**: whether the answer matches a reference answer written from the source, judged on the questions the source can answer.
- **Faithful answers**: of the answers given, the share where every claim is backed by the chunks the model was shown.
- **Citation accuracy**: the share of answerable questions where at least one citation points to the right page, section or moment in the video.
- **Refusal accuracy**: the share of not-in-source questions that were correctly refused.
- **Average response time**: seconds per question for the pipeline, without the judge.

Status: **the runs are paused** because the free Gemini plan's daily embedding limit was used up. They resume when it resets. Results so far:

| Metric | `baseline`: 21 of 30 questions completed | `full` |
| --- | --- | --- |
| Correct answers | 20 of 21 | in progress |
| Partly correct | 0 of 21 | in progress |
| Wrong answers | 1 of 21 | in progress |
| Faithful answers | 20 of 20 answers given | in progress |
| Citation accuracy | 20 of 21 | in progress |
| Refusal accuracy | not run yet (0 of 5 questions) | in progress |
| Average response time | 5.3 s | in progress |

The 21 completed baseline questions are the 20 normal questions and 1 of the 5 Hindi or Hinglish questions. The 9 not run yet are 4 Hindi or Hinglish questions and the 5 not-in-source questions. The baseline run date is 2026-11-11, and nothing errored.

What this shows so far: on the questions that were run, the vector-search-only baseline answered 20 of 21 correctly, and the one miss was a refusal of a question the document does answer (the passing mark, 40%, on page 2). There are no `full` results yet and no refusal results for either run, so nothing can be said yet about what reranking or guardrails add.

Limits to keep in mind: the judge is a different Gemini model from the one that writes the answers, but not a bigger one (the larger ones allow only about 20 requests a day on the free plan), and an LLM judge can be wrong. With 30 questions, one question is worth about 3 percentage points.

```bash
python evaluate_auto.py --setup                     # once: load the three test sources into ./chroma_eval
python evaluate_auto.py --config baseline --resume  # continue from where it stopped
python evaluate_auto.py --config full --resume
python evaluate_auto.py --compare auto-baseline auto-full
```

Results are saved after every question in `results_auto-<config>.json`. The evaluation uses its own store (`chroma_eval/`, not committed), so it never touches the documents loaded in the app.

## Run locally

You need Python 3.11 or newer, Node.js 20 or newer, and the two API keys below.

### Environment variables

| Name | Required | Description |
| --- | --- | --- |
| `GEMINI_API_KEY` | yes | Google Gemini key, from [Google AI Studio](https://aistudio.google.com/apikey) |
| `COHERE_API_KEY` | yes | Cohere key, from the [Cohere dashboard](https://dashboard.cohere.com/api-keys) |
| `LANGFUSE_PUBLIC_KEY` | no | Langfuse public key (`pk-lf-...`). Tracing is off without it |
| `LANGFUSE_SECRET_KEY` | no | Langfuse secret key (`sk-lf-...`) |
| `LANGFUSE_HOST` | no | Langfuse region URL, for example `https://cloud.langfuse.com` |
| `PORT` | no | Port to listen on. Defaults to `8000`. Render sets it automatically |

The app refuses to start if either required key is missing. Copy `.env.example` to `.env` and fill it in. Never commit `.env`.

### Backend

```bash
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend

With the backend running on port 8000:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. In development, `next.config.js` forwards `/api/*` to `http://127.0.0.1:8000`.

To test the production setup, run `npm run build` in `frontend/`, then start the backend. It serves `frontend/out` at `/`. If that folder is missing, the backend logs a warning and serves the API only.

The local vector store is the `chroma_db/` folder and is never committed. Delete it any time to start completely fresh.

### Tests

```bash
python -m tests.test_language_streaming                    # offline, no API calls
python -m tests.run_multilingual --base http://localhost:8000 --setup
```

Point `--base` at your Render URL to test the deployed app. Add `--skip-video` to spare Gemini's daily video allowance and `--pause 7` to stay under the free plan's per-minute limit.

## API endpoints

All paths are under `/api`. `source` is `pdf`, `youtube` or `article`. `language` is `auto` (reply in the language of the question), `english`, `hindi` or `hinglish`.

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/upload` | Upload a PDF (max 5 MB). Replaces the earlier PDF |
| `POST` | `/ingest-url` | Body `{"url", "source": "youtube" or "article", "language"}`. Reads, summarizes and indexes it, and returns the summary |
| `POST` | `/summarize` | Body `{"source", "language"}`. Writes, or rewrites in another language, the summary of what is loaded. This is the PDF Summarize button |
| `POST` | `/ask` | Body `{"question", "source", "language"}`. Returns `answer` (Markdown), `sources` (each with a `location`) and `rejected` |
| `POST` | `/ask/stream` | Same body. Answers as Server-Sent Events: `token`, then `done` or `replace`, or `error`. A blocked question gets a plain JSON reply instead |
| `GET` | `/status?source=...` | Whether that source has something loaded, its title, language and summary |
| `GET` | `/health` | Health check used by Render |

## Deploy on Render

The whole app ships as one Docker container. FastAPI serves the API under `/api` and the statically exported frontend at `/`, so there is one origin and no CORS setup. The Dockerfile has two stages: Node builds the frontend, then Python runs everything.

1. Push the repository to GitHub.
2. On [render.com](https://render.com), choose **New + > Blueprint** and select the repo. Render reads `render.yaml`.
3. Enter `GEMINI_API_KEY` and `COHERE_API_KEY` (and optionally the Langfuse values) when asked.
4. Deploy. The first build takes several minutes because the frontend is built inside the container.

`autoDeploy` redeploys on every push to `main`. Step-by-step instructions, including a manual Web Service setup, are in [DEPLOY.md](DEPLOY.md).

Free plan limits, and how the app handles them:

- The service sleeps after 15 minutes idle and takes about a minute to wake. The UI shows a "Waking up the server" notice meanwhile.
- RAM is 512 MB, so PDF uploads are limited to 5 MB and articles are cut at about 16,000 words.
- Storage is temporary. A restart wipes every loaded document and summary, and the pages start empty.
- Scanned PDFs without a text layer are not supported.
- Video summaries use Gemini's video input, which has a daily limit on the free plan. When it is reached, the app says so.
- The free Gemini plan also has a per-minute limit. If it is hit, the app asks the user to wait a minute.
- Some sites block automated readers or sit behind a paywall. The app then says the article could not be read.
- Language detection for questions uses script and common words, so an unusual mix of Hindi and English may be guessed wrong. The language picker always overrides it.

## Project structure

```
app/                FastAPI app and the RAG pipeline
frontend/           Next.js app (app/ routes, components/, lib/)
tests/              Question sets, multilingual runner and offline tests
docs/screenshots/   Images used in this README
evaluate.py         Interactive evaluation run, saves results_<label>.json
compare_results.py  Compares two saved evaluation runs
run.py              Prints retrieval with and without reranking side by side
Dockerfile          Two-stage build: Node builds the frontend, Python runs everything
render.yaml         Render Blueprint
```
