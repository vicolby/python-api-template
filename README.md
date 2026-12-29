# python-api-template

Strict Python template for the AI era: a [cookiecutter](https://github.com/cookiecutter/cookiecutter) template for a FastAPI service, where linters, a type checker and layout rules catch what an AI agent (or a person) gets wrong, and each failure says how to fix it.

```sh
uvx cookiecutter gh:vicolby/python-api-template
```

You get this project (tested against a real generation in CI):

<!-- generated-tree:start -->
```text
my-service/
├── .dockerignore  # keeps .git, .venv, .env and tests out of the image build
├── .flake8  # wemake-python-styleguide: every rule on
├── .github/
│   ├── dependabot.yml  # weekly, grouped updates of the uv lock and the GitHub Actions
│   └── workflows/
│       └── ci.yml  # lint, typecheck, test, dependency audit, image build; june on pull requests
├── .gitignore
├── .june/
│   └── rules/  # june structure, layering, module and cycle rules, with examples
├── .pre-commit-config.yaml  # ruff, wemake, mypy, gitleaks and june on commit
├── .python-version
├── Dockerfile  # multi-stage build with uv, non-root user, healthcheck
├── Makefile  # make check: lint, typecheck, test, june verify; make audit
├── README.md
├── alembic/  # database migrations
│   ├── env.py  # runs migrations against the service database
│   ├── script.py.mako  # template of each new migration
│   └── versions/
│       ├── .gitkeep
│       ├── 20261228_1927_86a0ff603a63_create_orders.py  # the orders table
│       └── 20261229_1121_72050ea0a2bb_create_order_idempotency_keys.py  # the idempotency keys of orders
├── alembic.ini
├── app/
│   ├── __init__.py
│   ├── core/  # shared code every module may use
│   │   ├── __init__.py
│   │   ├── config.py  # settings from the environment
│   │   ├── cors.py  # CORS, off until origins are listed
│   │   ├── events.py  # the base of every event, and how to publish one
│   │   ├── exception_handlers.py  # answers every failure as a problem
│   │   ├── exceptions.py  # failures with an HTTP status: not found, conflict, ...
│   │   ├── hardening.py  # adds CORS and security headers
│   │   ├── limiter.py  # pure fixed-window rate limiter, with its bounded store
│   │   ├── logs.py  # loguru setup: text or JSON, request and trace ids
│   │   ├── metrics.py  # request metrics (count, errors, duration), exported over OTLP
│   │   ├── middleware.py  # request ids and the access log
│   │   ├── problems.py  # problem details responses, RFC 9457
│   │   ├── rate_limit.py  # rate limiting middleware: 429 problems with Retry-After
│   │   ├── routes.py  # liveness and readiness
│   │   ├── schemas.py  # base pydantic schema, problem details
│   │   ├── security_headers.py  # nosniff, frame, referrer, CSP and HSTS headers
│   │   └── telemetry.py  # OpenTelemetry tracing, exported over OTLP, and the route template of a request
│   ├── db/  # SQLAlchemy setup
│   │   ├── __init__.py
│   │   ├── base.py  # declarative base
│   │   ├── engine.py  # async engine and the per-request session
│   │   ├── mixin.py  # shared columns, such as timestamps
│   │   └── probe.py  # bounded database readiness query
│   ├── hub.py  # message hub: passes each event to its handlers
│   ├── main.py  # create_app() and the ASGI app
│   ├── modules/  # one package per business module
│   │   ├── __init__.py
│   │   ├── notifications/  # logs messages from the hub's order events
│   │   │   ├── __init__.py
│   │   │   ├── domain.py  # pure rules: what a notification says
│   │   │   ├── handlers.py  # reactions to the orders events
│   │   │   ├── models.py  # protocols of the events it reads
│   │   │   ├── routes.py  # empty router: no HTTP endpoints
│   │   │   └── schemas.py  # no request or response schemas
│   │   └── orders/  # orders priced in USD, shown in the customer's currency
│   │       ├── __init__.py
│   │       ├── dependencies.py  # FastAPI Depends: builds the service
│   │       ├── domain.py  # pure rules: total, discount, tax, statuses, cursors and fingerprints
│   │       ├── exceptions.py  # the failures the domain returns
│   │       ├── handlers.py  # reacts to no event from other modules
│   │       ├── models.py  # order, status and the events it publishes
│   │       ├── orm.py  # the orders and idempotency keys tables
│   │       ├── repository.py  # orders and keys tables IO, given a session
│   │       ├── routes.py  # the orders HTTP endpoints
│   │       ├── schemas.py  # pydantic API schemas
│   │       └── service.py  # thin shell: fetch, call the domain, act
│   ├── routes.py  # registers every router: the API under /v1, health at /health
│   └── services/  # clients of external services
│       ├── __init__.py
│       ├── rates.py  # exchange-rates API client, on httpx, with timeouts and retries
│       └── retry.py  # when and how a client asks again, on tenacity
├── docker-compose.yml  # PostgreSQL for local development
├── pyproject.toml  # dependencies, ruff, mypy and pytest settings
├── tests/  # mirrors app/
│   ├── __init__.py
│   ├── conftest.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── browser.py  # what a browser sends: origins and preflights
│   │   ├── conftest.py
│   │   ├── docs_pages.py  # what the documentation pages load, read from their HTML
│   │   ├── limited.py  # an app behind the rate limiter, with a clock the test moves
│   │   ├── measured.py  # the app with its metrics read from memory
│   │   ├── page_routes.py  # a route that sets a security header itself
│   │   ├── probes.py  # the app with routes that log and fail
│   │   ├── problem_routes.py  # routes that fail as the modules do
│   │   ├── secrets.py  # secret values to look for in what the service shows
│   │   ├── test_access_log.py
│   │   ├── test_config.py
│   │   ├── test_cors.py  # off by default, preflights, listed origins
│   │   ├── test_cors_errors.py  # errors, outages and preflights keep the policies
│   │   ├── test_cors_settings.py  # origins, credentials and comma lists
│   │   ├── test_events.py
│   │   ├── test_exception_handlers.py
│   │   ├── test_hsts.py  # on by default, its age, and off
│   │   ├── test_limiter.py  # counts, windows, bound and eviction of the store
│   │   ├── test_limiter_clients.py  # addresses, IPv4-mapped IPv6 and proxy headers
│   │   ├── test_limiter_properties.py  # hypothesis: bounded memory, never over the limit
│   │   ├── test_logs.py
│   │   ├── test_logs_context.py
│   │   ├── test_logs_delivery.py
│   │   ├── test_logs_json.py
│   │   ├── test_logs_text.py
│   │   ├── test_metrics.py
│   │   ├── test_metrics_labels.py  # route templates, never raw paths
│   │   ├── test_metrics_shutdown.py  # pending metrics export on shutdown
│   │   ├── test_middleware.py
│   │   ├── test_rate_limit.py  # 429 problems and Retry-After
│   │   ├── test_rate_limit_app.py  # the real app: off by default, variables, hardening
│   │   ├── test_rate_limit_health.py  # health routes are never limited
│   │   ├── test_rate_limit_proxy.py  # clients, the trusted header, forged addresses
│   │   ├── test_rate_limit_settings.py  # defaults and bounds
│   │   ├── test_routes.py
│   │   ├── test_routes_database.py  # readiness follows a real database
│   │   ├── test_routes_timeout.py  # readiness and shutdown when a database hangs
│   │   ├── test_secrets.py  # secret settings are masked and read on request
│   │   ├── test_secrets_output.py  # no secret in logs, problems or spans
│   │   ├── test_security_headers.py  # the headers and the policy of the docs
│   │   ├── test_telemetry.py
│   │   ├── test_telemetry_crashes.py
│   │   ├── test_telemetry_routes.py  # the whole route template, prefixes included
│   │   ├── test_validation_problems.py
│   │   └── traces.py  # traces a request in memory
│   ├── db/
│   │   ├── __init__.py
│   │   ├── conftest.py
│   │   ├── test_engine.py
│   │   ├── test_logs.py
│   │   ├── test_migrations.py
│   │   ├── test_mixin.py
│   │   ├── test_pool.py
│   │   └── test_timeouts.py
│   ├── logs.py  # the app's JSON logs, for tests: a pytest plugin
│   ├── modules/
│   │   ├── __init__.py
│   │   ├── conftest.py  # the app on a real database, with stubbed rates
│   │   ├── fuzz_steering.py  # points Schemathesis at the orders and keys the service knows
│   │   ├── notifications/
│   │   │   ├── __init__.py
│   │   │   ├── test_domain.py
│   │   │   ├── test_handlers.py
│   │   │   └── test_routes.py
│   │   ├── orders/
│   │   │   ├── __init__.py
│   │   │   ├── conftest.py
│   │   │   ├── test_dependencies.py
│   │   │   ├── test_domain_conversion.py
│   │   │   ├── test_domain_cursor.py  # cursors: round trip and refusals
│   │   │   ├── test_domain_idempotency.py  # request fingerprints and key reuse
│   │   │   ├── test_domain_pagination.py  # cutting pages, following cursors
│   │   │   ├── test_domain_pricing.py
│   │   │   ├── test_domain_properties.py
│   │   │   ├── test_domain_status.py
│   │   │   ├── test_repository.py
│   │   │   ├── test_repository_keys.py  # the idempotency keys table
│   │   │   ├── test_routes.py
│   │   │   ├── test_routes_failures.py
│   │   │   ├── test_routes_idempotency.py  # Idempotency-Key over HTTP
│   │   │   ├── test_routes_pagination.py  # GET /v1/orders pages and cursors
│   │   │   ├── test_routes_status.py
│   │   │   ├── test_service_create.py
│   │   │   ├── test_service_idempotency.py  # retries through the service
│   │   │   ├── test_service_idempotency_race.py  # requests with one key at the same time
│   │   │   ├── test_service_pagination.py  # pages through the service
│   │   │   └── test_service_status.py
│   │   └── test_openapi_fuzz.py  # Schemathesis: the API against its OpenAPI document
│   ├── ports.py  # a port nothing listens on
│   ├── postgres.py  # a real PostgreSQL for the tests, with testcontainers
│   ├── problems.py  # the problem a failed request answers, for the tests
│   ├── services/
│   │   ├── __init__.py
│   │   ├── rates_api.py  # a scripted rates API on httpx.MockTransport that never sleeps
│   │   ├── test_rates.py
│   │   ├── test_rates_backoff.py
│   │   ├── test_rates_final.py  # 4xx and nonsense are not retried
│   │   ├── test_rates_problems.py
│   │   ├── test_rates_retries.py
│   │   └── test_rates_settings.py
│   ├── test_hub.py
│   ├── test_lifespan.py  # a stopped app leaves no connection open
│   ├── test_main.py
│   ├── test_routes.py  # the API under /v1, health at /health
│   ├── test_serving.py  # the app on a real uvicorn: one access line
│   └── test_shutdown.py  # a stopped uvicorn keeps its last logs
└── uv.lock  # locked dependencies
```
<!-- generated-tree:end -->

## What you get

- **FastAPI on Python 3.14**, managed with [uv](https://docs.astral.sh/uv/), with `uv.lock` included. Every tool below supports this version.
- **The module layout from [fastapi-best-practices#4](https://github.com/zhanymkanov/fastapi-best-practices/issues/4)**: `app/core/` for shared code, `app/db/` for the database, one package per business module in `app/modules/` (`routes.py`, `dependencies.py`, `schemas.py`, `handlers.py`, `models.py`, `domain.py`, `repository.py`, `service.py` or `services.py`, ...), `app/routes.py` registering every router, `app/hub.py` as the event hub, and `tests/` mirroring `app/`.
- **[returns](https://github.com/dry-python/returns)** for failures as values: the pure rules of the `orders` module return `Result` (an unknown promo code, a status the state machine refuses). See [Errors]({{cookiecutter.project_slug}}/README.md#errors) for HTTP handling.
- **A worked example, `orders`**: an order of items priced in USD and shown in the customer's currency, with `POST /v1/orders`, `GET /v1/orders` (pages by cursor), `GET /v1/orders/{id}` and `PUT /v1/orders/{id}/status`. Its `domain.py` computes the total, discount and tax, holds the status state machine and encodes the cursors of the pages; its `repository.py` keeps orders in PostgreSQL; its service converts the total with a client of an exchange-rates API in `app/services/`.
- **A versioned API, with pages and idempotent writes**: the routers of the modules are served under `/v1` (the health probes stay at `/health`), `GET /v1/orders` lists orders by opaque cursor with a bounded `limit`, and `POST /v1/orders` takes an optional `Idempotency-Key` header, so that a retried request answers the order it placed instead of placing another. Keys live in PostgreSQL behind a unique constraint, with no expiry and no cleanup job. See the [generated README]({{cookiecutter.project_slug}}/README.md#versioning-pagination-and-idempotency).
- **Pure logic apart from IO**: independently testable domain functions with june boundary checks. The [generated README]({{cookiecutter.project_slug}}/README.md#pure-logic-and-io) explains module responsibilities, external-service clients and dependency wiring.
- **A message hub** (`app/hub.py`) that awaits the asynchronous handlers in each module's `handlers.py` for every event a service publishes, so modules never import each other: `orders` publishes `OrderCreated` and `OrderStatusChanged`, and the small `notifications` module logs a message for each event. Handlers run sequentially in registry order, and their exceptions are logged without failing the publisher. Services are frozen, slotted dataclasses.
- **[loguru](https://github.com/Delgan/loguru) and OpenTelemetry** set up in `app/core/`, with request metrics. See the [generated README]({{cookiecutter.project_slug}}/README.md#logs-and-traces) for output formats, settings, request and trace correlation, access logging and exception handling.
- **PostgreSQL with async SQLAlchemy and [Alembic](https://alembic.sqlalchemy.org/)** set up in `app/db/` and `alembic/`: declarative base, timestamp mixin, async engine with a bounded pool and a statement timeout, per-request session and migrations with `make migrate`, plus a `docker-compose.yml` for local development. The database tests start a real PostgreSQL with [testcontainers](https://testcontainers-python.readthedocs.io/), so Docker must be running.
- **Production basics**: a [container image]({{cookiecutter.project_slug}}/README.md#container-image), separate [liveness and readiness probes with shutdown cleanup]({{cookiecutter.project_slug}}/README.md#health-and-shutdown), [RFC 9457 problem details]({{cookiecutter.project_slug}}/README.md#errors), [request metrics]({{cookiecutter.project_slug}}/README.md#metrics) (count, errors and duration by route template, over OpenTelemetry) and an [external client with timeouts and retries]({{cookiecutter.project_slug}}/README.md#pure-logic-and-io) (exponential backoff with jitter on [tenacity](https://tenacity.readthedocs.io/), a 503 when the service stays down) and [HTTP hardening]({{cookiecutter.project_slug}}/README.md#http-hardening): CORS that is off until origins are listed, security headers (`nosniff`, framing, referrer policy, a restrictive Content-Security-Policy that keeps the docs pages working, and HSTS). See the generated README for configuration and behavior.
- **Secrets that stay secret**: the database URL is a pydantic `SecretStr` setting, masked in `repr`, dumps, logs, problems and spans, and revealed only where it is used. Tests assert it. See [Secrets]({{cookiecutter.project_slug}}/README.md#secrets).
- **[Rate limiting]({{cookiecutter.project_slug}}/README.md#rate-limiting)**, off until enabled, with a pure, hypothesis-tested limiter and a bounded in-memory store. See the generated README for configuration, responses, proxy trust and deployment limits.
- **API fuzzing from the OpenAPI document**: [Schemathesis](https://schemathesis.readthedocs.io/) sends the orders API, in process and on a real PostgreSQL, the requests its document allows and many it forbids, and checks that responses follow the schema, that nothing answers a 5xx and that every failure is a problem (`make fuzz`, bounded and repeatable, run by CI). See [Fuzzing the API]({{cookiecutter.project_slug}}/README.md#fuzzing-the-api).
- **Dependency and supply-chain checks**: dependency audits, Dependabot updates and local secret scanning. See [Dependency security]({{cookiecutter.project_slug}}/README.md#dependency-security) for their scope, schedules and maintenance.
- **ruff** with `ALL` selected, Google-style docstrings and `ruff format`; rule exceptions are configured in the generated `pyproject.toml`.
- **mypy** in strict mode, plus extra error codes and the returns and pydantic plugins.
- **[wemake-python-styleguide](https://github.com/wemake-services/wemake-python-styleguide)** with every rule on and no ignores; only one limit is raised, `max-module-members`, which a `domain.py` of pure functions outgrows.
- **pytest** with strict markers, plus [hypothesis](https://hypothesis.readthedocs.io/) for property tests; branch coverage is available through `make coverage`, and [mutmut](https://github.com/boxed/mutmut) mutation testing of the pure functions in `domain.py` through `make mutate`.
- **[june](https://github.com/vicolby/june)** rules that enforce the layout, the import layers, the isolation of modules and the purity of `domain.py`; beyond that they hold no code-style rules.
- pre-commit hooks and a GitHub Actions workflow. See the [generated README]({{cookiecutter.project_slug}}/README.md#start) for the checks each runs.

## Run the checks

Follow the [generated README]({{cookiecutter.project_slug}}/README.md#start) for prerequisites, setup and check commands. It also documents the june rules.

## Variables

| Variable | Default |
| --- | --- |
| `project_name` | `My Service` |
| `project_slug` | from the name, such as `my-service` |
| `project_description` | `A FastAPI service.` |
| `author_name`, `author_email` | placeholders |

This repository's CI generates a Python 3.14 project, runs every check on it, builds its image and probes the running container (healthcheck, non-root user, readiness without a database, graceful stop of an idle container), audits its locked dependencies, and runs june over the whole generated tree. Generation regressions exercise metadata escaping and the generated application through its HTTP interface.

Dependabot (`.github/dependabot.yml`) proposes a grouped weekly update of the GitHub Actions of this repository's workflow, without merging it.
