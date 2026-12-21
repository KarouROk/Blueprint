# syntax=docker/dockerfile:1

# 1. Build the visual editor (a static Next.js export in /editor/out).
FROM node:22-alpine AS editor
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /editor
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 2. Install the Python package and serve the API with the built editor.
FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"
WORKDIR /app

# Dependencies first, so editing the source does not reinstall them.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev

COPY specs ./specs
COPY --from=editor /editor/out ./frontend/out

# Run as an unprivileged user that can only write to the specification and data folders.
RUN useradd --create-home --uid 10001 blueprint \
    && mkdir -p /app/.blueprint \
    && chown -R blueprint /app/specs /app/.blueprint
USER blueprint

EXPOSE 8000
CMD ["blueprint", "serve", "--host", "0.0.0.0", "--port", "8000"]
