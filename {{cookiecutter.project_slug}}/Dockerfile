# syntax=docker/dockerfile:1
# The image of the service: `make image`, then `docker run --publish 8000:8000`.

ARG PYTHON_VERSION=3.14
ARG UV_VERSION=0.13.0

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

# The builder holds uv and the compilers' leftovers; only its virtualenv is
# copied into the image that runs.
FROM python:${PYTHON_VERSION}-slim-trixie AS builder
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_NO_DEV=1
WORKDIR /app
# Only the lock and the project file are needed: this layer is rebuilt when
# the dependencies change, not when the code does.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked

FROM python:${PYTHON_VERSION}-slim-trixie AS runtime
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    {{ cookiecutter.__env_prefix }}LOG_FORMAT=json
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home \
        --home-dir /nonexistent --shell /usr/sbin/nologin app
WORKDIR /app
# Owned by root and read-only to the service, which writes nothing here.
COPY --from=builder /app/.venv ./.venv
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
RUN python -m compileall -q app alembic
USER app
EXPOSE 8000
# Liveness only: a database outage must not make a platform restart a healthy
# process. The slim image has no curl, so Python asks.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=2)"]
# The exec form makes uvicorn the process that receives SIGTERM. It stops
# listening, waits up to the graceful timeout for requests in flight, then
# closes the database pool and the clients. Keep the timeout under the stop
# timeout of the platform (set `docker run --stop-timeout 10`) so that it
# is not killed first.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--no-access-log", "--timeout-graceful-shutdown", "8"]
