# Livre audio : image autonome (ffmpeg, Tesseract + français, OCRmyPDF, Piper, Gradio).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    AUDIOBOOK_DATA_DIR=/data \
    GRADIO_ANALYTICS_ENABLED=False \
    HF_HUB_DISABLE_TELEMETRY=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        tesseract-ocr \
        tesseract-ocr-fra \
        ocrmypdf \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --upgrade pip && pip install ".[tts,ui]"

VOLUME ["/data"]
EXPOSE 7860

# Voix française (~63 Mo) téléchargée une seule fois dans le volume /data.
CMD ["sh", "-c", "python -m audiobook download-voice fr_FR-siwis-medium || true; exec python -m audiobook ui --host 0.0.0.0 --port 7860 --no-browser"]
