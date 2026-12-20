FROM python:3.13-slim

# WeasyPrint needs Pango; fonts for PDFs.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fontconfig fonts-dejavu-core fonts-liberation tzdata \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_APP=wsgi.py \
    DATA_PATH=/data \
    HOME=/tmp \
    XDG_CACHE_HOME=/tmp/.cache

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY allergeneo ./allergeneo
# Tesseract.js files for reading ingredients from photos in the browser.
COPY scripts/fetch_ocr.py ./scripts/
RUN python scripts/fetch_ocr.py
COPY migrations ./migrations
COPY wsgi.py docker/entrypoint.sh ./
# Build the font cache now so the first PDF render doesn't have to.
RUN fc-cache -f
RUN chmod +x entrypoint.sh \
    && useradd --system --uid 1000 --home /app allergeneo \
    && mkdir -p /data && chown allergeneo /data

ARG VERSION=dev
ENV ALLERGENEO_VERSION=${VERSION}
LABEL org.opencontainers.image.source="https://github.com/mejakep/allergeneo" \
      org.opencontainers.image.description="Allergeneo allergen and ingredient manager" \
      org.opencontainers.image.version="${VERSION}"

USER allergeneo
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')" || exit 1
ENTRYPOINT ["./entrypoint.sh"]
