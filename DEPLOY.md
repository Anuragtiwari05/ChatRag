# Deploying to Render

The app ships as one Docker container. FastAPI serves the API under `/api` and the statically exported Next.js frontend at `/`. The Dockerfile builds the frontend itself, so `frontend/out` is **not** committed to git.

## Before you start

You need:

- The code pushed to a GitHub repository, on the `main` branch.
- A free account on [render.com](https://render.com), connected to your GitHub account.
- A **Gemini API key** (required), from [Google AI Studio](https://aistudio.google.com/apikey).
- A **Cohere API key** (required), from the [Cohere dashboard](https://dashboard.cohere.com/api-keys).
- Optional: the three **Langfuse** values (public key, secret key, host) from your Langfuse project settings. Without them the app works, tracing is just turned off.

## Option A: Blueprint (recommended, uses `render.yaml`)

1. Log in to the Render dashboard.
2. Click **New +** in the top right, then **Blueprint**.
3. Under **Connect a repository**, pick your GitHub repo (`ChatwithPdf`). If it is not listed, click **Configure account** and give Render access to it.
4. Render reads `render.yaml` and shows one service called `pdf-chat` on the **Free** plan. Leave the branch as `main`.
5. Render now asks for the environment variables marked `sync: false`. Fill in:

   | Variable | Required | Value |
   | --- | --- | --- |
   | `GEMINI_API_KEY` | yes | your Gemini key |
   | `COHERE_API_KEY` | yes | your Cohere key |
   | `LANGFUSE_PUBLIC_KEY` | no | starts with `pk-lf-` |
   | `LANGFUSE_SECRET_KEY` | no | starts with `sk-lf-` |
   | `LANGFUSE_HOST` | no | for example `https://cloud.langfuse.com` |

   Leave the optional ones empty to run without tracing.
6. Click **Apply** (or **Deploy Blueprint**). Render builds the image and starts the service.
7. Wait for the first build. It takes several minutes because the frontend is built inside the container (the Node stage) before the Python image is assembled. Watch progress under the service's **Logs** tab.
8. When the status shows **Live**, open the `https://pdf-chat-xxxx.onrender.com` URL at the top of the service page.

## Option B: Manual Web Service (if you do not want a Blueprint)

1. Click **New +**, then **Web Service**, then pick your GitHub repo.
2. Set **Language** to `Docker`. Branch `main`. Leave **Dockerfile Path** as `./Dockerfile`.
3. Set **Instance Type** to `Free`.
4. Open **Advanced** and set **Health Check Path** to `/api/health`.
5. Under **Environment Variables**, add the variables from the table above.
6. Click **Create Web Service**.

## Check that it works

1. Open `https://<your-service>.onrender.com/api/health`. You should see `{"status":"ok"}`.
2. Open the main URL. The header should show **No document**.
3. Upload a text PDF of 5 MB or less, then ask a question. The answer should cite pages.
4. If you set the Langfuse variables, open your Langfuse project. A new trace called `answer-question` should appear within a minute.

## Changing settings later

- **Change a key:** service page, **Environment**, edit the value, **Save, rebuild and deploy** (or **Save and deploy**).
- **Redeploy:** `autoDeploy: true` is set, so every push to `main` redeploys automatically. You can also click **Manual Deploy** on the service page.

## Troubleshooting

| Symptom | Likely cause and fix |
| --- | --- |
| Deploy fails, logs say `Missing required environment variable(s): GEMINI_API_KEY` | A required key is empty or missing. Add it under **Environment** and redeploy. The message names exactly which variable is missing. |
| Logs say `Tracing is turned off` | Langfuse keys are not set. This is only a warning, the app works normally. |
| Health check keeps failing | Open the **Logs** tab. The most common cause is a missing required key, see the first row. |
| The page says the server is waking up | Normal on the free plan after 15 minutes idle. Wait up to a minute. |
| Chat says the document is no longer loaded | The free plan wiped the vector store, see the notes below. Upload the PDF again. |
| Build fails at `npm ci` | The `frontend/package-lock.json` file must be committed together with `package.json`. |

## Free plan notes

- **Temporary storage.** The free filesystem is wiped on every restart, deploy and wake from sleep. That deletes `chroma_db`, so the uploaded document is lost and you must upload the PDF again. The UI handles this: the header shows **No document** and the chat asks you to upload. A request to `/api/ask` with no document returns `409`, and the frontend turns that into an upload prompt.
- **Sleep.** The free instance spins down after 15 minutes without traffic. The next request takes about 50 seconds. On load the frontend calls `/api/health` with a long timeout and shows "Waking up the server" meanwhile.
- **Memory.** The free instance has 512 MB of RAM. That is why uploads are capped at 5 MB and chunks are embedded and stored in batches of 50. Keep both limits.
- **Persistent storage.** To keep documents across restarts you would need a paid plan with a disk, or an external vector database. See the README for ideas.
