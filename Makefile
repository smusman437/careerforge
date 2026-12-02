PYTHON ?= python3.11
VENV := .venv
PY := $(VENV)/bin/python
E2E_OPTS := --tracing retain-on-failure --screenshot only-on-failure --video retain-on-failure --output tests/e2e/artifacts

.PHONY: setup dev seed reset lint format typecheck test-unit e2e e2e-headed eval verify screenshots

setup:
	test -d $(VENV) || $(PYTHON) -m venv $(VENV)
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -r requirements-dev.txt
	$(PY) -m playwright install chromium
	test -f .env || cp .env.example .env

dev:
	$(PY) -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

seed:
	$(PY) -m app.kb.service --seed

reset:
	rm -rf data/runtime .tmp

lint:
	$(PY) -m ruff check . && $(PY) -m ruff format --check .

format:
	$(PY) -m ruff check --fix . && $(PY) -m ruff format .

typecheck:
	$(PY) -m mypy app

test-unit:
	$(PY) -m pytest tests/unit tests/api tests/graph -q --cov=app --cov-report=term-missing:skip-covered

e2e:
	$(PY) -m pytest tests/e2e -q -m "not screenshots" $(E2E_OPTS)

e2e-headed:
	$(PY) -m pytest tests/e2e -q -m "not screenshots" --headed --slowmo 250 $(E2E_OPTS)

screenshots:
	$(PY) -m pytest tests/e2e -q -m screenshots

eval:
	$(PY) -m evals.runner

verify:
	$(MAKE) lint && $(MAKE) typecheck && $(MAKE) test-unit && $(MAKE) e2e && $(MAKE) eval
