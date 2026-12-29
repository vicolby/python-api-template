.PHONY: install run image migrate migration format lint typecheck test fuzz coverage mutate audit june-verify june check

PIP_AUDIT_VERSION := 2.10.1
FUZZ_MAX_EXAMPLES ?= 500

install:  ## Install the locked dependencies and the git hooks
	uv sync --locked
	uv run --locked pre-commit install

run:  ## Serve the app with reload
	uv run --locked uvicorn app.main:app --reload --no-access-log

image:  ## Build the container image
	docker build --tag {{ cookiecutter.project_slug }} .

migrate:  ## Apply every database migration
	uv run --locked alembic upgrade head

migration:  ## Write a migration from the model changes: make migration m="add notes"
	uv run --locked alembic revision --autogenerate -m "$(m)"

format:  ## Format and autofix
	uv run --locked ruff format .
	uv run --locked ruff check --fix .

lint:  ## ruff (lint and format) and wemake-python-styleguide
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked flake8 .

typecheck:  ## mypy, strict
	uv run --locked mypy .

test:  ## pytest, without the fuzz tests that make fuzz runs
	uv run --locked pytest -m "not fuzz"

fuzz:  ## Schemathesis: generate requests from the OpenAPI document, up to FUZZ_MAX_EXAMPLES for each operation
	FUZZ_MAX_EXAMPLES=$(FUZZ_MAX_EXAMPLES) uv run --locked pytest -m fuzz

coverage:  ## Optional branch coverage report
	uv run --locked pytest --cov=app --cov-branch --cov-report=term-missing

mutate:  ## Optional mutation testing of the pure functions in domain.py
	uv run --locked mutmut run
	uv run --locked mutmut results

audit:  ## Audit the locked dependencies, dev group included, for known vulnerabilities
	bash -o pipefail -c 'uv export --locked --no-emit-project --format requirements.txt | uvx pip-audit==$(PIP_AUDIT_VERSION) --strict --no-deps --disable-pip --requirement /dev/stdin'

june-verify:  ## Check the june rules against their examples
	june verify

june:  ## Judge this branch against the default branch with june
	june verify
	june

check: lint typecheck test fuzz june-verify  ## Local checks; audit and image run separately
