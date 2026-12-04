# Stage 1: Build React + Vite + Tailwind frontend
FROM node:22-slim AS frontend-builder

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
ENV VITE_API_BASE_URL=/
RUN npm run build

# Stage 2: FastAPI + Hybrid RAG Runtime (with English & Tamil Tesseract OCR)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    MODEL_CACHE_DIR=/app/models_cache \
    HF_HOME=/app/models_cache

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    tesseract-ocr-tam \
    libgomp1 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY data/raw/ ./data/raw/
COPY data/processed/ ./data/processed/
COPY eval/ ./eval/
COPY README.md SPEC.md .env.example ./
COPY --from=frontend-builder /frontend/dist ./frontend/dist

RUN mkdir -p /app/indexes /app/models_cache

# Optional build-time index prebuild: docker build --build-arg PREBUILD_INDEX=1 .
ARG PREBUILD_INDEX=0
RUN if [ "$PREBUILD_INDEX" = "1" ]; then python -m app.ingest.build_index; fi

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8000\")}/health')"

CMD ["sh", "-c", "if [ ! -f indexes/bm25.pkl ]; then python -m app.ingest.build_index; fi && exec uvicorn app.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
