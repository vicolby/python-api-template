# python-api-template

Strict Python template for the AI era: a [cookiecutter](https://github.com/cookiecutter/cookiecutter) template for a FastAPI service, where linters, a type checker and layout rules catch what an AI agent (or a person) gets wrong, and each failure says how to fix it.

```sh
uvx cookiecutter gh:vicolby/python-api-template
```

You get this project (tested against a real generation in CI):

<!-- generated-tree:start -->
```text
my-service/
├── .flake8  # wemake-python-styleguide: every rule on
├── .github/
│   └── workflows/
│       └── ci.yml  # lint, typecheck, test; june on pull requests
├── .gitignore
├── .june/
│   └── rules/  # june structure, layering and cycle rules, with examples
├── .pre-commit-config.yaml  # ruff, wemake, mypy and june on commit
├── .python-version
├── Makefile  # make check: lint, typecheck, test, june verify
├── README.md
├── app/
│   ├── __init__.py
│   ├── core/  # shared code every module may use
│   │   ├── __init__.py
│   │   ├── config.py  # settings from the environment
│   │   ├── results.py  # turns a service Result into an HTTP answer
│   │   ├── routes.py  # health check
│   │   └── schemas.py  # base pydantic schema
│   ├── main.py  # create_app() and the ASGI app
│   ├── modules/  # one package per business module
│   │   ├── __init__.py
│   │   └── greetings/  # the example module
│   │       ├── __init__.py
│   │       ├── models.py
│   │       ├── routes.py  # HTTP: maps the Result to a response
│   │       ├── schemas.py  # pydantic API schemas
│   │       └── service.py  # business rules, returning Result
│   └── routes.py  # registers every router
├── pyproject.toml  # dependencies, ruff, mypy and pytest settings
├── tests/  # mirrors app/
│   ├── __init__.py
│   ├── conftest.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── test_config.py
│   │   └── test_routes.py
│   ├── modules/
│   │   ├── __init__.py
│   │   └── greetings/
│   │       ├── __init__.py
│   │       ├── test_routes.py
│   │       └── test_service.py
│   └── test_main.py
└── uv.lock  # locked dependencies
```
<!-- generated-tree:end -->

## What you get

- **FastAPI on Python 3.14**, managed with [uv](https://docs.astral.sh/uv/), with `uv.lock` included. Every tool below supports this version.
- **The module layout from [fastapi-best-practices#4](https://github.com/zhanymkanov/fastapi-best-practices/issues/4)**: `app/core/` for shared code, one package per business module in `app/modules/` (`routes.py`, `schemas.py`, `models.py`, `service.py` or `services.py`, ...), `app/routes.py` registering every router, and `tests/` mirroring `app/`.
- **[returns](https://github.com/dry-python/returns)** for failures as values: the stateless `greetings` module validates a name with `Result`, and its route maps success or failure to an HTTP response.
- **ruff** with `ALL` selected, Google-style docstrings and `ruff format`; rule exceptions are configured in the generated `pyproject.toml`.
- **mypy** in strict mode, plus extra error codes and the returns and pydantic plugins.
- **[wemake-python-styleguide](https://github.com/wemake-services/wemake-python-styleguide)** with every rule on and no ignores.
- **pytest** with strict markers; branch coverage is available through `make coverage`.
- **[june](https://github.com/vicolby/june)** rules that enforce the layout and the import layers. For now these cover structure and imports only, with no code-style rules.
- pre-commit hooks for lint, typecheck and june, plus a GitHub Actions workflow for these checks and tests.

## Run the checks

Follow the [generated README]({{cookiecutter.project_slug}}/README.md#start) for prerequisites, setup and check commands. It also documents the june rules.

## Variables

| Variable | Default |
| --- | --- |
| `project_name` | `My Service` |
| `project_slug` | from the name, such as `my-service` |
| `project_description` | `A FastAPI service.` |
| `author_name`, `author_email` | placeholders |

This repository's CI generates a Python 3.14 project, runs every check on it, and runs june over the whole generated tree. Generation regressions exercise metadata escaping and the generated application through its HTTP interface.
