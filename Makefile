.PHONY: help install eval test up down demo demo-data produce ingest api console clean

PY ?= python
COMPOSE ?= docker compose

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

install: ## Install the Python package with dev extras
	$(PY) -m pip install -e ".[dev]"

eval: ## Run anomaly detection and write artifacts/metrics.json + EVAL.md (no infra)
	$(PY) -m constellation.eval artifacts

test: ## Run tests + quality gate (detection floors + coverage floor)
	$(PY) -m pytest --cov=constellation --cov-report=term-missing --cov-fail-under=65

up: ## Start data-plane infra (TimescaleDB + Redpanda)
	$(COMPOSE) up -d --wait timescaledb redpanda

down: ## Stop the stack and remove volumes
	$(COMPOSE) down -v

demo: ## One command: build, start the full stack, load real data, serve console
	$(COMPOSE) up -d --build --wait timescaledb redpanda
	$(COMPOSE) run --rm api python -m constellation.produce
	$(COMPOSE) run --rm api python -m constellation.ingest
	$(COMPOSE) up -d --build api console
	@echo ""
	@echo "  Ops console : http://localhost:5173"
	@echo "  API docs    : http://localhost:8000/docs"
	@echo ""

demo-data: ## Produce + ingest a telemetry batch (infra must be up)
	$(PY) -m constellation.produce
	$(PY) -m constellation.ingest

produce: ## Stream generated telemetry into Redpanda (host)
	$(PY) -m constellation.produce

ingest: ## Consume telemetry into TimescaleDB (host)
	$(PY) -m constellation.ingest

api: ## Run the FastAPI query/metering API (host)
	uvicorn constellation.api:app --reload --port 8000

console: ## Run the React/TypeScript ops console (host, dev server)
	cd console && npm install && npm run dev

clean: ## Remove build/test artifacts
	rm -rf artifacts .pytest_cache .coverage htmlcov src/*.egg-info
