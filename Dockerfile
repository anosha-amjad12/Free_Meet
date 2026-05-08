# FreeMeet Transcriber - Cloud Deployment Dockerfile
# Deployable to: Railway, Render, Fly.io, DigitalOcean, RunPod, any Docker host
#
# Build:  docker build -t freemeet .
# Run:    docker run -p 8000:8000 freemeet
#
# Environment variables:
#   PORT          — port to listen on (default 8000)
#   WHISPER_MODEL — base, small, medium, large-v3 (default auto-detect)
#   CORS_ORIGINS  — comma-separated origin whitelist (default: * — NOT for prod)
#   HF_TOKEN      — optional, for pyannote models

FROM python:3.11-slim

WORKDIR /app

# Install ffmpeg (required for audio conversion) + build essentials
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy Python dependencies first (for better Docker layer caching)
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy backend source
COPY backend/ ./

# Pre-download the default Whisper model so first request is fast
# (Comment this out if you want smaller image / slower first request)
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('base', device='cpu', compute_type='int8')"

# Health check endpoint
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

EXPOSE 8000

# Run with proper shell-form to pick up $PORT from environment
CMD python server.py
