.PHONY: install dev dev-backend dev-frontend test lint adk-web docs-render docs-preview docker-up docker-down

install:
	cd backend && uv sync
	cd frontend && npm install

dev: install
	@echo "Backend: http://127.0.0.1:8000 · Frontend: http://localhost:5173 (Ctrl+C stops both)"
	@trap 'kill 0' INT TERM; \
	(cd backend && uv run uvicorn app.main:app --reload --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

dev-backend:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

test:
	cd backend && uv run pytest -v

lint:
	cd backend && uv run ruff check app tests adk_agents
	cd frontend && npm run build

adk-web:
	cd backend && uv run adk web adk_agents

docs-render:
	quarto render docs

docs-preview:
	quarto preview docs

docker-up:
	docker compose up --build

docker-down:
	docker compose down
