.PHONY: up down migrate seed test lint typecheck eval e2e fe-build

up:            ## build and start all services
	docker compose up --build -d
down:
	docker compose down
migrate:
	docker compose exec backend alembic upgrade head
seed:
	docker compose exec backend python -m scripts.seed_database
test:
	docker compose exec backend pytest
eval:
	docker compose exec backend python -m evals.runner --base http://localhost:8000
lint:
	cd backend && ruff check app scripts tests ../evals
	cd frontend && npm run lint
typecheck:
	cd backend && mypy app
	cd frontend && npm run typecheck
fe-build:
	cd frontend && npm run build
e2e:
	cd frontend && npx playwright test
