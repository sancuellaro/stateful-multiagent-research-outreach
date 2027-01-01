.PHONY: up down logs migrate revision seed test lint typecheck eval eval-live e2e smoke backup restore

BACKEND_DIR := backend
WEB_DIR := web
COMPOSE := docker compose
COMPOSE_TEST := $(COMPOSE) run --rm -T test

up:
	@test -f .env || (echo "Run ./scripts/setup.sh first" && exit 1)
	$(COMPOSE) up -d --build
	@echo ""
	@echo "Web UI:  http://localhost:3000"
	@echo "API docs: http://localhost:8000/docs"

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

migrate:
	@test -f .env || (echo "Run ./scripts/setup.sh first" && exit 1)
	$(COMPOSE) run --rm migrate

revision:
	@echo "TODO: alembic revision --autogenerate via compose migrate image"

seed:
	@test -f .env || (echo "Run ./scripts/setup.sh first" && exit 1)
	cd $(BACKEND_DIR) && uv run python scripts/seed_admin.py

seed-demo: seed
	cd $(BACKEND_DIR) && uv run python scripts/seed_demo.py

test:
	@test -f .env || (echo "Run ./scripts/setup.sh first" && exit 1)
	$(COMPOSE_TEST) uv run pytest -q
	@if [ -d "$(WEB_DIR)/node_modules" ]; then cd $(WEB_DIR) && npm run test --if-present; fi

lint:
	@test -f .env || (echo "Run ./scripts/setup.sh first" && exit 1)
	$(COMPOSE_TEST) uv run ruff check src tests
	$(COMPOSE_TEST) uv run ruff format --check src tests
	@if [ -d "$(WEB_DIR)/node_modules" ]; then cd $(WEB_DIR) && npm run lint; fi

typecheck:
	@test -f .env || (echo "Run ./scripts/setup.sh first" && exit 1)
	$(COMPOSE_TEST) uv run mypy
	@if [ -d "$(WEB_DIR)/node_modules" ]; then cd $(WEB_DIR) && npm run typecheck; fi

eval:
	$(COMPOSE_TEST) uv run pytest -q -m eval

eval-live:
	@test -f .env || (echo "Run ./scripts/setup.sh first" && exit 1)
	$(COMPOSE) run --rm -T -e EVAL_LIVE=1 api python -m multiagent_os.evals.retrieval

smoke:
	@test -f .env || (echo "Run ./scripts/setup.sh first" && exit 1)
	$(MAKE) seed
	cd $(BACKEND_DIR) && uv run python scripts/smoke_demo.py

e2e: smoke

backup:
	@echo "TODO: pg_dump backup for self-hosted Postgres"

restore:
	@echo "TODO: restore from pg_dump"