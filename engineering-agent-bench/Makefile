.PHONY: install test lint smoke
install:
	uv sync --extra dev
test:
	uv run pytest -q
lint:
	uv run ruff check src tests
	uv run ruff format --check src tests
	uv run mypy src
smoke:
	uv run bench run --model fake --task smoke
