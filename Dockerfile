# syntax=docker/dockerfile:1.7
# Quantara: single image, single process (ADR-001, ADR-029). Unverified locally (Docker not
# installed on the development machine); CI builds it on every push. Runs on Railway or Compose:
# listens on $PORT when the host sets it (Railway does), otherwise 8000.

# ── 1. Frontend build ────────────────────────────────────────────────
FROM node:22.14-bookworm-slim AS web
WORKDIR /src/frontend
# pnpm pinned to the version that wrote pnpm-lock.yaml (npm, not corepack: no signature-key drift).
RUN npm install -g pnpm@10.34.9
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm exec vite build

# ── 2. Python dependencies ───────────────────────────────────────────
FROM python:3.12-slim-bookworm AS deps
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock backend/README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/src ./src
RUN uv sync --frozen --no-dev

# ── 3. Runtime ───────────────────────────────────────────────────────
FROM python:3.12-slim-bookworm AS runtime
RUN groupadd --system quantara && useradd --system --gid quantara --home /app quantara
WORKDIR /app/backend
COPY --from=deps /app/backend /app/backend
COPY backend/alembic.ini ./alembic.ini
COPY backend/migrations ./migrations
# Runtime reads: policies, rules and the S&P 500 reference list (paths resolved from src/), and the
# stored experiment results shown in the Intelligence Lab.
COPY backend/knowledge ./knowledge
COPY artifacts/experiments /app/artifacts/experiments
COPY --from=web /src/frontend/dist /app/frontend/dist
ENV PATH="/app/backend/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    QUANTARA_ENV=production \
    QUANTARA_ROLE=all
USER quantara
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:${PORT:-8000}/readyz', timeout=4).status == 200 else 1)"
# Migrations run before the server; a second replica would fail startup by design (ADR-029).
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn quantara.asgi:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
