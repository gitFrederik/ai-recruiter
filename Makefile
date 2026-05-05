.PHONY: help install lint format test cov demo api migrate clean docker-up docker-down sample-resumes

PY ?= python3
VENV ?= .venv
PIP := $(VENV)/bin/pip
PYBIN := $(VENV)/bin/python
RECRUIT := $(VENV)/bin/recruit

help:
	@echo "Targets:"
	@echo "  install         - create venv and install package + dev deps"
	@echo "  lint            - ruff check + mypy"
	@echo "  format          - ruff format"
	@echo "  test            - pytest"
	@echo "  cov             - pytest with coverage"
	@echo "  sample-resumes  - regenerate sample PDF resumes"
	@echo "  demo            - run end-to-end demo (stub mode, no API key required)"
	@echo "  api             - run FastAPI dev server"
	@echo "  migrate         - run alembic migrations"
	@echo "  docker-up       - docker compose up"
	@echo "  docker-down     - docker compose down"
	@echo "  clean           - remove caches + build artifacts"

$(VENV)/bin/python:
	$(PY) -m venv $(VENV)
	$(PIP) install --upgrade pip

install: $(VENV)/bin/python
	$(PIP) install -e ".[dev]"

lint:
	$(VENV)/bin/ruff check src tests
	$(VENV)/bin/mypy src

format:
	$(VENV)/bin/ruff format src tests
	$(VENV)/bin/ruff check --fix src tests

test:
	$(VENV)/bin/pytest

cov:
	$(VENV)/bin/pytest --cov --cov-report=term-missing --cov-report=html

sample-resumes:
	$(PYBIN) -m ai_recruiter.cli.main generate-samples --out data/sample/resumes

demo:
	LLM_MODE=stub $(RECRUIT) evaluate \
		--role data/sample/roles/senior_backend.yaml \
		--applicants data/sample/resumes \
		--out out/

api:
	$(VENV)/bin/uvicorn ai_recruiter.api.app:app --reload --port 8000

migrate:
	$(VENV)/bin/alembic -c src/ai_recruiter/storage/alembic.ini upgrade head

docker-up:
	docker compose up --build

docker-down:
	docker compose down

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage build dist *.egg-info
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
