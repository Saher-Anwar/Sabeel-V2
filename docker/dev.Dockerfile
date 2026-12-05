# syntax=docker/dockerfile:1
# Local `api` and `worker` services (06 §4). Dependencies are baked in; the source is bind-mounted
# by docker-compose.yml so uvicorn --reload sees edits. Never deployed, never pushed (ADR-03).
FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.9.26 /uv /uvx /bin/

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /workspace

# Only the lock and project files, so this layer is cached until the dependencies change.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-install-project --no-default-groups --group runtime --group dev

# The host user's id (1000 on most machines) keeps files written to the bind mount owned by you.
ARG UID=1000
RUN useradd --create-home --uid "${UID}" sabeel && chown -R sabeel /opt/venv /workspace
USER sabeel

COPY --chown=sabeel . .
