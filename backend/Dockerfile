# Forma API. One process only (the embedding model and the housekeeping loops live in it).
FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

# libpq: psycopg (agent checkpoints); ffmpeg + a font: the shorts studio.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libpq5 ffmpeg fonts-dejavu-core curl \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 10001 forma

WORKDIR /app
COPY requirements.txt .
# torch first, from the CPU index only: the default Linux wheel pulls gigabytes of CUDA libraries.
RUN pip install "$(grep '^torch==' requirements.txt)" --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r requirements.txt

COPY . .
RUN chmod +x docker-entrypoint.sh \
 && mkdir -p /data /home/forma/.cache && chown -R forma /data /home/forma /app

USER forma
ENV YOGA_ENV=prod \
    YOGA_DATA_DIR=/data/data \
    YOGA_STORAGE_DIR=/data/storage \
    YOGA_PRIVATE_STORAGE_DIR=/data/private \
    HF_HOME=/home/forma/.cache/huggingface
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/api/v1/health || exit 1
ENTRYPOINT ["./docker-entrypoint.sh"]
