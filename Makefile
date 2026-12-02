.PHONY: setup dev dev-backend dev-frontend test test-frontend check evals evals-ai

VENV = .venv
PY = $(VENV)/bin/python

check:
	@sh scripts/check_env.sh

setup: check
	python3 -m venv $(VENV)
	$(PY) -m pip install -q -r backend/requirements.txt
	cd frontend && npm install --no-audit --no-fund
	@test -f .env || cp .env.example .env
	@echo "Setup done. Run: make dev"

dev-backend:
	cd backend && ../$(PY) -m uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

dev:
	@echo "Backend: http://localhost:8000   Frontend: http://localhost:3000"
	@(cd backend && ../$(PY) -m uvicorn app.main:app --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

test:
	cd backend && ../$(PY) -m pytest -q
	cd frontend && npm test

test-frontend:
	cd frontend && npm test

# Measures the rules on the labelled set (free, no key) and saves the report the Evals page shows.
evals:
	cd backend && ../$(PY) -m app.evals --write

# Also measures the AI judge with two models, cheapest first. Needs your key and costs a little money.
evals-ai:
	cd backend && ../$(PY) -m app.evals --ai --models claude-haiku-5-5,claude-sonnet-5-5 --write
