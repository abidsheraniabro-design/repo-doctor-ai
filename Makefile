.PHONY: install install-runtime test typecheck build dev-backend dev-frontend docker clean

install:
	cd backend && python3 -m pip install -r requirements-dev.txt
	cd frontend && pnpm install

install-runtime:
	cd backend && python3 -m pip install -r requirements.txt

test:
	cd backend && python3 -m pytest -q

typecheck:
	cd frontend && pnpm typecheck

build:
	cd frontend && pnpm build

dev-backend:
	cd backend && uvicorn repo_doctor.main:app --reload

dev-frontend:
	cd frontend && pnpm dev

docker:
	docker compose up --build

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -rf frontend/dist .pytest_cache
