.PHONY: test lint api web demo-pages seed compose-up compose-down

test:
	uv run pytest
	cd apps/web && npm test

lint:
	uv run ruff check apps/api packages/rule_engine tests
	cd apps/web && npm run build

api:
	PYTHONPATH=apps/api:packages/rule_engine uv run uvicorn shield_api.main:app --host 127.0.0.1 --port 8080 --reload

web:
	cd apps/web && npm run dev

demo-pages:
	python3 -m http.server 4100 --bind 127.0.0.1 --directory demo/pages

seed:
	PYTHONPATH=apps/api:packages/rule_engine uv run python demo/scripts/seed_demo.py

compose-up:
	docker compose -f infra/docker-compose.yaml up --build

compose-down:
	docker compose -f infra/docker-compose.yaml down
