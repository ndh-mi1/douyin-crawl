FROM python:3.11-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive \
    ALLOW_REMOTE_HOSTS=1 \
    HOST=0.0.0.0 \
    PORT=10000 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    WHISPER_MODEL=tiny \
    WHISPER_COMPUTE_TYPE=int8 \
    WHISPER_BEAM_SIZE=1 \
    WHISPER_DEVICE=cpu \
    DOUYIN_CLOUD_LIGHT=1 \
    WEB_PIPELINE_ENABLED=0

# Install FFmpeg and system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsm6 \
    libxext6 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright Chromium (+ headless shell) and system deps.
# Verify a binary exists so a broken layer cannot ship and then fail at runtime
# with «Executable doesn't exist at /root/.cache/ms-playwright/...».
RUN python -m playwright install --with-deps chromium \
    && python -c "from pathlib import Path; root=Path('/ms-playwright'); hits=list(root.glob('chromium*/**/chrome*'))+list(root.glob('chromium_headless_shell*/**/chrome-headless-shell*')); assert any(p.is_file() for p in hits), f'Playwright Chromium missing under {root}: {[str(p) for p in root.rglob(\"*\") if p.is_file()][:20]}'" \
    && rm -rf /var/lib/apt/lists/*

# Copy application files
COPY . .

# Ensure standard working directories
RUN mkdir -p input output temp logs models

EXPOSE 10000

# Start Uvicorn pointing to webui:app
CMD ["sh", "-c", "uvicorn webui:app --host 0.0.0.0 --port ${PORT}"]

