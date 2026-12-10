.PHONY: install lint test ingest seed serve eval up

install:
	uv sync

lint:
	uv run ruff check .

test:
	uv run pytest -q

ingest:
	uv run python -m ska.cli ingest

seed:
	uv run python -m ska.cli seed-keys

serve:
	uv run uvicorn ska.api.app:app --reload

eval:
	uv run python -m eval.run_eval

up:
	mkdir -p var
	docker compose up --build
