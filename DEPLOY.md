# Deploying to Render

The app ships as one Docker container: FastAPI serves the API under `/api` and the statically exported Next.js frontend at `/`.

1. **Push to GitHub.** Commit everything (never `.env`) and push to the `main` branch.
2. **Create the service.** Go to [render.com](https://render.com) and create a new **Web Service**.
3. **Connect the GitHub repository.** Render detects `render.yaml` automatically and reads the service settings from it (Docker, `./Dockerfile`, health check `/api/health`, autoDeploy).
4. **Select the free plan.**
5. **Add environment variables.** Under **Environment** in the dashboard, set `GEMINI_API_KEY` and `COHERE_API_KEY`. They are marked `sync: false` in `render.yaml`, so their values live only in the dashboard and are never committed.
6. **Deploy.** Render builds the image and starts the service. Open the `onrender.com` URL when it is live.

## Notes

- **First build is slow.** It takes several minutes because the frontend is built inside the container (Node stage) before the Python image is assembled.
- **Autodeploy.** `autoDeploy: true` redeploys on every push to `main`.
- **Sleep.** The free instance spins down after 15 minutes of inactivity. The next request takes roughly 50 seconds to wake it. The frontend pings `/api/health` on load with a 90 second timeout and shows "Waking up the server" while it waits.
- **Ephemeral storage.** Chroma data and any uploaded document are lost whenever the service restarts or wakes from sleep. The frontend handles this by catching the 409 response from `/api/ask` and prompting the user to upload the PDF again.
- **Memory.** The free instance has 512 MB of RAM, so uploads are capped at 5 MB and are embedded and stored in batches.
