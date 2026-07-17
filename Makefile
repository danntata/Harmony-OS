PY := .venv/bin/python
PIP := .venv/bin/pip

.PHONY: venv test lint up down logs

venv:
	python3 -m venv .venv
	$(PIP) install -q -U pip
	$(PIP) install -q -e packages/harmony_core[dev] -e services/api[dev] -e services/orchestrator[dev]

test:
	$(PY) -m pytest packages/harmony_core/tests services/api/tests services/orchestrator/tests -q

lint:
	$(PY) -m ruff check packages services
	$(PY) -m mypy packages/harmony_core/harmony_core services/api/app services/orchestrator/orchestrator

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=100
