# Qarz X-Ray — container image (docs/SPEC.md NFR-06)
#   docker build -t qarz-xray .
#   docker run --rm -p 8000:8000 qarz-xray
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    QARZXRAY_HOME=/app

WORKDIR /app

# Install the package first so this layer is cached while data/web change.
COPY pyproject.toml README.md LICENSE ./
COPY qarzxray ./qarzxray
COPY api ./api
RUN pip install . && rm -rf build ./*.egg-info

# Runtime data and the web client (found through QARZXRAY_HOME).
COPY data ./data
COPY web ./web

RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000
# python:slim has no curl; the standard library is enough for a liveness probe.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
CMD ["qarzxray", "serve", "--host", "0.0.0.0", "--port", "8000"]
