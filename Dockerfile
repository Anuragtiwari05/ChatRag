# Dockerfile
# Builds one image that contains the API and the finished frontend.
# Two stages, so Node is used only to build and is NOT in the final image.

# ---- Stage 1: build the static frontend with Node ----
FROM node:20-slim AS frontend
WORKDIR /frontend

# Copy the dependency files first. Docker caches this layer, so `npm ci`
# only re-runs when package.json or package-lock.json change.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

# Copy the rest of the frontend and build it. `output: 'export'` in
# next.config.js makes this write plain files into /frontend/out.
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: Python runtime, no Node ----
FROM python:3.11-slim
WORKDIR /code

# Do not write .pyc files, and print logs immediately (they show in Render's log view).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Same trick as above: install requirements before copying code, for caching.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Only the backend code and the built frontend go into the image.
# .env is never copied (see .dockerignore): keys come from Render's dashboard.
COPY app ./app
COPY --from=frontend /frontend/out ./frontend/out

# Render sets PORT at runtime; fall back to 8000 for a local `docker run`.
ENV PORT=8000
EXPOSE 8000

# `sh -c` lets the shell fill in ${PORT} when the container starts.
# --proxy-headers makes redirects (like /pdf -> /pdf/) keep https behind Render's proxy.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
