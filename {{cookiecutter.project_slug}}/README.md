# {{ cookiecutter.project_name }}

{{ cookiecutter.project_description }}

A FastAPI service on Python 3.14, held to a strict standard by ruff, mypy, wemake-python-styleguide and june. Failures are values: the pure rules in `domain.py` return `Result` from [returns](https://github.com/dry-python/returns), and IO stays in the repository, the service and the clients in `app/services/`. Modules never import each other: they talk through events on an asynchronous message hub, logs go through [loguru](https://github.com/Delgan/loguru), traces through OpenTelemetry, and the database is PostgreSQL, set up with SQLAlchemy and Alembic.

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
| `make test` | `pytest` with strict markers; the tests marked `docker` start PostgreSQL with [testcontainers](https://testcontainers-python.readthedocs.io/), so Docker must be running (`uv run pytest -m "not docker"` skips them) |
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
├── hub.py                   # MessageHub: awaits each event's handlers
├── core/                    # shared: settings, logs, traces, events, base schemas, health route
├── db/                      # SQLAlchemy base, mixins, async engine and sessions
├── services/                # clients of external services
│   └── rates.py             # the exchange-rates API client, on httpx
└── modules/
    ├── orders/              # orders priced in USD, shown in the customer's currency
    │   ├── routes.py        # HTTP: maps the service Result to responses
    │   ├── dependencies.py  # FastAPI Depends objects: builds the service
    │   ├── schemas.py       # pydantic API schemas
    │   ├── models.py        # the order, its status and its events
    │   ├── domain.py        # pure rules: pricing, discounts, tax, state machine
    │   ├── orm.py           # the orders table
    │   ├── repository.py    # the orders table IO, given a session
    │   ├── service.py       # OrderService: calls the domain, announces events
    │   ├── exceptions.py    # the failures the domain returns
    │   └── handlers.py      # how the module reacts to events: it reacts to none
    └── notifications/       # reacts to the events of orders
        ├── handlers.py      # log a message for each order event
        ├── models.py        # protocols of the events it reads
        ├── domain.py        # pure rules: what a notification says
        ├── routes.py        # empty router: no HTTP endpoints
        └── schemas.py       # no request or response schemas
alembic/                     # database migrations, configured by alembic.ini
tests/                       # mirrors app/
├── core/
├── db/
├── services/
└── modules/{orders,notifications}/
```

## The orders example

`orders` is the worked example: an order of items priced in US dollars and shown to the customer in their own currency.

| Request | Does |
| --- | --- |
| `POST /orders` with `{"items": [{"sku": "book", "unit_price": "19.99", "quantity": 2}], "customer_currency": "EUR", "promo_code": "WELCOME10"}` | Places the order (HTTP 201), priced in dollars with its discount and tax, with the total converted at the exchange rate of the moment. An unknown promo code or currency is HTTP 422, and an unreachable rates API is HTTP 502 |
| `GET /orders/{id}` | Answers the order as it was placed: the rate is stored with it, so reading never calls the rates API. HTTP 404 for an unknown id |
| `PUT /orders/{id}/status` with `{"status": "paid"}` | Moves the order to `new`, `paid`, `shipped` or `cancelled` if the state machine allows (HTTP 409 if not) |

`domain.py` holds the rules: `price` takes the promo code's share off the subtotal, then charges 8% tax on the rest, rounding to cents with halves up, and `next_status` allows new to paid or cancelled and paid to shipped or cancelled, so nothing leaves shipped or cancelled and nothing goes back to new. Amounts are rounded to two decimals in every currency, so a currency without minor units, such as JPY, still shows cents. `service.py` gets the rate from `app/services/rates.py`, calls the domain, stores the order through `repository.py` and publishes `OrderCreated` or `OrderStatusChanged`. The only sample promo code is `WELCOME10`, matched exactly, and currency codes must be three uppercase letters. Amounts are `Decimal`, and the API writes them as strings; the API's `items` are the `lines` of the Python code, because wemake-python-styleguide forbids the name `items`.

The `notifications` module reacts to those events with loguru records produced by the functions in `app/modules/notifications/handlers.py` that the hub calls. It stores no data and exposes no HTTP endpoints. The two modules never import each other.

A new module is a copy of `orders/` and its tests, registered in `app/routes.py`, with a `repository.py` if it stores data. Generic modules shared across projects, such as `auth` or `users`, may sit directly in `app/` with the same files and tests in `tests/<module>/`. Modules may use either `service.py` or `services.py`. Shared packages may include `core/`, `db/`, `extensions/`, `services/` and `utils/`; `config.py` and `exceptions.py` may sit directly in `app/`.

## Pure logic and IO

Each module keeps the decisions apart from the IO, so the decisions can be tested with plain values:

| File | Holds | Never |
| --- | --- | --- |
| `domain.py` | Pure functions and values: the same arguments always give the same answer | Imports a repository, service, routes or IO library; reads the clock, randomness or the environment |
| `repository.py` | The module's database IO, given a session | Holds business rules |
| `service.py` | A thin dataclass shell: fetches data through IO, passes it to the domain, then persists or announces the result | Holds business rules; decides without the domain |
| `dependencies.py` | The FastAPI `Depends` objects of the module's routes, such as `OrderServiceDep` | Sits in `routes.py` |

A rule that needs the time takes it as an argument, such as `now: datetime`: the service reads the clock and the domain function compares. `OrderService.create` shows the shape: it calls `domain.price(...)`, asks the rates client for the rate, stores the order through the repository and publishes an event once the transaction is committed. A module that stores nothing needs no `repository.py`. A failure the domain returns (an unknown promo code) is a `Result` value; a failure of IO (the rates API is down) is an exception, which the route maps to HTTP.

Clients of external services, such as a mailer or an object store, do not live in modules, and a module has no `clients.py`: each client is a file in the root `app/services/`, and a module's service receives the client it needs. `app/services/rates.py` is the example: `ExchangeRates`, on [httpx](https://www.python-httpx.org/), asks the Frankfurter API for the price of one dollar in a currency and raises `UnknownCurrencyError` or `RatesUnavailableError`. Its tests build it on `httpx.MockTransport`, so no test reaches the network. Configure the base URL and timeout with `{{ cookiecutter.__env_prefix }}RATES_URL` and `{{ cookiecutter.__env_prefix }}RATES_TIMEOUT`. `LAYOUT01` allows `app/services/`, `LAYOUT02` rejects a `clients.py` in a module, `LAYER13` keeps `app/services/` from importing modules, and `DOMAIN01` keeps `domain.py` from importing it.

`make mutate` runs [mutmut](https://github.com/boxed/mutmut) on the `domain.py` files only. It changes the functions one small step at a time (`not` is dropped, a string changes) and selects the tests that exercise each mutated function from `tests/`, skipping the tests marked `docker`, which need Docker. A change that no test notices *survived*, and the target lists the results. Show one with `uv run --locked mutmut show <name>`, then add the test that fails when that change is made. `pyproject.toml` sets this up under `[tool.mutmut]`, and `uv run --locked mutmut run "app.modules.orders.domain.*"` limits a run to one module.

## Services and events

A service is a frozen dataclass, `@dataclass(frozen=True, eq=False, slots=True)`, built with what it needs and holding no request state. `OrderService` gets its repository, the rates client and `publish`, the coroutine function that announces an event, and `get_service` in `dependencies.py` builds it with `MessageHub.publish`. Services and routes are `async`, because `publish` is: a service awaits `self.publish(event)` after it has committed.

When a service creates something other modules care about, it publishes an event: a frozen dataclass that subclasses `app.core.events.Event` and lives in the module's `models.py`. `app/hub.py` lists which handler functions, from the `handlers.py` of any module, react to each event type. A service never imports another module, and does not import the hub, which would make an import cycle. Handlers are coroutine functions: the hub awaits them one after another in registry order, in the request that published the event. If a handler raises an exception, the hub logs it with the handler and event and continues with the next handler, so a committed order still receives a successful response. There is no task queue, so nothing is delivered after the response.

To react to an event from another module, write an `async` function in your `handlers.py` and add it to `MessageHub.handlers`. A handler never imports the event's module, not even to annotate its parameter: it types the event with a `Protocol` of the fields it reads, as `OrderCreatedFields` does in `app/modules/notifications/models.py`. The notification handlers log the messages their pure domain functions format.

## Logs and traces

`create_app()` sends every log record, including uvicorn's, through loguru as text, filtered by `{{ cookiecutter.__env_prefix }}LOG_LEVEL`. Log with `from loguru import logger`.

Set `{{ cookiecutter.__env_prefix }}OTEL_ENABLED=true` to trace every request with OpenTelemetry and export the spans over OTLP/HTTP to `{{ cookiecutter.__env_prefix }}OTEL_ENDPOINT` (default `http://localhost:4318/v1/traces`).

## Database

`app/db/` holds the SQLAlchemy setup: `Base` (the declarative base, with named constraints), `TimestampMixin`, and `engine.py` with the async engine and `get_session`, a FastAPI dependency (`SessionDep`) giving each request its own `AsyncSession`. Pass that session to the repositories that need it, and commit in the code that owns the transaction: `OrderService` commits before it publishes. `create_db_engine` is the synchronous engine, for Alembic and the tests' setup code, and the application closes the connections when it shuts down. The URL is `{{ cookiecutter.__env_prefix }}DATABASE_URL`, and it defaults to the PostgreSQL that `docker-compose.yml` starts (driver `psycopg`). The database tests need no setup: they start their own PostgreSQL container (the fixtures are in `tests/postgres.py`), so Docker must be running, and the GitHub Actions runners have it. Each test gets a copy of a migrated database, and each module of such tests sets `pytestmark = pytest.mark.docker`. The async tests are marked `@pytest.mark.anyio`.

Alembic reads `Base.metadata` and the same URL. Define a model in a module's `orm.py` and import it from code the module's routes reach, so that importing `app.routes` registers it, then run `make migration m="add notes"`, review the new file in `alembic/versions/`, and `make migrate`. A test fails when the models differ from the migrations.

## june rules

`.june/rules` enforces the layout, imports, the isolation of modules and domain purity. Each rule has examples in `rule-tests/`, and its message says how to fix a finding.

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
| `MODULE01` | a module in `app/modules/` does not import another module, including its package or a type annotation: only `app/hub.py` connects them (`app/routes.py`, `app/main.py`, `tests/` and `alembic/` may import any module); react to its events with a function in your `handlers.py` instead |
| `CYCLE01`, `CYCLE02` | dependency cycles between business modules and between generic modules are rejected using a module graph for each layout; cycles between files inside one module are allowed |

The `DOMAIN` rules judge each `domain.py` in `app/modules/` and `app/`. `DOMAIN03` matches the usual spellings, so it does not follow an alias such as `import time as t`.

Cycles are checked separately within top-level modules and business modules.
A cycle between the two groups is not detected yet.

june judges only what a change adds, so the rules fail new violations and never ask for a cleanup of old code.
