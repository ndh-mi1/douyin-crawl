FROM python:3.11-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive \
    ALLOW_REMOTE_HOSTS=1 \
    HOST=0.0.0.0 \
    PORT=10000 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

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

# Install Playwright Chromium and required browser system dependencies
RUN python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

# Copy application files
COPY . .

# Ensure standard working directories
RUN mkdir -p input output temp logs models

EXPOSE 10000

# Start Uvicorn pointing to webui:app
CMD ["sh", "-c", "uvicorn webui:app --host 0.0.0.0 --port ${PORT}"]

