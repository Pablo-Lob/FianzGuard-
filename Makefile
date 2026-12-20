# En Windows sin make: ./make.ps1 <objetivo> (mismos objetivos).
# PYTHON se puede sobrescribir: make test PYTHON=backend/.venv/bin/python
PYTHON ?= python

.PHONY: install lint test build seed dev e2e up down

install:
	cd backend && $(PYTHON) -m pip install -e ".[dev]"
	cd frontend && npm ci
	cd e2e && npm ci && npx playwright install chromium

lint:
	cd backend && $(PYTHON) -m ruff check . && $(PYTHON) -m ruff format --check .
	cd frontend && npm run typecheck
	cd e2e && npm run typecheck

test:
	cd backend && $(PYTHON) -m pytest -q
	cd frontend && npm run test

build:
	cd frontend && npm run build && npm run build:demo

seed:
	cd backend && $(PYTHON) -m app.seed

# API en 8000 y front en 5173; Ctrl+C detiene los dos.
dev:
	trap 'kill 0' INT TERM EXIT; \
	(cd backend && $(PYTHON) -m uvicorn app.main:app --reload --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

e2e:
	cd e2e && npm test

up:
	docker compose up -d --build --wait

down:
	docker compose down
