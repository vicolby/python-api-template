# {{ cookiecutter.project_name }}

{{ cookiecutter.project_description }}

A FastAPI service on Python 3.14, held to a strict standard by ruff, mypy, wemake-python-styleguide and june. Failures are values: the pure rules in `domain.py` return `Result` from [returns](https://github.com/dry-python/returns), and IO stays in the repository and the service. Modules talk to each other through events on a message hub, logs go through [loguru](https://github.com/Delgan/loguru), traces through OpenTelemetry, and the database is PostgreSQL, set up with SQLAlchemy and Alembic.

## Start

Install [uv](https://docs.astral.sh/uv/), Docker and june (`brew install vicolby/tap/june`, 0.6.0 or newer), then:

```sh
git init && make install    # dependencies from uv.lock, plus the pre-commit hooks
docker compose up -d --wait # PostgreSQL for local development
make migrate                # apply the database migrations
make run                    # http://127.0.0.1:8000/docs
make check                  # lint, typecheck, test, june verify
```

| Target | Runs |
| --- | --- |
| `make lint` | `ruff check`, `ruff format --check`, `flake8` with every wemake-python-styleguide rule |
| `make typecheck` | `mypy` in strict mode, with the returns and pydantic plugins |
| `make test` | `pytest` with strict markers; the database tests start PostgreSQL in Docker with [testcontainers](https://testcontainers-python.readthedocs.io/), so Docker must be running |
| `make coverage` | Optional branch coverage report, with no coverage threshold |
| `make mutate` | Optional [mutmut](https://github.com/boxed/mutmut) run: changes the pure functions in `domain.py` and lists the changes no test notices |
| `make migrate` | `alembic upgrade head`: applies every database migration |
| `make migration m="add notes"` | `alembic revision --autogenerate`: writes a migration from the changes to the ORM models |
| `make june-verify` | `june verify`: every rule in `.june/rules` against its examples |
| `make june` | `june verify`, then judges this branch against the default branch |
| `make format` | `ruff format` and `ruff check --fix` |

CI (`.github/workflows/ci.yml`) runs lint, typecheck and test on pushes to `main`, pull requests and merge groups, and june on pull requests and merge groups.

## Layout

```text
app/
├── main.py                  # create_app() and the ASGI app
├── routes.py                # registers every router
├── hub.py                   # MessageHub: passes each event to its handlers
├── core/                    # shared: settings, logs, traces, events, base schemas, health route
├── db/                      # SQLAlchemy base, mixins, engine and sessions
└── modules/
    └── greetings/           # stateless example module
        ├── routes.py        # HTTP: maps the service Result to responses
        ├── dependencies.py  # FastAPI Depends objects: builds the service
        ├── schemas.py       # pydantic API schemas
        ├── models.py        # the greeting value and the GreetingCreated event
        ├── domain.py        # pure rules: greet() validates and returns Result
        ├── service.py       # GreetingService: calls the domain, announces events
        └── handlers.py      # how the module reacts to events
alembic/                     # database migrations, configured by alembic.ini
tests/                       # mirrors app/
├── core/
├── db/
└── modules/greetings/
```

`POST /greetings` accepts `{"name": "Ada"}` and returns `{"message": "Hello, Ada!"}`. Blank names return HTTP 422. The service stores no request data, so `greetings` has no `repository.py`.

A new module is a copy of `greetings/` and its tests, registered in `app/routes.py`, with a `repository.py` if it stores data. Generic modules shared across projects, such as `auth` or `users`, may sit directly in `app/` with the same files and tests in `tests/<module>/`. Modules may use either `service.py` or `services.py`. Shared packages may include `core/`, `db/`, `extensions/`, `services/` and `utils/`; `config.py` and `exceptions.py` may sit directly in `app/`.

## Pure logic and IO

Each module keeps the decisions apart from the IO, so the decisions can be tested with plain values:

| File | Holds | Never |
| --- | --- | --- |
| `domain.py` | Pure functions and values: the same arguments always give the same answer | Imports a repository, service, routes or IO library; reads the clock, randomness or the environment |
| `repository.py` | The module's database IO, given a session | Holds business rules |
| `service.py` | A thin dataclass shell: fetches data through IO, passes it to the domain, then persists or announces the result | Holds business rules; decides without the domain |
| `dependencies.py` | The FastAPI `Depends` objects of the module's routes, such as `GreetingServiceDep` | Sits in `routes.py` |

A rule that needs the time takes it as an argument, such as `now: datetime`: the service reads the clock and the domain function compares. `GreetingService.greet` shows the shape: it calls `domain.greet(name)` and publishes an event when the answer is a success. `greetings` stores nothing, so it has no `repository.py`; a module that does adds one, and its service reads through it before calling the domain and writes through it afterwards.

Clients of external services, such as a mailer or an object store, do not live in modules, and a module has no `clients.py`: each client is a file in the root `app/services/` (`app/services/mailer.py`), and a module's service receives the client it needs. The template ships no example client. `LAYOUT01` allows `app/services/`, `LAYOUT02` rejects a `clients.py` in a module, `LAYER13` keeps `app/services/` from importing modules, and `DOMAIN01` keeps `domain.py` from importing it.

`make mutate` runs [mutmut](https://github.com/boxed/mutmut) on the `domain.py` files only, because pure functions need no fakes and their mutants die in milliseconds. It changes the functions one small step at a time (`strip()` becomes `None`, `not` is dropped, a string changes) and runs the test suite against each change, skipping `tests/db`, which needs Docker. A change that no test notices *survived*, and `mutmut results` lists it. Show one with `uv run mutmut show <name>`, then add the test that fails when that change is made. `pyproject.toml` sets this up under `[tool.mutmut]`, and `mutmut run "app.modules.greetings.domain.*"` limits a run to one module.

## Services and events

A service is a frozen dataclass, `@dataclass(frozen=True, eq=False, slots=True)`, built with what it needs and holding no request state. `GreetingService` gets `publish`, the function that announces an event, and `get_service` in `dependencies.py` builds it with `MessageHub.publish`.

When a service creates something other modules care about, it publishes an event: a frozen dataclass that subclasses `app.core.events.Event` and lives in the module's `models.py`. `app/hub.py` lists which handler functions, from the `handlers.py` of any module, react to each event type. A service never imports another module, and does not import the hub, which would make an import cycle. Handlers run synchronously, in the request that published the event.

To react to an event from another module, write a function in your `handlers.py` and add it to `MessageHub.handlers`.

## Logs and traces

`create_app()` sends every log record, including uvicorn's, through loguru as text, filtered by `{{ cookiecutter.__env_prefix }}LOG_LEVEL`. Log with `from loguru import logger`.

Set `{{ cookiecutter.__env_prefix }}OTEL_ENABLED=true` to trace every request with OpenTelemetry and export the spans over OTLP/HTTP to `{{ cookiecutter.__env_prefix }}OTEL_ENDPOINT` (default `http://localhost:4318/v1/traces`).

## Database

`app/db/` holds the SQLAlchemy setup: `Base` (the declarative base, with named constraints), `TimestampMixin`, and `engine.py` with the engine and `get_session`, a FastAPI dependency giving each request its own session. Pass that session to the services that need it, and commit in the code that owns the transaction. The URL is `{{ cookiecutter.__env_prefix }}DATABASE_URL`, and it defaults to the PostgreSQL that `docker-compose.yml` starts (driver `psycopg`). The database tests need no setup: they start their own PostgreSQL container, so Docker must be running, and the GitHub Actions runners have it.

Alembic reads `Base.metadata` and the same URL. Define a model in a module's `orm.py` and import it from code the module's routes reach, so that importing `app.routes` registers it, then run `make migration m="add notes"`, review the new file in `alembic/versions/`, and `make migrate`. A test fails when the models differ from the migrations.

## june rules

`.june/rules` enforces the layout and the imports. Each rule has examples in `rule-tests/`, and its message says how to fix a finding.

| Rule | Enforces |
| --- | --- |
| `LAYOUT01` | `app/` holds its entry points, `hub.py`, `core/`, `db/` and `modules/`, and allows the reference's other app-level files and packages, such as `services/` for external-service clients |
| `LAYOUT02`, `LAYOUT03` | business and generic modules have routes, schemas, handlers and mirrored tests; both service spellings are allowed, and `domain.py`, `repository.py` and `dependencies.py` are optional |
| `LAYOUT05`, `LAYOUT06` | `tests/` mirrors `app/` |
| `LAYOUT07` | `app/db/` holds the declarative base and the engine |
| `DOMAIN01` | `domain.py` does not import a repository, service, routes, handlers, dependencies, ORM model, `app/db/`, the clients in `app/services/`, the hub, the settings in `app/config.py` or `app/core/`, or the logging, tracing and middleware in `app/core/` or `app/extensions/` |
| `DOMAIN02` | `domain.py` does not import an IO library: sqlalchemy, alembic, psycopg, httpx, requests, aiohttp, fastapi, starlette, loguru, logging, opentelemetry, pydantic_settings, subprocess or socket |
| `DOMAIN03` | `domain.py` does not read the clock, randomness or the environment: `datetime.now()`, `time.time()`, `random.choice()`, `uuid.uuid4()`, `os.environ` and the like, also when imported by name or passed by reference |
| `LAYER01`, `LAYER10`, `LAYER11`, `LAYER12`, `LAYER13` | shared and infrastructure packages (`core`, `db`, `utils`, `extensions`, `services`) do not import business modules or app entry points |
| `CYCLE01`, `CYCLE02` | dependency cycles between business modules and between generic modules are rejected using a module graph for each layout; cycles between files inside one module are allowed |

The `DOMAIN` rules judge each `domain.py` in `app/modules/` and `app/`. `DOMAIN03` matches the usual spellings, so it does not follow an alias such as `import time as t`.

Cycles are checked separately within top-level modules and business modules.
A cycle between the two groups is not detected yet.

june judges only what a change adds, so the rules fail new violations and never ask for a cleanup of old code.
