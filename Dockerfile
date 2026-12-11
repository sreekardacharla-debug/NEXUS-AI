FROM python:3.12-slim

LABEL org.opencontainers.image.title="NEXUS AI" \
      org.opencontainers.image.version="6.2.0" \
      org.opencontainers.image.description="Single-instance, persistent-volume deployment"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NEXUS_ENV=production \
    NEXUS_DATA_DIR=/data \
    NEXUS_AUTH_DB=/data/nexus_auth.db \
    NEXUS_DB_PATH=/data/nexus.db \
    NEXUS_ALLOW_PAID_MODELS=false

WORKDIR /app
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system nexus \
    && useradd --system --gid nexus --home-dir /app nexus \
    && mkdir -p /data \
    && chown -R nexus:nexus /app /data

COPY --chown=nexus:nexus app ./app
COPY --chown=nexus:nexus scripts ./scripts
USER nexus
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
