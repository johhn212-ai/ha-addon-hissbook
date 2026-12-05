# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.12.19 AS uv

# The base image is pinned here instead of taken from a BUILD_FROM argument.
# The Supervisor only honours a build.yaml base image from its own registries;
# for anything else it silently substitutes its Alpine base, which has no
# apt-get. Pinning here keeps the local, CI and Home Assistant builds identical.
FROM python:3.12-slim-bookworm

COPY --from=uv /uv /bin/uv

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:${PATH}"

RUN apt-get update \
    && apt-get install --no-install-recommends -y fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY alembic.ini ./
COPY app ./app
# The catalogue lives beside the app so other apps can take it on its own.
COPY catalogue ./catalogue
RUN pybabel compile --directory app/locales

EXPOSE 8099

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8099/health', timeout=4).read()"]

# No --proxy-headers: the Supervisor forwards the browser address in
# X-Forwarded-For, and trusting it would replace the peer address the
# ingress access control list checks.
CMD ["uvicorn", "app.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8099", \
     "--workers", "1"]
