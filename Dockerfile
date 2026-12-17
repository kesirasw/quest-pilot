FROM python:3.12-slim-bookworm AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 QP_DATA_DIR=/var/lib/questpilot \
    HOME=/tmp/pilot PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip check && \
    useradd --user-group --uid 10001 --no-create-home --home-dir /tmp/pilot pilot && \
    install -d -m 0700 -o pilot -g pilot /var/lib/questpilot
COPY *.py *.html dashboard.css dashboard.js ./
COPY prompts/ ./prompts/
COPY fixtures/ ./fixtures/

FROM base AS api
ENV QP_EMBED_WORKER=0 QP_USERS_FILE=/run/secrets/identities
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --retries=6 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready',timeout=3)"
CMD ["python","-m","uvicorn","app:app","--host","0.0.0.0","--port","8000","--no-proxy-headers","--no-access-log"]

FROM base AS browser
# The Playwright installer itself starts Node, which needs libatomic on slim images.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && \
    python -m playwright install --with-deps chromium && \
    chmod -R a+rX /opt/browsers && rm -rf /var/lib/apt/lists/*
USER 10001:10001
CMD ["python","-m","worker"]

FROM browser AS copilot
USER root
COPY requirements-copilot.txt .
ENV XDG_CACHE_HOME=/opt/qp-cache
RUN pip install --no-cache-dir -r requirements-copilot.txt && pip check && \
    python -m copilot download-runtime --in-process && \
    chown -R pilot:pilot /opt/qp-cache
USER 10001:10001

FROM browser AS offline
