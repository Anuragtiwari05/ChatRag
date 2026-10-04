# Deploying to Koyeb

The app ships as one Docker container: FastAPI serves the API under `/api` and the statically exported Next.js frontend at `/`.

1. **Push to GitHub.** Commit everything (never `.env`) and push to the `main` branch of your repository.
2. **Create the service.** In the Koyeb control panel, click **Create Web Service**.
3. **Choose GitHub** as the deployment method.
4. **Install the Koyeb GitHub app** when prompted and grant it access to this repository.
5. **Select the repository** and the **main** branch.
6. **Choose the Dockerfile builder**, not buildpack. Leave the Dockerfile path as `Dockerfile` at the repository root.
7. **Exposed port and route.** Set the exposed port to `8000` (the container reads `PORT` at runtime; Koyeb injects it) and the route to `/`.
8. **Environment variables.** Add these in the control panel (as secrets if offered). They are never stored in the repository:
   - `GEMINI_API_KEY`
   - `COHERE_API_KEY`
9. **Health check.** Set the HTTP health check path to `/api/health`.
10. **Deploy.** Click **Deploy** and wait for the build to finish. Open the public URL Koyeb gives you.

## Notes

- **Autodeploy:** Koyeb redeploys on every push to `main`. Changes limited to `README.md`, `DEPLOY.md` and `.env.example` are listed in `.koyebignore` so they do not trigger a rebuild.
- **Ephemeral storage:** the Chroma database lives on the instance's local disk and is lost on restart or redeploy. Users must upload their PDF again afterwards; the UI prompts for this.
- **Limits:** uploads are capped at 10 MB to fit the free instance's memory.