# My Service

A FastAPI service.

A FastAPI service on Python 3.14, held to a strict standard by ruff, mypy, wemake-python-styleguide and june. Failures are values: the pure rules in `domain.py` return `Result` from [returns](https://github.com/dry-python/returns), and IO stays in the repository, the service and the clients in `app/services/`. Modules never import each other: they talk through events on an asynchronous message hub, logs go through [loguru](https://github.com/Delgan/loguru) as text or JSON, with request and trace ids, traces and request metrics through OpenTelemetry, the database is PostgreSQL, set up with SQLAlchemy and Alembic, API errors follow the [shared error handling](#errors), and a `Dockerfile` builds the image the service runs in.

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
| `make run` | `uvicorn` with reload and without its own access log, which the app's access record replaces |
| `make image` | `docker build`: the container image of the service, described in [Container image](#container-image) |
| `make june-verify` | `june verify`: every rule in `.june/rules` against its examples |
| `make june` | `june verify`, then judges this branch against the default branch |
| `make format` | `ruff format` and `ruff check --fix` |

CI (`.github/workflows/ci.yml`) runs lint, typecheck and test on pushes to `main`, pull requests and merge groups, builds the image, and runs june on pull requests and merge groups.

## Layout

```text
app/
├── main.py                  # create_app() and the ASGI app
├── routes.py                # registers every router
├── hub.py                   # MessageHub: awaits each event's handlers
├── core/                    # shared: settings, logs, request ids and access log, metrics, traces, CORS, security headers, events, base schemas, problem details and their handlers, health routes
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
| `POST /orders` with `{"items": [{"sku": "book", "unit_price": "19.99", "quantity": 2}], "customer_currency": "EUR", "promo_code": "WELCOME10"}` | Places the order (HTTP 201), priced in dollars with its discount and tax, with the total converted at the exchange rate of the moment. An unknown promo code or currency is HTTP 422, and a rates API that stays unreachable, after the retries described in [Pure logic and IO](#pure-logic-and-io), is HTTP 503, both as [problems](#errors) |
| `GET /orders/{id}` | Answers the order as it was placed: the rate is stored with it, so reading never calls the rates API. HTTP 404, as a problem, for an unknown id |
| `PUT /orders/{id}/status` with `{"status": "paid"}` | Moves the order to `new`, `paid`, `shipped` or `cancelled` if the state machine allows (HTTP 409, as a problem, if not) |

`domain.py` holds the rules: `price` takes the promo code's share off the subtotal, then charges 8% tax on the rest, rounding to cents with halves up, and `next_status` allows new to paid or cancelled and paid to shipped or cancelled, so nothing leaves shipped or cancelled and nothing goes back to new. Amounts are rounded to two decimals in every currency, so a currency without minor units, such as JPY, still shows cents. `service.py` gets the rate from `app/services/rates.py`, calls the domain, stores the order through `repository.py` and publishes `OrderCreated` or `OrderStatusChanged`. The orders API has no authentication or ownership checks, so any caller can read and change any order: a real service must add access control before it serves real customers. The only sample promo code is `WELCOME10`, matched exactly, and currency codes must be three uppercase letters. Amounts are `Decimal`, and the API writes them as strings; the API's `items` are the `lines` of the Python code, because wemake-python-styleguide forbids the name `items`.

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

A rule that needs the time takes it as an argument, such as `now: datetime`: the service reads the clock and the domain function compares. `OrderService.create` shows the shape: it calls `domain.price(...)`, asks the rates client for the rate, stores the order through the repository and publishes an event once the transaction is committed. A module that stores nothing needs no `repository.py`. A failure the domain returns (an unknown promo code) is a `Result` value; a failure of IO (the rates API is down) is an exception. See [Errors](#errors) for HTTP handling.

Clients of external services, such as a mailer or an object store, do not live in modules, and a module has no `clients.py`: each client is a file in the root `app/services/`, and a module's service receives the client it needs. `app/services/rates.py` is the example: `ExchangeRates`, on [httpx](https://www.python-httpx.org/), asks the Frankfurter API for the price of one dollar in a currency and raises `UnknownCurrencyError` or `RatesUnavailableError`. Its tests build it on `httpx.MockTransport`, so no test reaches the network, and wait for nothing: the client takes the `sleep` it pauses with.

A client of an external service sets explicit timeouts and asks again when a failure may pass. `ExchangeRates` uses `MY_SERVICE_RATES_CONNECT_TIMEOUT` (default 2 seconds) to open a connection, and `MY_SERVICE_RATES_TIMEOUT` (default 5) to write, read and wait for a free connection, in each attempt. A network failure, a timeout or a 5xx answer is retried, with [tenacity](https://tenacity.readthedocs.io/), up to `MY_SERVICE_RATES_ATTEMPTS` requests in all (default 3), after an exponential delay that starts at `MY_SERVICE_RATES_BACKOFF` seconds (default 0.2) and doubles each time, with independently sampled jitter of up to the configured initial delay added to each pause, so that clients that failed together do not return together. No pause is longer than 5 seconds (`MAX_BACKOFF` in `app/services/retry.py`). A 4xx answer is never retried, nor is an answer that is not a rate: asking again would not change it. A 404 is `UnknownCurrencyError`, and any other failure that is final, or that stays after the last attempt, is `RatesUnavailableError`, an `UnavailableError` that the handlers answer as a 503 problem, with a `detail` that says nothing of the API. Each retry is logged as a warning with its attempt, its pause and the type of the failure, never its message. These are phase and network-inactivity limits, not an overall deadline: an upstream that keeps sending chunks within the read timeout can keep an attempt running indefinitely. Attempts and backoff therefore do not bound the total response time. A new client takes its policy from `retry.retrying(...)`. Configure the base URL with `MY_SERVICE_RATES_URL`. `LAYOUT01` allows `app/services/`, `LAYOUT02` rejects a `clients.py` in a module, `LAYER13` keeps `app/services/` from importing modules, and `DOMAIN01` keeps `domain.py` from importing it.

`make mutate` runs [mutmut](https://github.com/boxed/mutmut) on the `domain.py` files only. It changes the functions one small step at a time (`not` is dropped, a string changes) and selects the tests that exercise each mutated function from `tests/`, skipping the tests marked `docker`, which need Docker. A change that no test notices *survived*, and the target lists the results. Show one with `uv run --locked mutmut show <name>`, then add the test that fails when that change is made. `pyproject.toml` sets this up under `[tool.mutmut]`, and `uv run --locked mutmut run "app.modules.orders.domain.*"` limits a run to one module.

## Services and events

A service is a frozen dataclass, `@dataclass(frozen=True, eq=False, slots=True)`, built with what it needs and holding no request state. `OrderService` gets its repository, the rates client and `publish`, the coroutine function that announces an event, and `get_service` in `dependencies.py` builds it with `MessageHub.publish`. Services and routes are `async`, because `publish` is: a service awaits `self.publish(event)` after it has committed.

When a service creates something other modules care about, it publishes an event: a frozen dataclass that subclasses `app.core.events.Event` and lives in the module's `models.py`. `app/hub.py` lists which handler functions, from the `handlers.py` of any module, react to each event type. A service never imports another module, and does not import the hub, which would make an import cycle. Handlers are coroutine functions: the hub awaits them one after another in registry order, in the request that published the event. If a handler raises an exception, the hub logs it with the handler and event and continues with the next handler, so a committed order still receives a successful response. There is no task queue, so nothing is delivered after the response.

To react to an event from another module, write an `async` function in your `handlers.py` and add it to `MessageHub.handlers`. A handler never imports the event's module, not even to annotate its parameter: it types the event with a `Protocol` of the fields it reads, as `OrderCreatedFields` does in `app/modules/notifications/models.py`. The notification handlers log the messages their pure domain functions format.

## Logs and traces

`create_app()` sends every log record, including uvicorn's, through loguru to stderr, filtered by `MY_SERVICE_LOG_LEVEL`. Log with `from loguru import logger`. Records are queued (`enqueue=True`) and written by another thread, so logging does not block async code. When the app stops, its lifespan writes out the queue and logs directly from then on, because uvicorn ends the process with SIGTERM right after shutdown, which would otherwise lose the last queued records.

`MY_SERVICE_LOG_FORMAT` chooses the layout: `text` (the default) is a readable line followed by a traceback when present, and `json` is one JSON object per line for production:

```json
{"service": "My Service", "environment": "production", "version": "1.4.0", "request_id": "5b1c0f0e6c3a4d9b8e2f7a1d4c6b9e30", "method": "GET", "route": "/orders/{order_id}", "status": 200, "duration_ms": 3.42, "trace_id": "0af7651916cd43dd8448eb211c80319c", "span_id": "b7ad6b7169203331", "timestamp": "2026-12-28T12:00:00.123+00:00", "level": "INFO", "message": "GET /orders/{order_id} 200", "logger": "app.core.middleware", "function": "log_access", "line": 117}
```

Both formats emit `service`, `environment` and `version` on every record. Text access records also emit `method`, `route`, `status` and `duration_ms` as named fields.

The JSON fields are:

| Field | Holds |
| --- | --- |
| `timestamp`, `level`, `message`, `logger`, `function`, `line` | on every JSON record; the timestamp is UTC. Extra fields from `logger.bind(...)` join the record, but never replace these. Text uses a local timestamp and shows the level, logger, function and line before the message |
| `service`, `environment`, `version` | on every record, from `MY_SERVICE_APP_NAME`, `MY_SERVICE_ENVIRONMENT` (default `development`) and `MY_SERVICE_APP_VERSION`: set the version when you deploy, for example to the commit |
| `request_id` | on records logged inside the request middleware's context, including the hub's handlers, access record and middleware's exception record |
| `trace_id`, `span_id` | on every record logged inside an OpenTelemetry span, as hexadecimal |
| `exception` | the traceback, with no variable values, when the record has an exception |

`RequestContextMiddleware` (`app/core/middleware.py`) takes the `X-Request-ID` of the request, or makes one, and binds it to records inside its context with `logger.contextualize`. Responses sent through the middleware carry the `X-Request-ID` header. A value that is not 1 to 128 letters, digits, dots, dashes or underscores is replaced, so a caller cannot forge log lines. A crash is logged by the middleware with its traceback and request id, then re-raised. The framework renders HTTP 500: a generic problem (see [Errors](#errors)), or its debug traceback when `MY_SERVICE_DEBUG=true`. Those framework error responses bypass the middleware's response wrapper and carry no request-id header. If a streaming response has already started, its existing status and header remain. The middleware's exception record still carries the request id in both cases.

The same middleware logs one access record per request: `method`, the route template (`/orders/{order_id}`, never the raw path), `status` and `duration_ms`. A crash before response start is logged with status 500; a crash after response start keeps the status already sent. A path that matches no route has `"route": null`. Request and response bodies, headers, query strings and raw paths are never logged, and tracebacks never show variable values (`diagnose=False`). SQLAlchemy statement errors show only their exception type and stack locations in both formats, omitting messages and chains because PostgreSQL diagnostics can contain request values. Both database engines also hide bound SQL parameters. Uvicorn's own access log is off, so a request is not logged twice: `make run` passes `--no-access-log`, and `configure_logging` silences the `uvicorn.access` logger even when the server starts without that flag.

Set `MY_SERVICE_OTEL_ENABLED=true` to trace every request with OpenTelemetry and export the spans over OTLP/HTTP to `MY_SERVICE_OTEL_ENDPOINT` (default `http://localhost:4318/v1/traces`). Telemetry is configured last in `create_app()`, so its span is open around the middleware and the access record carries the trace ids. Crashes propagate through the instrumentation, which records the exception event and error status on the server span. Shipping logs to a collector is left to the platform that runs the service, which reads stderr.

The tests that read the logs ask for the `json_logs` fixture (`tests/logs.py`), which makes the apps of the test log JSON, and build the app inside the test body.

### Metrics

With the same `MY_SERVICE_OTEL_ENABLED=true`, `app/core/metrics.py` measures every HTTP request and exports the metrics over OTLP/HTTP to `MY_SERVICE_OTEL_METRICS_ENDPOINT` (default `http://localhost:4318/v1/metrics`), once a minute and when the application shuts down (`OTEL_METRIC_EXPORT_INTERVAL`, in milliseconds, changes the minute). As with traces, the `MeterProvider` belongs to the application and is never made global, so each app measures on its own. See [Health and shutdown](#health-and-shutdown) for provider cleanup. The metrics are the three of RED:

| Metric | Is | Use it for |
| --- | --- | --- |
| `http.server.requests` | a counter of requests, in `{request}` | the rate of requests, and the errors: those with a `http.response.status_code` of 500 or more, over all of them |
| `http.server.request.duration` | a histogram of seconds, with the buckets OpenTelemetry advises for requests (5 ms to 10 s) | the duration: its percentiles, and its count, which is the same as the counter's |

Both carry three labels: `http.request.method`, `http.route` and `http.response.status_code`. The route is the template of the path, such as `/orders/{order_id}`, never the raw path, so what callers put in a path, ids and queries included, cannot make a new series; a path that matches no route has no `http.route`, so unmatched paths share a series for each method and status, and a method that is not a standard one is `_OTHER`. A crash before the response starts counts as a 500. The metrics carry the service name, as the spans do. The middleware is added before telemetry, inside the span of the request, and `app/core/metrics.py` is on the list of files `DOMAIN01` keeps `domain.py` from importing.

## Database

`app/db/` holds the SQLAlchemy setup: `Base` (the declarative base, with named constraints), `TimestampMixin`, and `engine.py` with the async engine and `get_session`, a FastAPI dependency (`SessionDep`) giving each request its own `AsyncSession`. `probe.py` holds the bounded database readiness query. Pass that session to the repositories that need it, and commit in the code that owns the transaction: `OrderService` commits before it publishes. `create_db_engine` is the synchronous engine, for Alembic and the tests' setup code, and the application closes the connections when it shuts down. The pool and the timeouts of the async engine are described in [Health and shutdown](#health-and-shutdown). The URL is `MY_SERVICE_DATABASE_URL`, and it defaults to the PostgreSQL that `docker-compose.yml` starts (driver `psycopg`). The database tests need no setup: they start their own PostgreSQL container (the fixtures are in `tests/postgres.py`), so Docker must be running, and the GitHub Actions runners have it. Each test gets a copy of a migrated database, and each module of such tests sets `pytestmark = pytest.mark.docker`. The async tests are marked `@pytest.mark.anyio`.

Alembic reads `Base.metadata` and the same URL. Define a model in a module's `orm.py` and import it from code the module's routes reach, so that importing `app.routes` registers it, then run `make migration m="add notes"`, review the new file in `alembic/versions/`, and `make migrate`. A test fails when the models differ from the migrations.

## Errors

With `MY_SERVICE_DEBUG=false` (the default), the handlers in `app/core/exception_handlers.py` answer failures as `application/problem+json`, the problem details of [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457), so no module invents an error shape. See [Logs and traces](#logs-and-traces) for debug tracebacks and failures after a streaming response has started.

```json
{"type": "about:blank", "title": "Conflict", "status": 409, "detail": "An order cannot go from shipped to new"}
```

`type` is `about:blank`, so the `title` is the name of the status, and `detail` says what went wrong in this request. The answers:

| Failure | Status | `detail` |
| --- | --- | --- |
| An exception that subclasses `NotFoundError`, `ConflictError` or `UnprocessableError` from `app/core/exceptions.py` (also `BadGatewayError` and `UnavailableError`) | 404, 409, 422 (502, 503) | the message of the exception |
| A request that fails validation: its body, query, path or headers | 422 | `The request is not valid.`, with `errors`: a `loc`, `msg` and `type` for each field, and nothing of its input |
| An error of the framework, such as an unknown path or a wrong method | its own, such as 404 or 405, with its headers | none |
| Any other exception | 500 | `The service failed to handle the request.`: no exception name, message or traceback. The middleware logged the exception with its request id |

The domain returns its failures as values, and its exceptions subclass those of the core: `UnknownPromoCodeError` is an `UnprocessableError`, `InvalidTransitionError` a `ConflictError` and `OrderNotFoundError` a `NotFoundError`. A route that is given a failure raises it (`raise outcome.failure()`), and the handlers choose the status, so a route never maps a failure to a response. `RatesUnavailableError` is an `UnavailableError` (503) whose `detail` says only that the rates are unavailable, since its message may name the API's address: an exception whose message is not safe for the caller overrides `detail`. A failure answered with a status of 500 or more is logged with its type and its cause's, never with a message.

Describe a route's failures in its `responses` with `problem_docs("No such order")` from `app/core/problems.py`, so that the OpenAPI document shows the problem schema, as `application/problem+json` (FastAPI also lists it as `application/json`). A route with path, query or body parameters lists its 422 this way too, with `problem_docs("The request is not valid")`, or FastAPI documents its own `HTTPValidationError`, which the API never answers. `ERROR01` fails a module that uses `HTTPException`, which would set an error shape of its own.

## HTTP hardening

`create_app()` wraps the complete ASGI application in CORS and security headers, set up by `app/core/hardening.py`, outside the framework's error renderer. Allowed origins can read both normal responses and unhandled 500 responses. Preflights are answered at this outer boundary with security headers; they bypass the routes, request context, metrics and tracing. Requests that reach the framework carry its request id and access log as before. The policies are set by variables:

| Variable | Default | Sets |
| --- | --- | --- |
| `MY_SERVICE_CORS_ALLOWED_ORIGINS` | none | the origins a browser page may call the API from, separated by commas |
| `MY_SERVICE_CORS_ALLOWED_METHODS` | `GET,POST,PUT,PATCH,DELETE` | the methods a preflight allows |
| `MY_SERVICE_CORS_ALLOWED_HEADERS` | `Authorization,Content-Type,X-Request-ID` | the request headers a preflight allows |
| `MY_SERVICE_CORS_EXPOSE_HEADERS` | `X-Request-ID` | the response headers a page may read, beyond the safelisted ones |
| `MY_SERVICE_CORS_ALLOW_CREDENTIALS` | `false` | cookies and authorization on cross-origin calls |
| `MY_SERVICE_CORS_MAX_AGE` | 600 | seconds a browser may keep the answer to a preflight |
| `MY_SERVICE_HSTS_ENABLED` | unset | `Strict-Transport-Security` on or off; unset, it is on unless `MY_SERVICE_ENVIRONMENT` is `development`, `local` or `test` |
| `MY_SERVICE_HSTS_MAX_AGE` | 31536000 | seconds a browser keeps to HTTPS, a year |

**CORS** is off until `CORS_ALLOWED_ORIGINS` lists an origin, such as `https://app.example.com,https://admin.example.com` (a scheme, a host and maybe a port: no path and no trailing slash, which a browser never sends, so the settings refuse them). Until then the middleware is not added: a response carries no CORS headers, so a browser refuses a page of another origin, and a preflight (`OPTIONS`) is answered like any other `OPTIONS` request, with a 405 problem. A listed origin gets `Access-Control-Allow-Origin` with its own value, a preflight of an origin that is not listed gets a 400, and a response to another origin carries no permission. `*` lets every origin call a public API, but never with credentials: `CORS_ALLOW_CREDENTIALS=true` with `*` fails at start, because any site could then act as a signed-in visitor. Credentials are off by default.

**Security headers** are on every response of the routes, errors and framework errors such as a 404 included, unless the response set the header itself:

| Header | Value |
| --- | --- |
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `DENY` |
| `Referrer-Policy` | `no-referrer` |
| `Content-Security-Policy` | `default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`: a JSON API renders nothing, so it allows nothing |
| `Strict-Transport-Security` | `max-age=31536000`, when on |

Browsers ignore `Strict-Transport-Security` over plain HTTP, and the service is usually served over HTTPS by a proxy that ends TLS in front of it, so the header is sent whatever the scheme the service sees, and on by default outside the local environments. Turn it off with `MY_SERVICE_HSTS_ENABLED=false` for a service that is never served over HTTPS, since a browser that has seen the header refuses plain HTTP until it expires. The header has no `includeSubDomains` or `preload`: add them in `app/core/security_headers.py` once every subdomain is served over HTTPS.

The one caveat of the policy is the documentation: Swagger UI (`/docs`) and ReDoc (`/redoc`) load their scripts and styles from `cdn.jsdelivr.net`, fonts from Google Fonts, fetch the OpenAPI schema from the same origin, run blob workers and start with an inline script, so `default-src 'none'` would leave them blank. Those pages, and the OAuth redirect page, have a policy of their own, `DOCS_POLICY`, which allows exactly that and nothing else (still no framing, no base and no form to another origin); `/openapi.json` and every other path keep the strict one. Set `docs_url=None`, `redoc_url=None` and `swagger_ui_oauth2_redirect_url=None` in `Application.__init__()` in `app/main.py` if you serve no documentation, and no path gets the relaxed policy. The generic 500 of an unhandled exception carries the security headers and configured CORS permissions, but has no request id (see [Errors](#errors)).

## Health and shutdown

| Route | Answers | Use it as |
| --- | --- | --- |
| `GET /health/live` | 200 `{"status": "ok"}` while the process runs. It asks nothing of the database | the liveness probe: a platform restarts the service when it fails, and a database outage must not do that |
| `GET /health/ready` | 200 `{"status": "ok"}` when the database answers `SELECT 1` within `MY_SERVICE_READY_TIMEOUT` seconds (2 by default), else a 503 problem | the readiness probe: a platform stops sending requests while it fails, and recovers when the database does |

When the application stops, its lifespan (`app/main.py`) closes what the service opened, in this order: the client of the exchange-rates API (`close_exchange_rates`), the pooled database connections (`dispose_engine`), the metrics provider when enabled (with a five-second SDK timeout), then the logs. A client added in `app/services/` gets a `close_...` function in the same way, and a line in the lifespan.

Readiness has at most one database probe in flight. If it times out, the response does not wait for the driver's cancellation cleanup, and further probes answer 503 until that cleanup finishes. Shutdown finishes any pending probe before closing the clients and pool.

The connections to PostgreSQL are bounded, so that a slow or absent database fails requests rather than hanging them. They are set by variables, with these defaults:

| Variable | Default | Sets |
| --- | --- | --- |
| `MY_SERVICE_DATABASE_POOL_SIZE` | 5 | connections kept open |
| `MY_SERVICE_DATABASE_MAX_OVERFLOW` | 10 | extra connections opened under load, closed when idle |
| `MY_SERVICE_DATABASE_POOL_TIMEOUT` | 10 | seconds a request waits for a free connection |
| `MY_SERVICE_DATABASE_POOL_RECYCLE` | 1800 | seconds after which a connection is replaced, before a firewall or the server drops it silently |
| `MY_SERVICE_DATABASE_CONNECT_TIMEOUT` | 5 | seconds to open a connection |
| `MY_SERVICE_DATABASE_STATEMENT_TIMEOUT` | 30 | seconds PostgreSQL lets a statement run before it cancels it, added to any `options` of the URL, such as a `search_path` |

Connections are also checked before use (`pool_pre_ping`). The limits belong to the engine of the service: the synchronous engine of Alembic and the tests' setup code does not add a statement timeout, so that a slow migration is not cancelled by the service's limit. Keep the total of `POOL_SIZE` and `MAX_OVERFLOW`, times the number of processes, under the server's `max_connections`.

## Container image

`make image` builds the `Dockerfile` into an image named after the project. Its build copies uv from a dedicated stage, installs the locked dependencies without the dev group in a builder stage (`uv sync --locked`, cached by layer, so only a change of `uv.lock` or `pyproject.toml` reinstalls them), then copies the virtualenv, `app/`, `alembic/` and `alembic.ini` onto a clean `python:3.14-slim-trixie` runtime image. The service runs as the unprivileged user `app` (uid 10001), which owns nothing in `/app`. `.dockerignore` keeps `.git`, `.venv`, `.env`, the tests and the tool caches out of the build context.

```sh
make image
docker run --rm --stop-timeout 10 --publish 8000:8000 --env MY_SERVICE_DATABASE_URL=postgresql+psycopg://user:password@host:5432/db my-service
docker run --rm --env MY_SERVICE_DATABASE_URL=... my-service alembic upgrade head
```

The image logs JSON (`MY_SERVICE_LOG_FORMAT=json`) and listens on port 8000. Its `HEALTHCHECK` asks `/health/live` every 30 seconds, with Python since the image has no `curl`: it checks the process, not the database, so a database outage does not restart the container; point a platform's readiness probe at `/health/ready`. `uvicorn` is the process that receives SIGTERM: it stops listening, waits up to 8 seconds for requests in flight, then runs the shutdown above. `docker stop` on an idle container exits with status 0. While a request is still draining, the healthcheck can fail during shutdown and the engine may kill the container after its stop timeout, giving exit status 137. Set the stop grace period to cover the slowest request and cleanup, and raise uvicorn's graceful timeout for requests longer than 8 seconds. Set the container's stop timeout explicitly with `docker run --stop-timeout 10` as above, or use `docker stop --timeout 10` for an existing container.

## june rules

`.june/rules` enforces the layout, imports, the isolation of modules and domain purity. Each rule has examples in `rule-tests/`, and its message says how to fix a finding.

| Rule | Enforces |
| --- | --- |
| `LAYOUT01` | `app/` holds its entry points, `hub.py`, `core/`, `db/` and `modules/`, and allows the reference's other app-level files and packages, such as `services/` for external-service clients |
| `LAYOUT02`, `LAYOUT03` | business and generic modules have routes, schemas, handlers and mirrored tests; both service spellings are allowed, and `domain.py`, `repository.py` and `dependencies.py` are optional |
| `LAYOUT05`, `LAYOUT06` | `tests/` mirrors `app/` |
| `LAYOUT07` | `app/db/` holds the declarative base and the engine |
| `DOMAIN01` | `domain.py` does not import a repository, service, routes, handlers, dependencies, ORM model, `app/db/`, the clients in `app/services/`, the hub, the settings in `app/config.py` or `app/core/`, or the logging, metrics, tracing, middleware, CORS, security headers, problems, exception handlers and routes in `app/core/` or `app/extensions/`; `app/core/exceptions.py` holds no IO and is allowed |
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
