# Stage 1: Build React + Vite frontend
FROM node:20-slim AS frontend-builder

WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: FastAPI backend + BanglaBERT NLU + built SPA
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for Postgres/PostGIS and build tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --no-cache-dir --default-timeout=1000 --retries=10 -r requirements.txt

# Pre-cache BanglaBERT base model and tokenizer so container cold starts do not wait on HF Hub
ENV HF_HOME=/app/.cache/huggingface
RUN python -c "from transformers import AutoModel, AutoTokenizer; AutoTokenizer.from_pretrained('csebuetnlp/banglabert'); AutoModel.from_pretrained('csebuetnlp/banglabert')"

COPY backend/ ./backend/
COPY data/ ./data/
COPY scripts/ ./scripts/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

ENV PYTHONPATH=/app
ENV PORT=7860
ENV HOST=0.0.0.0

EXPOSE 7860

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
    CMD sh -c "curl -f http://localhost:${PORT:-7860}/health || exit 1"

CMD ["sh", "-c", "uvicorn backend.app.main:app --host ${HOST:-0.0.0.0} --port ${PORT:-7860}"]
