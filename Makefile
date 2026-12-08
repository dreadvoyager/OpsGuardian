SHELL := /bin/sh
VENV := .venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

.PHONY: help bootstrap lint test test-live migrate up down smoke demo-up demo-history demo-replay demo-replay-apply demo-healthy demo-fault integration e2e security benchmark evidence

help:
	@awk 'BEGIN {FS = ":.*## "}; /^[a-zA-Z_-]+:.*## / {printf "%-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

bootstrap: ## Create local virtual environment and install pinned development dependencies
	python3 -m venv $(VENV)
	$(PIP) install --upgrade pip==25.2
	$(PIP) install -e '.[dev]'

lint: ## Run static Python checks and byte-compile source
	$(VENV)/bin/ruff check .
	$(VENV)/bin/ruff format --check .
	$(PYTHON) -m compileall -q apps services

test: ## Run unit/contract tests with core coverage gate
	$(PYTHON) -m pytest --cov --cov-report=term-missing

test-live: ## Stream local verification results to the dashboard
	$(PYTHON) scripts/test-live.py

migrate: ## Apply database migrations to the configured database
	$(VENV)/bin/alembic upgrade head

up: ## Start the M1 local stack (healthy checkout only)
	docker compose up -d --build postgres redis api checkout prometheus

down: ## Stop services without deleting persistent data
	docker compose down

smoke: ## Check control-plane, checkout, and Prometheus endpoints
	./scripts/smoke.sh

demo-up: ## Start the local incident and manual recovery demo with synthetic data
	sh scripts/demo-up.sh

demo-history: ## Add six labeled examples to the closed sandbox incident queue
	sh scripts/demo-up.sh history

demo-replay: ## Preview a batch of missing investigation snapshots in the sandbox
	sh scripts/demo-up.sh replay

demo-replay-apply: ## Rebuild a batch of missing snapshots from committed detections
	sh scripts/demo-up.sh replay-apply

demo-healthy: ## Start healthy deterministic checkout fixture
	docker compose up -d --build checkout prometheus

demo-fault: ## Start explicitly labeled faulty fixture alongside healthy service
	docker compose --profile fault up -d --build checkout-fault prometheus

integration: ## Run the PostgreSQL integration suite with M2_TEST_DATABASE_URL
	$(PYTHON) -m pytest -m integration

e2e: ## Run the live dashboard browser test against a clean, seeded demo stack
	npm --prefix apps/web run test:e2e

security: ## Run baseline repository secret and unsafe-default checks
	./scripts/security-baseline.sh

benchmark: ## Measure authenticated local incident list and detail latency
	$(PYTHON) scripts/benchmark-reads.py

evidence: ## Print the evidence index; evidence generation occurs in verified commands
	@sed -n '1,240p' evidence/INDEX.md
