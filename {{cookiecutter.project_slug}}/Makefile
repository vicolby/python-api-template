.PHONY: install run format lint typecheck test june-verify june check

install:  ## Install the locked dependencies and the git hooks
	uv sync --locked
	uv run --locked pre-commit install

run:  ## Serve the app with reload
	uv run --locked uvicorn app.main:app --reload

format:  ## Format and autofix
	uv run --locked ruff format .
	uv run --locked ruff check --fix .

lint:  ## ruff (lint and format) and wemake-python-styleguide
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked flake8 .

typecheck:  ## mypy, strict
	uv run --locked mypy .

test:  ## pytest, 100% branch coverage
	uv run --locked pytest

june-verify:  ## Check the june rules against their examples
	june verify

june:  ## Judge this branch against the default branch with june
	june verify
	june

check: lint typecheck test june-verify  ## Everything CI runs, except judging the change
