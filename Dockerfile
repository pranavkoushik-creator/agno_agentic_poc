FROM python:3.12-slim AS base
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/models FASTEMBED_CACHE_PATH=/models
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install -r requirements.txt
# bake embedding + BM25 models into the image so the container works offline
RUN python -c "from fastembed import TextEmbedding, SparseTextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5'); SparseTextEmbedding('Qdrant/bm25')"
COPY ayurvaidya ./ayurvaidya
COPY web ./web
COPY data/curated ./data/curated
# the pre-built index is mounted as a volume (see docker-compose.yml) — build it with `make ingest`
EXPOSE 7777
ENV AYURVAIDYA_HOST=0.0.0.0
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:7777/api/v1/meta')" || exit 1
CMD ["python", "-m", "ayurvaidya.app"]
