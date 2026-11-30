.PHONY: install lint typecheck test eval eval-live api ui up check

install:
	pip install -e ".[dev]"

lint:
	ruff check . && ruff format --check .

typecheck:
	mypy

test:
	pytest --cov

eval:            ## offline pipeline + retrieval gates (no API key)
	study-buddy-eval --provider fake --judge

eval-live:       ## real model + LLM-as-judge (needs GROQ_API_KEY)
	study-buddy-eval --provider groq --judge

api:
	study-buddy-api

ui:
	study-buddy-ui

up:
	docker compose up --build

check: lint typecheck test eval
