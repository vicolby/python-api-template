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
├── alembic/  # database migrations
│   ├── env.py  # runs migrations against the service database
│   ├── script.py.mako  # template of each new migration
│   └── versions/
│       └── .gitkeep
├── alembic.ini
├── app/
│   ├── __init__.py
│   ├── core/  # shared code every module may use
│   │   ├── __init__.py
│   │   ├── config.py  # settings from the environment
│   │   ├── events.py  # the base of every event, and how to publish one
│   │   ├── logs.py  # loguru setup, with the standard library routed in
│   │   ├── routes.py  # health check
│   │   ├── schemas.py  # base pydantic schema
│   │   └── telemetry.py  # OpenTelemetry tracing, exported over OTLP
│   ├── db/  # SQLAlchemy setup
│   │   ├── __init__.py
│   │   ├── base.py  # declarative base
│   │   ├── engine.py  # engine and the per-request session
│   │   └── mixin.py  # shared columns, such as timestamps
│   ├── hub.py  # message hub: passes each event to its handlers
│   ├── main.py  # create_app() and the ASGI app
│   ├── modules/  # one package per business module
│   │   ├── __init__.py
│   │   └── greetings/  # the example module
│   │       ├── __init__.py
│   │       ├── dependencies.py  # FastAPI Depends: builds the service
│   │       ├── domain.py  # pure rules, returning Result: no IO
│   │       ├── handlers.py  # reactions to events from the hub
│   │       ├── models.py  # the greeting and its event
│   │       ├── routes.py  # HTTP: maps the Result to a response
│   │       ├── schemas.py  # pydantic API schemas
│   │       └── service.py  # thin shell: fetch, call the domain, act
│   └── routes.py  # registers every router
├── docker-compose.yml  # PostgreSQL for local development
├── pyproject.toml  # dependencies, ruff, mypy and pytest settings
├── tests/  # mirrors app/
│   ├── __init__.py
│   ├── conftest.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── test_config.py
│   │   ├── test_events.py
│   │   ├── test_logs.py
│   │   ├── test_routes.py
│   │   └── test_telemetry.py
│   ├── db/
│   │   ├── __init__.py
│   │   ├── conftest.py
│   │   ├── test_engine.py
│   │   ├── test_migrations.py
│   │   └── test_mixin.py
│   ├── modules/
│   │   ├── __init__.py
│   │   └── greetings/
│   │       ├── __init__.py
│   │       ├── test_dependencies.py
│   │       ├── test_domain.py
│   │       ├── test_domain_properties.py
│   │       ├── test_handlers.py
│   │       ├── test_routes.py
│   │       └── test_service.py
│   ├── test_hub.py
│   └── test_main.py
└── uv.lock  # locked dependencies
```
<!-- generated-tree:end -->

## What you get

- **FastAPI on Python 3.14**, managed with [uv](https://docs.astral.sh/uv/), with `uv.lock` included. Every tool below supports this version.
- **The module layout from [fastapi-best-practices#4](https://github.com/zhanymkanov/fastapi-best-practices/issues/4)**: `app/core/` for shared code, `app/db/` for the database, one package per business module in `app/modules/` (`routes.py`, `dependencies.py`, `schemas.py`, `handlers.py`, `models.py`, `domain.py`, `repository.py`, `service.py` or `services.py`, ...), `app/routes.py` registering every router, `app/hub.py` as the event hub, and `tests/` mirroring `app/`.
- **[returns](https://github.com/dry-python/returns)** for failures as values: the stateless `greetings` module validates a name with `Result`, and its route maps success or failure to an HTTP response.
- **Pure logic apart from IO**: each module's `domain.py` holds pure functions and values, `repository.py` holds its database IO, and `service.py` is a thin dataclass shell that fetches through IO, calls the domain and acts on the answer. Clients of external services live in the root `app/services/`, not in modules. june rules reject IO imports and clock, random and environment reads in `domain.py`, and each module's `dependencies.py` holds its FastAPI `Depends` objects instead of `routes.py`.
- **A message hub** (`app/hub.py`) that passes the events services publish to the handlers in each module's `handlers.py`, so modules never call each other. Services are frozen, slotted dataclasses.
- **[loguru](https://github.com/Delgan/loguru) and OpenTelemetry** set up in `app/core/`: every log record, including uvicorn's, goes through loguru, and requests are traced and exported over OTLP when enabled.
- **PostgreSQL with SQLAlchemy and [Alembic](https://alembic.sqlalchemy.org/)** set up in `app/db/` and `alembic/`: declarative base, timestamp mixin, engine, per-request session and migrations with `make migrate`, plus a `docker-compose.yml` for local development. The database tests start a real PostgreSQL with [testcontainers](https://testcontainers-python.readthedocs.io/), so Docker must be running.
- **ruff** with `ALL` selected, Google-style docstrings and `ruff format`; rule exceptions are configured in the generated `pyproject.toml`.
- **mypy** in strict mode, plus extra error codes and the returns and pydantic plugins.
- **[wemake-python-styleguide](https://github.com/wemake-services/wemake-python-styleguide)** with every rule on and no ignores.
- **pytest** with strict markers, plus [hypothesis](https://hypothesis.readthedocs.io/) for property tests; branch coverage is available through `make coverage`, and [mutmut](https://github.com/boxed/mutmut) mutation testing of the pure functions in `domain.py` through `make mutate`.
- **[june](https://github.com/vicolby/june)** rules that enforce the layout, the import layers and the purity of `domain.py`; beyond that they hold no code-style rules.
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
