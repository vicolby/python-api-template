# {{ cookiecutter.project_name }}

{{ cookiecutter.project_description }}

A FastAPI service on Python {{ cookiecutter.python_version }}, held to a strict standard by ruff, mypy, wemake-python-styleguide and june. Failures are values: services return `Result` from [returns](https://github.com/dry-python/returns).

## Start

Install [uv](https://docs.astral.sh/uv/) and june (`brew install vicolby/tap/june`, 0.6.0 or newer), then:

```sh
git init && make install   # dependencies from uv.lock, plus the pre-commit hooks
make run                   # http://127.0.0.1:8000/docs
make check                 # lint, typecheck, test, june verify
```

| Target | Runs |
| --- | --- |
| `make lint` | `ruff check`, `ruff format --check`, `flake8` with every wemake-python-styleguide rule |
| `make typecheck` | `mypy` in strict mode, with the returns and pydantic plugins |
| `make test` | `pytest`, failing under 100% branch coverage |
| `make june-verify` | `june verify`: every rule in `.june/rules` against its examples |
| `make june` | `june verify`, then judges this branch against the default branch |
| `make format` | `ruff format` and `ruff check --fix` |

CI (`.github/workflows/ci.yml`) runs lint, typecheck and test on every push and pull request, and june on pull requests and merge groups.

## Layout

```text
app/
├── main.py            # create_app() and the ASGI app
├── routes.py          # registers every router
├── core/              # shared: settings, base schemas, Result helpers, health route
└── modules/
    └── notes/         # one business module
        ├── routes.py        # HTTP: maps the service Result to responses
        ├── schemas.py       # pydantic API schemas
        ├── models.py        # the entity
        ├── exceptions.py    # failure values the service returns
        ├── service.py       # business rules, returning Result
        └── dependencies.py  # how routes get the service
tests/                 # mirrors app/
├── core/
└── modules/notes/
```

A new module is a copy of `notes/` and its tests, registered in `app/routes.py`. Generic modules shared across projects, such as `auth` or `users`, may sit directly in `app/` with the same files and tests in `tests/<module>/`.

## june rules

`.june/rules` enforces the layout and the imports. Each rule has examples in `rule-tests/`, and its message says how to fix a finding.

| Rule | Enforces |
| --- | --- |
| `LAYOUT01` | `app/` holds `main.py`, `routes.py`, `core/`, `modules/`, and no stray files |
| `LAYOUT02` | a module in `app/modules/` has `routes.py`, `schemas.py`, `service.py`, tests, and only the layout's file names |
| `LAYOUT03` | a generic module directly in `app/` has the same files and `tests/<module>/` |
| `LAYOUT04` | `app/core/` holds `config.py` |
| `LAYOUT05`, `LAYOUT06` | `tests/` mirrors `app/` |
| `NAMING01` | one spelling: `routes.py`, `service.py`, `schemas.py`, `models.py` |
| `LAYER01` | `app/core/` imports nothing outside itself |
| `LAYER02` | only `app/routes.py` imports a routes module |
| `LAYER03` | a service does not import its `dependencies.py` |
| `LAYER04`, `LAYER05` | `models.py` and `schemas.py` do not import the service |
| `LAYER06` | `app/` imports neither `app/main.py` nor the tests |
| `API01` | other modules use a module only through its service and its types |
| `CYCLE01` | modules do not import each other in a circle |

june judges only what a change adds, so the rules fail new violations and never ask for a cleanup of old code.
