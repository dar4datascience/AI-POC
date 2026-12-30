.PHONY: install dev dev-backend dev-frontend test lint adk-web docker-up docker-down

install:
	cd backend && uv sync

dev: install
	$(MAKE) dev-backend

dev-backend:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

test:
	cd backend && uv run pytest

lint:
	cd backend && uv run ruff check app

adk-web:
	cd backend && uv run adk web adk_agents

docker-up:
	docker compose up --build

docker-down:
	docker compose down
