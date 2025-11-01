.DEFAULT_GOAL := help
.PHONY: help install dev up down logs migrate seed test test-int lint fmt type eval clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

install: ## Install runtime + dev dependencies into the active environment
	pip install -e ".[dev]"

up: ## Start the full stack (db, redis, api) with docker compose
	docker compose up --build

down: ## Stop the stack and remove volumes
	docker compose down -v

logs: ## Tail the api logs
	docker compose logs -f api

migrate: ## Run database migrations against DATABASE_URL
	alembic upgrade head

seed: ## Seed demo orders/accounts and ingest help docs
	python -m scripts.seed

test: ## Run unit tests (no external services needed)
	pytest -q

test-int: ## Run the full suite including integration tests (needs db + redis)
	RUN_INTEGRATION=1 pytest -q

lint: ## Lint with ruff
	ruff check app tests eval scripts

fmt: ## Auto-format / fix with ruff
	ruff check --fix app tests eval scripts
	ruff format app tests eval scripts

type: ## Type-check with mypy
	mypy app

eval: ## Run the accuracy evaluation over the question set
	python -m eval.run_eval

clean: ## Remove caches and build artefacts
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage coverage.xml
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
