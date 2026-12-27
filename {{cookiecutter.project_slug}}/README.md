# {{ cookiecutter.project_name }}

{{ cookiecutter.project_description }}

A FastAPI service on Python 3.14, held to a strict standard by ruff, mypy, wemake-python-styleguide and june. Failures are values: services return `Result` from [returns](https://github.com/dry-python/returns).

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
| `make test` | `pytest` with strict markers |
| `make coverage` | Optional branch coverage report, with no coverage threshold |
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
    └── greetings/     # stateless example module
        ├── routes.py  # HTTP: maps the service Result to responses
        ├── schemas.py # pydantic API schemas
        ├── models.py  # the greeting value
        └── service.py # pure validation, returning Result
tests/                 # mirrors app/
├── core/
└── modules/greetings/
```

`POST /greetings` accepts `{"name": "Ada"}` and returns `{"message": "Hello, Ada!"}`. Blank names return HTTP 422. The service stores no request data.

A new module is a copy of `greetings/` and its tests, registered in `app/routes.py`. Generic modules shared across projects, such as `auth` or `users`, may sit directly in `app/` with the same files and tests in `tests/<module>/`. Modules may use either `service.py` or `services.py`. Shared packages may include `core/`, `db/`, `extensions/`, `services/` and `utils/`; `config.py`, `exceptions.py` and `hub.py` may sit directly in `app/`.

## june rules

`.june/rules` enforces the layout and the imports. Each rule has examples in `rule-tests/`, and its message says how to fix a finding.

| Rule | Enforces |
| --- | --- |
| `LAYOUT01` | `app/` holds its entry points, `core/` and `modules/`, and allows the reference's app-level files and packages |
| `LAYOUT02`, `LAYOUT03` | business and generic modules have routes, schemas and mirrored tests; both service spellings are allowed |
| `LAYOUT05`, `LAYOUT06` | `tests/` mirrors `app/` |
| `LAYER01` | `app/core/` imports shared packages and configuration, rather than business modules or entry points |
| `LAYER02` | only `app/routes.py` imports a routes module |
| `LAYER03`, `LAYER07` | services do not import their module's `dependencies.py` |
| `LAYER04`, `LAYER08` | models do not import their module's schemas, services or dependencies |
| `LAYER05`, `LAYER09` | schemas do not import their module's services or dependencies |
| `LAYER06` | `app/` imports neither `app/main.py` nor the tests |
| `API01`, `API02` | other modules use a module through its service and types, at either supported location |
| `CYCLE01`, `CYCLE02` | dependency cycles between business modules and between generic modules are rejected using a module graph for each layout; cycles between files inside one module are allowed |

june judges only what a change adds, so the rules fail new violations and never ask for a cleanup of old code.
