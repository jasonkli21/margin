SHELL := /bin/bash
-include .env
export
export PATH := $(CURDIR)/.venv/bin:$(PATH)
export PYTHONPATH := $(CURDIR)/apps/api/src

COMPOSE ?= docker compose

.PHONY: bootstrap db migrate auth api web contracts check test e2e build smoke
bootstrap:
	@test -e .env || cp .env.example .env
	uv sync --locked
	pnpm install --frozen-lockfile
db:
	$(COMPOSE) up -d --wait
migrate:
	.venv/bin/alembic upgrade head
auth:
	env -u MIGRATION_URL -u MAINTENANCE_URL -u DATABASE_URL pnpm exec firebase emulators:start --project demo-margin --only auth
api:
	env -u MIGRATION_URL -u MAINTENANCE_URL .venv/bin/uvicorn margin.http.main:app --port 8000 --no-access-log
web:
	env -u MIGRATION_URL -u MAINTENANCE_URL -u DATABASE_URL pnpm --filter web dev
contracts:
	.venv/bin/python scripts/contracts.py
	pnpm exec openapi-typescript openapi.json -o apps/web/src/api/types.ts --default-non-nullable false
check:
	.venv/bin/ruff check apps/api scripts
	.venv/bin/ruff format --check apps/api scripts
	.venv/bin/mypy apps/api/src
	pnpm --filter web lint
	pnpm --filter web exec tsc --noEmit
	pnpm exec prettier --check apps/web/src --ignore-path .prettierignore
test:
	.venv/bin/pytest -q
	pnpm --filter web test
build:
	pnpm --filter web build
e2e:
	pnpm --filter web e2e
smoke:
	bash infra/smoke.sh

.PHONY: drill migration-check
drill:
	bash scripts/local-drill.sh

migration-check:
	.venv/bin/alembic current --check-heads
