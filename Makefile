.DEFAULT_GOAL := help
.PHONY: help install dev-api dev-web openapi types check check-backend check-frontend eval up up-prod down

help:           ## list targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/\t/'

install:        ## install backend (editable, with dev tools) and frontend dependencies
	cd backend && pip install -e ".[dev]"
	cd frontend && npm ci

dev-api:        ## API on :8000 with auto-reload (needs backend/.env, or LLM_PROVIDER=fake)
	cd backend && uvicorn study_buddy.api.app:create_app --factory --reload --port 8000

dev-web:        ## Next.js on :3000 talking to the API on :8000
	cd frontend && npm run dev

openapi:        ## regenerate the API contract and the frontend's TypeScript types from it
	cd backend && python scripts/export_openapi.py
	cd frontend && npm run gen:api

check-backend:  ## lint, types, tests, contract drift
	cd backend && ruff check . && ruff format --check . && mypy && pytest --cov && python scripts/export_openapi.py --check

check-frontend: ## lint, types, tests, production build
	cd frontend && npm run lint && npm run typecheck && npm test && npm run build

check: check-backend check-frontend

eval:           ## offline RAG/pipeline quality gates (no API key)
	cd backend && study-buddy-eval --provider fake --judge

up:             ## full stack in Docker -> http://localhost:3000
	docker compose up --build

up-prod:        ## production-like stack (Postgres, Redis, auth, metrics)
	docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build

down:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml down
