.PHONY: install playground run test lint clean

install:
	uv sync

playground:
	uv run adk web app --host 127.0.0.1 --port 18081 --reload_agents

run:
	uv run fastapi dev app/fast_api_app.py --port 8000

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run ruff format . --check

clean:
	rm -rf .venv __pycache__ .adk .pytest_cache .ruff_cache
