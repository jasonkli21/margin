FROM node:24-bookworm-slim AS web
WORKDIR /app
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/
RUN npm install -g pnpm@11.25.0 && pnpm --filter web install --frozen-lockfile
COPY apps/web/tsconfig.json apps/web/index.html apps/web/vite.config.ts apps/web/
COPY apps/web/public apps/web/public
COPY apps/web/src apps/web/src
RUN pnpm --filter web build

FROM python:3.13-slim-bookworm AS deps
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.13-slim-bookworm
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH PYTHONPATH=/app/apps/api/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=deps /app/.venv .venv
COPY --from=web /app/apps/web/dist apps/web/dist
COPY apps/api/src apps/api/src
COPY apps/api/migrations apps/api/migrations
COPY alembic.ini .
USER 10001:10001
EXPOSE 8080
CMD ["sh","-c","exec uvicorn margin.http.main:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
