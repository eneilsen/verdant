# Multi-stage build: compile the frontend, then run it all from one small
# Python image. Build context is the repo root (both backend/ and frontend/
# need to be visible), e.g.:
#   docker build -t verdant .
# or, more conveniently, `docker compose up --build`.

# ---- frontend build -------------------------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- backend + built frontend ---------------------------------------------
# Needs >=3.13 (pyrainbird constraint) -- see backend/requirements.txt.
FROM python:3.13-slim AS backend
WORKDIR /app

# System deps for the `ip`/`ifconfig`-based LAN discovery (app/rainbird/
# discovery.py) -- iproute2 provides `ip` on Debian-based images.
RUN apt-get update \
    && apt-get install -y --no-install-recommends iproute2 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY --from=frontend /frontend/dist ./static

# Persisted outside the image; see docker-compose.yml.
RUN mkdir -p /app/data
ENV DATABASE_URL=sqlite:////app/data/verdant.db

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
