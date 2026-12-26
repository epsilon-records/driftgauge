FROM docker.io/library/python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"
COPY --from=ghcr.io/astral-sh/uv:0.13.16 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY alembic.ini ./
COPY migrations ./migrations
COPY driftgauge ./driftgauge
RUN useradd --system --uid 10001 --no-create-home driftgauge \
    && mkdir -p /run/driftgauge && chown driftgauge /run/driftgauge
USER driftgauge
EXPOSE 8000
CMD ["python", "-m", "driftgauge.bootstrap", "serve"]
