# Build context: the backend repository root (see compose.yaml).
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --python /usr/local/bin/python

COPY alembic.ini ./
COPY alembic ./alembic
COPY coode_portal ./coode_portal
COPY coode_protection ./coode_protection
COPY demo_stores/demo.py demo_stores/stores.json ./demo_stores/

ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn coode_portal.asgi:app --host 0.0.0.0 --port 8766 --no-access-log"]
