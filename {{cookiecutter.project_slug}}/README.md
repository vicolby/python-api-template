# {{ cookiecutter.project_name }}

{{ cookiecutter.project_description }}

A FastAPI service on Python 3.14, held to a strict standard by ruff, mypy, wemake-python-styleguide and june. Failures are values: the pure rules in `domain.py` return `Result` from [returns](https://github.com/dry-python/returns), and IO stays in the repository, the service and the clients in `app/services/`. Modules never import each other: they talk through events on an asynchronous message hub, logs go through [loguru](https://github.com/Delgan/loguru) as text or JSON, with request and trace ids, traces and request metrics through OpenTelemetry, the database is PostgreSQL, set up with SQLAlchemy and Alembic, API errors follow the [shared error handling](#errors), and a `Dockerfile` builds the image the service runs in.

## Start

Install [uv](https://docs.astral.sh/uv/), Docker and june (`brew install vicolby/tap/june`, 0.6.0 or newer), then:

```sh
git init && make install    # dependencies from uv.lock, plus the pre-commit hooks
docker compose up -d --wait # PostgreSQL for local development
make migrate                # apply the database migrations
make run                    # http://127.0.0.1:8000/docs
make check                  # lint, typecheck, test, fuzz, june verify
```

| Target | Runs |
| --- | --- |
| `make lint` | `ruff check`, `ruff format --check`, `flake8` with every wemake-python-styleguide rule; `.flake8` raises one limit, `max-module-members` to 15, so that a `domain.py` may hold the pure functions of its module |
| `make typecheck` | `mypy` in strict mode, with the returns and pydantic plugins |
| `make test` | `pytest` with strict markers, without the tests marked `fuzz`; the tests marked `docker` start PostgreSQL with [testcontainers](https://testcontainers-python.readthedocs.io/), so Docker must be running (`uv run pytest -m "not docker"` skips them) |
| `make fuzz` | [Schemathesis](https://schemathesis.readthedocs.io/) generates requests from the OpenAPI document and sends them to the app, as described in [Fuzzing the API](#fuzzing-the-api) |
| `make coverage` | Optional branch coverage report, with no coverage threshold |
| `make mutate` | Optional [mutmut](https://github.com/boxed/mutmut) run: changes the pure functions in `domain.py` and lists the changes no test notices |
| `make migrate` | `alembic upgrade head`: applies every database migration |
| `make migration m="add notes"` | `alembic revision --autogenerate`: writes a migration from the changes to the ORM models |
| `make run` | `uvicorn` with reload and without its own access log, which the app's access record replaces |
| `make image` | `docker build`: the container image of the service, described in [Container image](#container-image) |
| `make audit` | Dependency vulnerability scan; see [Dependency security](#dependency-security) for scope and failure handling. Requires network access and runs separately from `make check` |
| `make june-verify` | `june verify`: every rule in `.june/rules` against its examples |
| `make june` | `june verify`, then judges this branch against the default branch |
| `make format` | `ruff format` and `ruff check --fix` |

CI (`.github/workflows/ci.yml`) runs lint, typecheck, test and fuzz on pushes to `main`, pull requests and merge groups, builds the image, and runs june on pull requests and merge groups. See [Dependency security](#dependency-security) for dependency audit coverage and local secret scanning.

## Layout

```text
app/
├── main.py                  # create_app() and the ASGI app
├── routes.py                # registers every router: the API under /v1, health at /health
├── hub.py                   # MessageHub: awaits each event's handlers
├── core/                    # shared: settings, logs, request ids and access log, metrics, traces, CORS, security headers, rate limiting, events, base schemas, problem details and their handlers, health routes
├── db/                      # SQLAlchemy base, mixins, async engine, sessions and readiness probe
├── services/                # clients of external services
│   ├── rates.py             # the exchange-rates API client, on httpx
│   └── retry.py             # when and how a client asks again, with tenacity
└── modules/
    ├── orders/              # orders priced in USD, shown in the customer's currency
    │   ├── routes.py        # the orders HTTP endpoints
    │   ├── dependencies.py  # FastAPI Depends objects: builds the service
    │   ├── schemas.py       # pydantic API schemas
    │   ├── models.py        # the order, its status and its events
    │   ├── domain.py        # pure rules: pricing, discounts, tax, state machine, cursors, fingerprints
    │   ├── orm.py           # the orders and idempotency keys tables
    │   ├── repository.py    # the orders and keys tables IO, given a session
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
Dockerfile                   # the image: multi-stage, with uv, as an unprivileged user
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
| `POST /v1/orders` with `{"items": [{"sku": "book", "unit_price": "19.99", "quantity": 2}], "customer_currency": "EUR", "promo_code": "WELCOME10"}` | Places the order (HTTP 201), priced in dollars with its discount and tax, with the total converted at the exchange rate of the moment. An unknown promo code or currency is HTTP 422, and a rates API that stays unreachable, after the retries described in [Pure logic and IO](#pure-logic-and-io), is HTTP 503, both as [problems](#errors). With an `Idempotency-Key` header, repeating the request places no second order, as described in [Idempotency keys](#idempotency-keys) |
| `GET /v1/orders/{id}` | Answers the order as it was placed: the rate is stored with it, so reading never calls the rates API. HTTP 404, as a problem, for an unknown id |
| `PUT /v1/orders/{id}/status` with `{"status": "paid"}` | Moves the order to `new`, `paid`, `shipped` or `cancelled` if the state machine allows (HTTP 409, as a problem, if not) |
| `GET /v1/orders?limit=20&cursor=...` | Answers a page of orders and the cursor of the next, as described in [Pagination](#pagination) |

`domain.py` holds the rules: `price` takes the promo code's share off the subtotal, then charges 8% tax on the rest, rounding to cents with halves up, and `next_status` allows new to paid or cancelled and paid to shipped or cancelled, so nothing leaves shipped or cancelled and nothing goes back to new. Amounts are rounded to two decimals in every currency, so a currency without minor units, such as JPY, still shows cents. `service.py` gets the rate from `app/services/rates.py`, calls the domain, stores the order through `repository.py` and publishes `OrderCreated` or `OrderStatusChanged`. The orders API has no authentication or ownership checks, so any caller can read and change any order: a real service must add access control before it serves real customers. The only sample promo code is `WELCOME10`, matched exactly, and currency codes must be three uppercase letters. Amounts are `Decimal`, and the API writes them as strings; the API's `items` are the `lines` of the Python code, because wemake-python-styleguide forbids the name `items`.

The `notifications` module reacts to those events with loguru records produced by the functions in `app/modules/notifications/handlers.py` that the hub calls. It stores no data and exposes no HTTP endpoints. The two modules never import each other.

A new module is a copy of `orders/` and its tests, registered in `v1_router` in `app/routes.py`, with a `repository.py` if it stores data. Generic modules shared across projects, such as `auth` or `users`, may sit directly in `app/` with the same files and tests in `tests/<module>/`. Modules may use either `service.py` or `services.py`. Shared packages may include `core/`, `db/`, `extensions/`, `services/` and `utils/`; `config.py` and `exceptions.py` may sit directly in `app/`.

## Versioning, pagination and idempotency

### Versioning

The API lives under `/v1`: `app/routes.py` includes the routers of the modules in `v1_router`, whose prefix is `API_V1_PREFIX`, so the orders are at `/v1/orders`. Nothing answers the unversioned `/orders`. The health routes stay at `/health/live` and `/health/ready`: a platform probes them, and they are no part of the API a caller depends on. A breaking change adds a `v2_router` next to `v1_router`, with its own routes, and keeps `/v1` running until its callers have moved. The version is part of every route template in the access log and the metrics, so a version never shares a series with another.

### Pagination

`GET /v1/orders` lists orders in pages, by cursor:

| Query parameter | Meaning |
| --- | --- |
| `limit` | How many orders at most: 1 to 100, 20 by default (`DEFAULT_LIMIT` and `MAX_LIMIT` in `domain.py`). Anything else is a 422 problem |
| `cursor` | The `next_cursor` of the previous page. A text this API did not give out is a 422 problem |

```json
{"orders": [{"id": "0197...", "status": "new", "...": "..."}], "next_cursor": "AZaPPhwqez2OT1prfI2eDw"}
```

Orders come by id, ascending, and the ids are UUIDs of version 7, which start with the time of ID generation. This is live keyset pagination: each page reads the committed rows visible to its query, rather than a snapshot shared across pages. The listing is stable while the dataset is unchanged. Orders committed concurrently with paging may be missed or seen on a later page: an id is assigned before its transaction commits, so a slow commit can land behind a cursor already handed out. This applies with or without an idempotency key. `next_cursor` is `null` when the query finds no further page. A cursor is opaque to callers (it is the id of the last order shown, in URL-safe base64), and `encode_cursor` and `decode_cursor` in `domain.py` are the only code that knows its format. `service.py` fetches one order more than the page holds, and `paginate` uses it to tell whether the page is the last. The query is `WHERE id > :cursor ORDER BY id LIMIT :n`, which the primary key serves. Filtering and sorting are not offered: a cursor only works with the order it was made for.

### Idempotency keys

`POST /v1/orders` accepts an `Idempotency-Key` header: 1 to 255 visible ASCII characters, such as a UUID the client made for the checkout. The header is optional, and a request without it always places an order.

| Request | Answers |
| --- | --- |
| A key nobody used | Places the order, as without a key, and keeps the key with it |
| The same key and the same request | HTTP 201 with the order the key placed, as the order is now, and places none: no second order, no second `OrderCreated`, and no call to the rates API |
| The same key and another request | HTTP 422, as a problem: `The Idempotency-Key was used with a different request.` |
| A request that fails, such as an unknown promo code | Its own failure, and the key stays free for the corrected request |

The same request means the same order whatever the spelling of its JSON: `domain.fingerprint` hashes the lines, the currency and the promo code, with each price written the same (`19.9` and `19.90` are one), so the key table keeps a SHA-256 and never the request. Its format must not change while keys are stored: a test pins it.

The keys are in the `order_idempotency_keys` table, which the Alembic migration `create_order_idempotency_keys` makes: one row for each keyed order, with the key under a unique constraint (`uq_order_idempotency_keys_key`), the fingerprint, and the order it placed, whose row is written in the same transaction. Two requests with one key at the same time cannot both place an order: the service takes a transaction advisory lock on the key (`pg_advisory_xact_lock`) before it looks the key up, so the second waits for the first to commit and then finds its order, and the unique constraint is the safety net below it. The lock is held while the first request asks the rates API, so a duplicate waits for at most that long and the statement timeout.

Keys never expire, and nothing deletes them: there is no cleanup job. The table grows by one small row for each keyed order, and `created_at` lets an operator keep it to a window with a plain `DELETE FROM order_idempotency_keys WHERE created_at < now() - interval '30 days'`: after that, the key places a new order, so choose a window longer than any client retries. The keys are global, because the orders API has no authentication to scope them to a caller.

## Pure logic and IO

Each module keeps the decisions apart from the IO, so the decisions can be tested with plain values:

| File | Holds | Never |
| --- | --- | --- |
| `domain.py` | Pure functions and values: the same arguments always give the same answer | Imports a repository, service, routes or IO library; reads the clock, randomness or the environment |
| `repository.py` | The module's database IO, given a session | Holds business rules |
| `service.py` | A thin dataclass shell: fetches data through IO, passes it to the domain, then persists or announces the result | Holds business rules; decides without the domain |
| `dependencies.py` | The FastAPI `Depends` objects of the module's routes, such as `OrderServiceDep` | Sits in `routes.py` |

A rule that needs the time takes it as an argument, such as `now: datetime`: the service reads the clock and the domain function compares. `OrderService.create` shows the shape: it calls `domain.price(...)`, asks the rates client for the rate, stores the order through the repository and publishes an event once the transaction is committed. A module that stores nothing needs no `repository.py`. A failure the domain returns (an unknown promo code) is a `Result` value; a failure of IO (the rates API is down) is an exception. See [Errors](#errors) for HTTP handling.

Clients of external services, such as a mailer or an object store, do not live in modules, and a module has no `clients.py`: each client is a file in the root `app/services/`, and a module's service receives the client it needs. `app/services/rates.py` is the example: `ExchangeRates`, on [httpx](https://www.python-httpx.org/), asks the Frankfurter API for the price of one dollar in a currency and raises `UnknownCurrencyError` or `RatesUnavailableError`. Its tests build it on `httpx.MockTransport`, so no test reaches the network, and wait for nothing: the client takes the `sleep` it pauses with.

A client of an external service sets explicit timeouts and asks again when a failure may pass. `ExchangeRates` uses `{{ cookiecutter.__env_prefix }}RATES_CONNECT_TIMEOUT` (default 2 seconds) to open a connection, and `{{ cookiecutter.__env_prefix }}RATES_TIMEOUT` (default 5) to write, read and wait for a free connection, in each attempt. A network failure, a timeout or a 5xx answer is retried, with [tenacity](https://tenacity.readthedocs.io/), up to `{{ cookiecutter.__env_prefix }}RATES_ATTEMPTS` requests in all (default 3), after an exponential delay that starts at `{{ cookiecutter.__env_prefix }}RATES_BACKOFF` seconds (default 0.2) and doubles each time, with independently sampled jitter of up to the configured initial delay added to each pause, so that clients that failed together do not return together. No pause is longer than 5 seconds (`MAX_BACKOFF` in `app/services/retry.py`). A 4xx answer is never retried, nor is an answer that is not a rate: asking again would not change it. A 404 is `UnknownCurrencyError`, and any other failure that is final, or that stays after the last attempt, is `RatesUnavailableError`, an `UnavailableError` that the handlers answer as a 503 problem, with a `detail` that says nothing of the API. Each retry is logged as a warning with its attempt, its pause and the type of the failure, never its message. These are phase and network-inactivity limits, not an overall deadline: an upstream that keeps sending chunks within the read timeout can keep an attempt running indefinitely. Attempts and backoff therefore do not bound the total response time. A new client takes its policy from `retry.retrying(...)`. Configure the base URL with `{{ cookiecutter.__env_prefix }}RATES_URL`. `LAYOUT01` allows `app/services/`, `LAYOUT02` rejects a `clients.py` in a module, `LAYER13` keeps `app/services/` from importing modules, and `DOMAIN01` keeps `domain.py` from importing it.

`make mutate` runs [mutmut](https://github.com/boxed/mutmut) on the `domain.py` files only. It changes the functions one small step at a time (`not` is dropped, a string changes) and selects the tests that exercise each mutated function from `tests/`, skipping the tests marked `docker`, which need Docker. A change that no test notices *survived*, and the target lists the results. Show one with `uv run --locked mutmut show <name>`, then add the test that fails when that change is made. `pyproject.toml` sets this up under `[tool.mutmut]`, and `uv run --locked mutmut run "app.modules.orders.domain.*"` limits a run to one module.

## Services and events

A service is a frozen dataclass, `@dataclass(frozen=True, eq=False, slots=True)`, built with what it needs and holding no request state. `OrderService` gets its repository, the rates client and `publish`, the coroutine function that announces an event, and `get_service` in `dependencies.py` builds it with `MessageHub.publish`. Services and routes are `async`, because `publish` is: a service awaits `self.publish(event)` after it has committed.

When a service creates something other modules care about, it publishes an event: a frozen dataclass that subclasses `app.core.events.Event` and lives in the module's `models.py`. `app/hub.py` lists which handler functions, from the `handlers.py` of any module, react to each event type. A service never imports another module, and does not import the hub, which would make an import cycle. Handlers are coroutine functions: the hub awaits them one after another in registry order, in the request that published the event. If a handler raises an exception, the hub logs it with the handler and event and continues with the next handler, so a committed order still receives a successful response. There is no task queue, so nothing is delivered after the response.

To react to an event from another module, write an `async` function in your `handlers.py` and add it to `MessageHub.handlers`. A handler never imports the event's module, not even to annotate its parameter: it types the event with a `Protocol` of the fields it reads, as `OrderCreatedFields` does in `app/modules/notifications/models.py`. The notification handlers log the messages their pure domain functions format.

## Logs and traces

`create_app()` sends every log record, including uvicorn's, through loguru to stderr, filtered by `{{ cookiecutter.__env_prefix }}LOG_LEVEL`. Log with `from loguru import logger`. Records are queued (`enqueue=True`) and written by another thread, so logging does not block async code. When the app stops, its lifespan writes out the queue and logs directly from then on, because uvicorn ends the process with SIGTERM right after shutdown, which would otherwise lose the last queued records.

`{{ cookiecutter.__env_prefix }}LOG_FORMAT` chooses the layout: `text` (the default) is a readable line followed by a traceback when present, and `json` is one JSON object per line for production:

```json
{"service": "My Service", "environment": "production", "version": "1.4.0", "request_id": "5b1c0f0e6c3a4d9b8e2f7a1d4c6b9e30", "method": "GET", "route": "/v1/orders/{order_id}", "status": 200, "duration_ms": 3.42, "trace_id": "0af7651916cd43dd8448eb211c80319c", "span_id": "b7ad6b7169203331", "timestamp": "2026-12-28T12:00:00.123+00:00", "level": "INFO", "message": "GET /v1/orders/{order_id} 200", "logger": "app.core.middleware", "function": "log_access", "line": 117}
```

Both formats emit `service`, `environment` and `version` on every record. Text access records also emit `method`, `route`, `status` and `duration_ms` as named fields.

The JSON fields are:

| Field | Holds |
| --- | --- |
| `timestamp`, `level`, `message`, `logger`, `function`, `line` | on every JSON record; the timestamp is UTC. Extra fields from `logger.bind(...)` join the record, but never replace these. Text uses a local timestamp and shows the level, logger, function and line before the message |
| `service`, `environment`, `version` | on every record, from `{{ cookiecutter.__env_prefix }}APP_NAME`, `{{ cookiecutter.__env_prefix }}ENVIRONMENT` (default `development`) and `{{ cookiecutter.__env_prefix }}APP_VERSION`: set the version when you deploy, for example to the commit |
| `request_id` | on records logged inside the request middleware's context, including the hub's handlers, access record and middleware's exception record |
| `trace_id`, `span_id` | on every record logged inside an OpenTelemetry span, as hexadecimal |
| `exception` | the traceback, with no variable values, when the record has an exception |

`RequestContextMiddleware` (`app/core/middleware.py`) takes the `X-Request-ID` of the request, or makes one, and binds it to records inside its context with `logger.contextualize`. Responses sent through the middleware carry the `X-Request-ID` header. A value that is not 1 to 128 letters, digits, dots, dashes or underscores is replaced, so a caller cannot forge log lines. A crash is logged by the middleware with its traceback and request id, then re-raised. The framework renders HTTP 500: a generic problem (see [Errors](#errors)), or its debug traceback when `{{ cookiecutter.__env_prefix }}DEBUG=true`. Those framework error responses bypass the middleware's response wrapper and carry no request-id header. If a streaming response has already started, its existing status and header remain. The middleware's exception record still carries the request id in both cases.

The same middleware logs one access record per request: `method`, the route template (`/v1/orders/{order_id}`, with its version and never the raw path), `status` and `duration_ms`. A crash before response start is logged with status 500; a crash after response start keeps the status already sent. A path that matches no route has `"route": null`. Request and response bodies, headers, query strings and raw paths are never logged, and tracebacks never show variable values (`diagnose=False`). SQLAlchemy statement errors show only their exception type and stack locations in both formats, omitting messages and chains because PostgreSQL diagnostics can contain request values. Both database engines also hide bound SQL parameters. Uvicorn's own access log is off, so a request is not logged twice: `make run` passes `--no-access-log`, and `configure_logging` silences the `uvicorn.access` logger even when the server starts without that flag.

Set `{{ cookiecutter.__env_prefix }}OTEL_ENABLED=true` to trace every request with OpenTelemetry and export the spans over OTLP/HTTP to `{{ cookiecutter.__env_prefix }}OTEL_ENDPOINT` (default `http://localhost:4318/v1/traces`). Telemetry is configured last in `create_app()`, so its span is open around the middleware and the access record carries the trace ids. Crashes propagate through the instrumentation, which records the exception event and error status on the server span. Shipping logs to a collector is left to the platform that runs the service, which reads stderr.

The tests that read the logs ask for the `json_logs` fixture (`tests/logs.py`), which makes the apps of the test log JSON, and build the app inside the test body.

### Metrics

With the same `{{ cookiecutter.__env_prefix }}OTEL_ENABLED=true`, `app/core/metrics.py` measures every HTTP request and exports the metrics over OTLP/HTTP to `{{ cookiecutter.__env_prefix }}OTEL_METRICS_ENDPOINT` (default `http://localhost:4318/v1/metrics`), once a minute and when the application shuts down (`OTEL_METRIC_EXPORT_INTERVAL`, in milliseconds, changes the minute). As with traces, the `MeterProvider` belongs to the application and is never made global, so each app measures on its own. See [Health and shutdown](#health-and-shutdown) for provider cleanup. The metrics are the three of RED:

| Metric | Is | Use it for |
| --- | --- | --- |
| `http.server.requests` | a counter of requests, in `{request}` | the rate of requests, and the errors: those with a `http.response.status_code` of 500 or more, over all of them |
| `http.server.request.duration` | a histogram of seconds, with the buckets OpenTelemetry advises for requests (5 ms to 10 s) | the duration: its percentiles, and its count, which is the same as the counter's |

Both carry three labels: `http.request.method`, `http.route` and `http.response.status_code`. The route is the template of the path, such as `/v1/orders/{order_id}`, with the prefixes of the routers it was included under (`route_template` in `app/core/telemetry.py` reads them from FastAPI) and never the raw path, so what callers put in a path, ids and queries included, cannot make a new series; a path that matches no route has no `http.route`, so unmatched paths share a series for each method and status, and a method that is not a standard one is `_OTHER`. A crash before the response starts counts as a 500. The metrics carry the service name, as the spans do. The middleware is added before telemetry, inside the span of the request, and `app/core/metrics.py` is on the list of files `DOMAIN01` keeps `domain.py` from importing.

## Database

`app/db/` holds the SQLAlchemy setup: `Base` (the declarative base, with named constraints), `TimestampMixin`, and `engine.py` with the async engine and `get_session`, a FastAPI dependency (`SessionDep`) giving each request its own `AsyncSession`. `probe.py` holds the bounded database readiness query. Pass that session to the repositories that need it, and commit in the code that owns the transaction: `OrderService` commits before it publishes. `create_db_engine` is the synchronous engine, for Alembic and the tests' setup code, and the application closes the connections when it shuts down. The pool and the timeouts of the async engine are described in [Health and shutdown](#health-and-shutdown). The URL is `{{ cookiecutter.__env_prefix }}DATABASE_URL`, and it defaults to the PostgreSQL that `docker-compose.yml` starts (driver `psycopg`). The database tests need no setup: they start their own PostgreSQL container (the fixtures are in `tests/postgres.py`), so Docker must be running, and the GitHub Actions runners have it. Each test gets its own database, and the tests carry the `docker` marker, alongside `fuzz` for the API fuzz tests. The async tests are marked `@pytest.mark.anyio`.

Alembic reads `Base.metadata` and the same URL. Define a model in a module's `orm.py` and import it from code the module's routes reach, so that importing `app.routes` registers it, then run `make migration m="add notes"`, review the new file in `alembic/versions/`, and `make migrate`. A test fails when the models differ from the migrations.

## Errors

With `{{ cookiecutter.__env_prefix }}DEBUG=false` (the default), the handlers in `app/core/exception_handlers.py` answer failures as `application/problem+json`, the problem details of [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457), so no module invents an error shape. See [Logs and traces](#logs-and-traces) for debug tracebacks and failures after a streaming response has started.

```json
{"type": "about:blank", "title": "Conflict", "status": 409, "detail": "An order cannot go from shipped to new"}
```

`type` is `about:blank`, so the `title` is the name of the status, and `detail` says what went wrong in this request. The answers:

| Failure | Status | `detail` |
| --- | --- | --- |
| An exception that subclasses `NotFoundError`, `ConflictError` or `UnprocessableError` from `app/core/exceptions.py` (also `BadGatewayError` and `UnavailableError`) | 404, 409, 422 (502, 503) | the message of the exception |
| A request that fails validation: its body, query, path or headers | 422 | `The request is not valid.`, with `errors`: a `loc`, `msg` and `type` for each field, and nothing of its input |
| An error of the framework, such as an unknown path or a wrong method | its own, such as 404 or 405, with its headers | none |
| A request over the rate limit | 429 | see [Rate limiting](#rate-limiting) |
| Any other exception | 500 | `The service failed to handle the request.`: no exception name, message or traceback. The middleware logged the exception with its request id |

The domain returns its failures as values, and its exceptions subclass those of the core: `UnknownPromoCodeError`, `InvalidCursorError` and `IdempotencyKeyReusedError` are `UnprocessableError`s, `InvalidTransitionError` a `ConflictError` and `OrderNotFoundError` a `NotFoundError`. A route that is given a failure raises it (`raise outcome.failure()`), and the handlers choose the status, so a route never maps a failure to a response. `RatesUnavailableError` is an `UnavailableError` (503) whose `detail` says only that the rates are unavailable, since its message may name the API's address: an exception whose message is not safe for the caller overrides `detail`. A failure answered with a status of 500 or more is logged with its type and its cause's, never with a message.

Describe a route's failures in its `responses` with `problem_docs("No such order")` from `app/core/problems.py`, so that the OpenAPI document shows the problem schema, as `application/problem+json` (FastAPI also lists it as `application/json`). A route with path, query or body parameters lists its 422 this way too, with `problem_docs("The request is not valid")`, or FastAPI documents its own `HTTPValidationError`, which the API never answers. `ERROR01` fails a module that uses `HTTPException`, which would set an error shape of its own.

## Fuzzing the API

`tests/modules/test_openapi_fuzz.py` reads `/openapi.json` and uses [Schemathesis](https://schemathesis.readthedocs.io/) to generate requests for every operation under `/v1`: requests the document allows, and requests that break it, such as a wrong type, a missing field, a value out of range or a cursor longer than the schema permits. It sends them to the ASGI app in the process, without starting an HTTP server, on a migrated PostgreSQL that testcontainers starts, as the other database tests do, so Docker must be running. The exchange-rates API is stubbed. One database serves every operation, so that what one request placed, the next reads. Each response is checked against:

- the document: the status is one the route lists, the headers and the body follow the schema, and the content type is the one listed;
- the service: no request, valid or not, makes it answer a 5xx or raise an exception, and data that breaks the document is refused;
- the [problem](#errors) shape: every failed response is an `application/problem+json` whose `status` is the response's status.

The document alone cannot say which currencies the service quotes, which promo codes it knows, or which orders and cursors exist, so almost every generated request would be refused at once. `tests/modules/fuzz_steering.py` places a few orders first, and then, for requests that follow the document, swaps in what the service knows: a quoted currency, a known promo code, the id of a placed order, the cursor after it, an `Idempotency-Key` from a few that are used again, and one order in five exactly as the first was placed, with the same key, so that the key answers the same order. Other orders keep their generated prices, quantities and number of lines, and list requests keep their generated limits. It also gives some skus text the document allows but code may mishandle, such as an emoji, a right-to-left override or quoted SQL. Requests that break the document are not touched: they must be refused.

Hypothesis uses deterministic generation (`derandomize=True`) with its example database disabled. `FUZZ_MAX_EXAMPLES` sets its fuzzing example budget for each operation: 50 by default when running `pytest` directly, or 500 with `make fuzz`, which CI runs. Schema examples, coverage cases and calls made while shrinking a failure are additional to this budget. The five-second Hypothesis deadline checks for slow examples after they finish; it is not a request timeout or a total runtime limit. Runtime depends on the schema, environment and any failures. For a deeper run, once in a while or before a release, raise the budget:

```sh
make fuzz FUZZ_MAX_EXAMPLES=5000
```

A failure prints the request that caused it as a `curl` command. Turn it into a test beside the others, fix the service or the document, and keep both. The check that valid data is accepted (`positive_data_acceptance`) is off: the document cannot say which cursors are cursors, and pydantic writes a `Decimal` as a number or a string that may be empty, which is wider than what the API takes, so a valid request is sometimes refused with a 422, which is documented. A new route under `/v1` is fuzzed as soon as it is in the document; a route that needs its own known values adds them in `fuzz_steering.py`. Authentication is not tested: the API has none.

## HTTP hardening

`create_app()` wraps the complete ASGI application in CORS and security headers, set up by `app/core/hardening.py`, outside the framework's error renderer. Allowed origins can read both normal responses and unhandled 500 responses. Preflights are answered at this outer boundary with security headers; they bypass the routes, request context, rate limiting, metrics and tracing. Requests that reach the framework carry its request id and access log as before. The policies are set by variables:

| Variable | Default | Sets |
| --- | --- | --- |
| `{{ cookiecutter.__env_prefix }}CORS_ALLOWED_ORIGINS` | none | the origins a browser page may call the API from, separated by commas |
| `{{ cookiecutter.__env_prefix }}CORS_ALLOWED_METHODS` | `GET,POST,PUT,PATCH,DELETE` | the methods a preflight allows |
| `{{ cookiecutter.__env_prefix }}CORS_ALLOWED_HEADERS` | `Authorization,Content-Type,X-Request-ID` | the request headers a preflight allows |
| `{{ cookiecutter.__env_prefix }}CORS_EXPOSE_HEADERS` | `X-Request-ID,Retry-After` | the response headers a page may read, beyond the safelisted ones |
| `{{ cookiecutter.__env_prefix }}CORS_ALLOW_CREDENTIALS` | `false` | cookies and authorization on cross-origin calls |
| `{{ cookiecutter.__env_prefix }}CORS_MAX_AGE` | 600 | seconds a browser may keep the answer to a preflight |
| `{{ cookiecutter.__env_prefix }}HSTS_ENABLED` | `true` | `Strict-Transport-Security` on or off: off for a service that is never served over HTTPS |
| `{{ cookiecutter.__env_prefix }}HSTS_MAX_AGE` | 31536000 | seconds a browser keeps to HTTPS, a year; `0` makes browsers forget a header they kept |

**CORS** is off until `CORS_ALLOWED_ORIGINS` lists an origin, such as `https://app.example.com,https://admin.example.com` (a scheme, a lowercase host and maybe a port other than the scheme's default, as a browser sends it: no path, no trailing slash, no user, no uppercase, no `:443` and no wildcard such as `https://*.example.com`, which never match, so the settings refuse them). Until then the middleware is not added: a response carries no CORS headers, so a browser refuses a page of another origin, and a preflight (`OPTIONS`) is answered like any other `OPTIONS` request, with a 405 problem. A listed origin gets `Access-Control-Allow-Origin` with its own value, a preflight of an origin that is not listed gets a 400, and a response to another origin carries no permission. `*` lets every origin call a public API, but never with credentials: `CORS_ALLOW_CREDENTIALS=true` with `*` fails at start, because any site could then act as a signed-in visitor. Credentials are off by default.

**Security headers** are on every response of the routes, errors and framework errors such as a 404 included, unless the response set the header itself:

| Header | Value |
| --- | --- |
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `DENY` |
| `Referrer-Policy` | `no-referrer` |
| `Content-Security-Policy` | `default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`: a JSON API renders nothing, so it allows nothing |
| `Strict-Transport-Security` | `max-age=31536000`, when on |

Browsers ignore `Strict-Transport-Security` over plain HTTP, and the service is usually served over HTTPS by a proxy that ends TLS in front of it, so the header is on by default and sent whatever the scheme the service sees. Turn it off with `{{ cookiecutter.__env_prefix }}HSTS_ENABLED=false` for a service that is never served over HTTPS, since a browser that has seen the header refuses plain HTTP until it expires. The header has no `includeSubDomains` or `preload`: add them in `app/core/security_headers.py` once every subdomain is served over HTTPS.

The one caveat of the policy is the documentation: Swagger UI (`/docs`) and ReDoc (`/redoc`) load their scripts and styles from `cdn.jsdelivr.net`, fonts from Google Fonts, their favicon and logo from `fastapi.tiangolo.com` and `cdn.redoc.ly`, fetch the OpenAPI schema from the same origin, run blob workers and start with an inline script, so `default-src 'none'` would leave them blank. Those pages, and the OAuth redirect page, have a policy of their own, `DOCS_POLICY`, which allows exactly that and nothing else (still no framing, no base and no form to another origin); `/openapi.json` and every other path keep the strict one. Set `docs_url=None`, `redoc_url=None` and `swagger_ui_oauth2_redirect_url=None` in the `super().__init__()` call of `HardenedApplication` in `app/core/hardening.py` if you serve no documentation, and no path gets the relaxed policy. The generic 500 of an unhandled exception carries the security headers and configured CORS permissions, but has no request id (see [Errors](#errors)).

## Rate limiting

`create_app()` can limit how many requests each client makes, with a fixed window: a client gets `{{ cookiecutter.__env_prefix }}RATE_LIMIT_REQUESTS` requests in each window of `{{ cookiecutter.__env_prefix }}RATE_LIMIT_WINDOW` seconds, counted from its first request, and the next one is refused until the window ends, provided its count remains in the store (see **Memory** below). It is **off by default** (`{{ cookiecutter.__env_prefix }}RATE_LIMIT_ENABLED=false`). Before enabling it behind a proxy, configure client identification as described in **Who the client is** below.

| Variable | Default | Sets |
| --- | --- | --- |
| `{{ cookiecutter.__env_prefix }}RATE_LIMIT_ENABLED` | `false` | rate limiting on or off |
| `{{ cookiecutter.__env_prefix }}RATE_LIMIT_REQUESTS` | 100 | requests a client may make in one window |
| `{{ cookiecutter.__env_prefix }}RATE_LIMIT_WINDOW` | 60 | the length of the window, in seconds |
| `{{ cookiecutter.__env_prefix }}RATE_LIMIT_PROXY_HEADER` | none | the header a proxy you trust sets to the client's address, such as `X-Forwarded-For` or `X-Real-IP`; none means the client address the server reports (see below) |
| `{{ cookiecutter.__env_prefix }}RATE_LIMIT_MAX_CLIENTS` | 10000 | clients whose counts are kept at once: the bound on the memory of the limiter |

A request over the limit is answered with a 429 [problem](#errors) and a `Retry-After` header of the whole seconds until the window ends, so a client that waits that long is served again:

```http
HTTP/1.1 429 Too Many Requests
content-type: application/problem+json
retry-after: 42

{"type":"about:blank","title":"Too Many Requests","status":429,"detail":"Too many requests: try again later."}
```

The routes under `/health` are never limited or counted, since a platform probes them from one address and a limit would restart or unroute a healthy service. A refused request goes through the request context, so it has a request id and an access record (with no route, since none was matched), and through the CORS and security headers, so a browser page can read the 429; `Retry-After` is in the default `CORS_EXPOSE_HEADERS`, so the page can read the wait too.

**Who the client is.** By default it is the client address the server reports, which is usually the address of the connection, so behind a proxy the proxy's. Uvicorn makes an exception: by default (`--proxy-headers` on, `--forwarded-allow-ips` set to `127.0.0.1`), `make run` and the image included, it trusts `X-Forwarded-For` on connections from loopback and reports the address in that header instead. So behind a reverse proxy on the same host the limiter sees the forwarded address even without `RATE_LIMIT_PROXY_HEADER`, and a proxy that passes the caller's header through without overwriting it, or appending the address it saw, lets any caller choose its own key. Set uvicorn's `--forwarded-allow-ips` (or `FORWARDED_ALLOW_IPS`) to the addresses of your proxies only, or `--no-proxy-headers` to turn this off, and make the proxy overwrite the header or append the address it saw. Set `RATE_LIMIT_PROXY_HEADER` to the header your proxy sets, and only when it sets it: a proxy that does not overwrite or append to the header lets any caller choose its own address, and so its own limit. The last address of the header's list is the one used, its last line if the header comes more than once, since a proxy appends the address it saw to what the caller sent and the earlier ones are the caller's claims. The header must hold bare addresses, with no ports: configure the proxy to send them (some gateways write `203.0.113.7:51234`). If the last entry is missing or is not a bare address, the limiter falls back to the client address the server reports. If that is the proxy's address, all clients then share one limit. A client is its exact address, IPv4 or IPv6; an IPv4 address mapped into IPv6 is the same client as the IPv4 address.

**What it does not do.** The counts live in the memory of one process: with several workers or instances, each one has its own, and a client may make that limit's requests to each of them. A limit that holds across instances needs a shared store such as Redis, which this template does not include; the pure logic in `app/core/limiter.py` decides from the counts it is given, so a store of your own can replace `WindowStore` without changing it. The counts are lost when the process restarts. While a client's count remains in the store, a fixed window lets it use its limit twice around the end of a window, so at most twice the limit in any window of that length. There are no limits per user or per route, and no authentication: it limits by address only.

**Memory.** `WindowStore` keeps one count and one end time per client, and at most `RATE_LIMIT_MAX_CLIENTS` of them (about a few hundred bytes each, so the default is a few megabytes at most), however many addresses ask. Windows that have ended are dropped as requests come. When the store is full and a new client arrives, the window that started first is dropped to make room: it is the one closest to ending, so the client it forgets is the closest to a fresh window anyway, and a returning client whose window was dropped starts a fresh count immediately. Repeated evictions can therefore let a client exceed the limit within one window. Raise the setting with the number of distinct clients you expect in one window.

**In the code.** `app/core/limiter.py` is pure: `count_request` and `WindowStore` take the time as an argument and never read a clock, and `pick_client` names the client from the addresses it is given. `app/core/rate_limit.py` is the IO shell: an ASGI middleware that reads the monotonic clock, the connection and the header, answers the 429, and is added inside the request context by `configure_rate_limit`. Its tests move a `Clock` instead of waiting, and `tests/core/test_limiter_properties.py` checks with [hypothesis](https://hypothesis.readthedocs.io/) that the store stays within its bound and, with room for every client, no client is allowed more than the limit in a window. `DOMAIN01` keeps `domain.py` from importing the middleware.

## Health and shutdown

| Route | Answers | Use it as |
| --- | --- | --- |
| `GET /health/live` | 200 `{"status": "ok"}` while the process runs. It asks nothing of the database | the liveness probe: a platform restarts the service when it fails, and a database outage must not do that |
| `GET /health/ready` | 200 `{"status": "ok"}` when the database answers `SELECT 1` within `{{ cookiecutter.__env_prefix }}READY_TIMEOUT` seconds (2 by default), else a 503 problem | the readiness probe: a platform stops sending requests while it fails, and recovers when the database does |

When the application stops, its lifespan (`app/main.py`) closes what the service opened, in this order: the client of the exchange-rates API (`close_exchange_rates`), the pooled database connections (`dispose_engine`), the metrics provider when enabled (with a five-second SDK timeout), then the logs. A client added in `app/services/` gets a `close_...` function in the same way, and a line in the lifespan.

Readiness has at most one database probe in flight. If it times out, the response does not wait for the driver's cancellation cleanup, and further probes answer 503 until that cleanup finishes. Shutdown finishes any pending probe before closing the clients and pool.

The connections to PostgreSQL are bounded, so that a slow or absent database fails requests rather than hanging them. They are set by variables, with these defaults:

| Variable | Default | Sets |
| --- | --- | --- |
| `{{ cookiecutter.__env_prefix }}DATABASE_POOL_SIZE` | 5 | connections kept open |
| `{{ cookiecutter.__env_prefix }}DATABASE_MAX_OVERFLOW` | 10 | extra connections opened under load, closed when idle |
| `{{ cookiecutter.__env_prefix }}DATABASE_POOL_TIMEOUT` | 10 | seconds a request waits for a free connection |
| `{{ cookiecutter.__env_prefix }}DATABASE_POOL_RECYCLE` | 1800 | seconds after which a connection is replaced, before a firewall or the server drops it silently |
| `{{ cookiecutter.__env_prefix }}DATABASE_CONNECT_TIMEOUT` | 5 | seconds to open a connection |
| `{{ cookiecutter.__env_prefix }}DATABASE_STATEMENT_TIMEOUT` | 30 | seconds PostgreSQL lets a statement run before it cancels it, added to any `options` of the URL, such as a `search_path` |

Connections are also checked before use (`pool_pre_ping`). The limits belong to the engine of the service: the synchronous engine of Alembic and the tests' setup code does not add a statement timeout, so that a slow migration is not cancelled by the service's limit. Keep the total of `POOL_SIZE` and `MAX_OVERFLOW`, times the number of processes, under the server's `max_connections`.

## Secrets

A setting that holds a credential is a pydantic `SecretStr`, as `{{ cookiecutter.__env_prefix }}DATABASE_URL` (its password) is. `repr`, `str`, `model_dump()` and `model_dump_json()` of the settings show `**********` for it, so a settings object that is logged, or that reaches a problem response or a span, tells nothing. The service logs no settings at startup. Code that needs the value calls `get_secret_value()` where it uses it, and nowhere else: `app/db/engine.py` and `alembic/env.py` for the URL. Add a new credential as a `SecretStr` in `app/core/config.py` and follow the same rule. `tests/core/test_secrets.py` and `tests/core/test_secrets_output.py` check that no secret appears in the reprs, dumps, logs, problems or spans. Where the values come from (a secret manager, rotation) is left to the platform that runs the service; `.env` files stay out of the repository and of the image (see `.gitignore` and `.dockerignore`).

## Container image

`make image` builds the `Dockerfile` into an image named after the project. Its build copies uv from a dedicated stage, installs the locked dependencies without the dev group in a builder stage (`uv sync --locked`, cached by layer, so only a change of `uv.lock` or `pyproject.toml` reinstalls them), then copies the virtualenv, `app/`, `alembic/` and `alembic.ini` onto a clean `python:3.14-slim-trixie` runtime image. The service runs as the unprivileged user `app` (uid 10001), which owns nothing in `/app`. `.dockerignore` keeps `.git`, `.venv`, `.env`, the tests and the tool caches out of the build context.

```sh
make image
docker run --rm --stop-timeout 10 --publish 8000:8000 --env {{ cookiecutter.__env_prefix }}DATABASE_URL=postgresql+psycopg://user:password@host:5432/db {{ cookiecutter.project_slug }}
docker run --rm --env {{ cookiecutter.__env_prefix }}DATABASE_URL=... {{ cookiecutter.project_slug }} alembic upgrade head
```

The image logs JSON (`{{ cookiecutter.__env_prefix }}LOG_FORMAT=json`) and listens on port 8000. Its `HEALTHCHECK` asks `/health/live` every 30 seconds, with Python since the image has no `curl`: it checks the process, not the database, so a database outage does not restart the container; point a platform's readiness probe at `/health/ready`. `uvicorn` is the process that receives SIGTERM: it stops listening, waits up to 8 seconds for requests in flight, then runs the shutdown above. `docker stop` on an idle container exits with status 0. While a request is still draining, the healthcheck can fail during shutdown and the engine may kill the container after its stop timeout, giving exit status 137. Set the stop grace period to cover the slowest request and cleanup, and raise uvicorn's graceful timeout for requests longer than 8 seconds. Set the container's stop timeout explicitly with `docker run --stop-timeout 10` as above, or use `docker stop --timeout 10` for an existing container.

## Dependency security

`make audit` exports the locked dependencies of `uv.lock`, dev group included, and checks them with [pip-audit](https://github.com/pypa/pip-audit) against the Python Packaging Advisory Database. An export failure, a known vulnerability or a package it cannot check fails the target, and so the `audit` job of CI. The job runs on pushes to `main`, pull requests, merge groups and every Monday, because an advisory can appear after the lock was written. Upgrade a vulnerable package with `uv lock --upgrade-package <name>` once a fixed release is available. To accept one that has no fix yet, add `--ignore-vuln <id>` to the `audit` target in the `Makefile`, with a comment that names the reason. The version of pip-audit is `PIP_AUDIT_VERSION` in the `Makefile`.

`.github/dependabot.yml` configures [Dependabot](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference) to check weekly for version updates, grouping eligible updates into one pull request for the uv dependencies and one for the GitHub Actions in `.github/workflows/`. A release younger than 7 days is not proposed; security updates ignore that wait and are not covered by these version-update groups. Nothing merges by itself: CI and a reviewer judge each pull request. Dependabot does not update the `PIP_AUDIT_VERSION` of the `Makefile`, the `rev` of the hooks in `.pre-commit-config.yaml` (run `uv run pre-commit autoupdate`), nor the base images of the `Dockerfile`.

The `gitleaks` hook of pre-commit scans staged changes for secrets locally, with no service. It runs only where the hooks are installed and enabled. Also enable [secret scanning](https://docs.github.com/en/code-security/concepts/secret-security/secret-scanning) and [push protection](https://docs.github.com/en/code-security/concepts/secret-security/push-protection) in GitHub's repository security settings where available, to detect exposed credentials in the repository and block pushes containing supported secret patterns.

## june rules

`.june/rules` enforces the layout, imports, the isolation of modules and domain purity. Each rule has examples in `rule-tests/`, and its message says how to fix a finding.

| Rule | Enforces |
| --- | --- |
| `LAYOUT01` | `app/` holds its entry points, `hub.py`, `core/`, `db/` and `modules/`, and allows the reference's other app-level files and packages, such as `services/` for external-service clients |
| `LAYOUT02`, `LAYOUT03` | business and generic modules have routes, schemas, handlers and mirrored tests; both service spellings are allowed, and `domain.py`, `repository.py` and `dependencies.py` are optional |
| `LAYOUT05`, `LAYOUT06` | `tests/` mirrors `app/` |
| `LAYOUT07` | `app/db/` holds the declarative base and the engine |
| `DOMAIN01` | `domain.py` keeps IO at the boundary; the forbidden imports are defined in [the rule](.june/rules/DOMAIN01.yml) |
| `DOMAIN02` | `domain.py` does not import an IO library: sqlalchemy, alembic, psycopg, httpx, requests, aiohttp, fastapi, starlette, loguru, logging, opentelemetry, pydantic_settings, subprocess or socket |
| `DOMAIN03` | `domain.py` does not read the clock, randomness or the environment: `datetime.now()`, `time.time()`, `random.choice()`, `uuid.uuid4()`, `os.environ` and the like, also when imported by name or passed by reference |
| `LAYER01`, `LAYER10`, `LAYER11`, `LAYER12`, `LAYER13` | shared and infrastructure packages (`core`, `db`, `utils`, `extensions`, `services`) do not import business modules or app entry points |
| `ERROR01` | a module does not use `HTTPException`: it raises the exceptions of `app/core/exceptions.py`, which `app/core/exception_handlers.py` answers as problems |
| `MODULE01` | a module in `app/modules/` does not import another module, including its package or a type annotation: only `app/hub.py` connects them (`app/routes.py`, `app/main.py`, `tests/` and `alembic/` may import any module); react to its events with a function in your `handlers.py` instead |
| `CYCLE01`, `CYCLE02` | dependency cycles between business modules and between generic modules are rejected using a module graph for each layout; cycles between files inside one module are allowed |

The `DOMAIN` rules judge each `domain.py` in `app/modules/` and `app/`. `DOMAIN03` matches the usual spellings, so it does not follow an alias such as `import time as t`.

Cycles are checked separately within top-level modules and business modules.
A cycle between the two groups is not detected yet.

june judges only what a change adds, so the rules fail new violations and never ask for a cleanup of old code.
