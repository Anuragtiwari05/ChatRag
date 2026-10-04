# PDF Chat

Upload a PDF, ask questions, get answers with page citations. The pipeline is: read PDF, chunk, embed (Gemini), store (Chroma), retrieve, rerank (Cohere), answer (Gemini).

## Environment variables

| Name | Required | Description |
| --- | --- | --- |
| `GEMINI_API_KEY` | yes | Google Gemini key, used for embeddings and answers |
| `COHERE_API_KEY` | yes | Cohere key, used for reranking |
| `PORT` | no | Port the server listens on. Defaults to `8000`. Render sets this at runtime |

For local development copy `.env.example` to `.env` and fill in the two keys.

## Run the backend locally

```bash
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

The API is at `http://localhost:8000/api` (`/api/health`, `/api/status`, `/api/upload`, `/api/ask`). If `frontend/out` does not exist the backend logs a warning and serves the API only.

## Run the frontend locally

With the backend running on port 8000:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. In development, `next.config.js` proxies `/api/*` to `http://127.0.0.1:8000`, so the code can use relative paths just as in production.

To test the production setup locally, run `npm run build` in `frontend/` and start the backend; it serves `frontend/out` at `/`.

## Architecture

The Next.js frontend is statically exported (`output: 'export'`) to `frontend/out`. FastAPI serves those files at `/` and the JSON API under `/api`, so the whole app runs from one container on one origin, with no CORS setup. A multi-stage Dockerfile builds the frontend with Node, then copies only the static output into a slim Python image.

Storage is ephemeral. Chroma writes to the instance's local disk, and each upload replaces the previous document. On Render's free instance a restart or wake from sleep wipes it, so uploads do not survive; the UI asks the user to upload again when that happens.

## Deploy on Render

1. Push the repository to GitHub.
2. On [render.com](https://render.com), create a new **Web Service** and connect the repository. Render detects `render.yaml` automatically.
3. Select the **free** plan.
4. Under **Environment**, add `GEMINI_API_KEY` and `COHERE_API_KEY`.
5. Deploy. The first build takes several minutes because the frontend is built inside the container.

Notes for the free plan:
- `autoDeploy` redeploys on every push to `main`.
- The service sleeps after 15 minutes of inactivity and takes about a minute to wake. The UI shows a "Waking up the server" notice meanwhile.
- RAM is 512 MB, so uploads are limited to 5 MB.

Full instructions are in [DEPLOY.md](DEPLOY.md).