"""The ASGI application, and what its lifespan closes."""

from fastapi.testclient import TestClient

from app.db.engine import get_engine
from app.main import app, create_app
from app.services.rates import get_exchange_rates


def test_app_serves_the_configured_title() -> None:
    """The module-level app is built from the default settings."""
    assert app.title == {{ cookiecutter.project_name | string_literal }}


def test_shutdown_closes_engine_and_clients() -> None:
    """Leaving the lifespan closes the rates client and drops the engine."""
    with TestClient(create_app()):
        engine = get_engine()
        rates = get_exchange_rates()
        open_while_serving = not rates.client.is_closed

    assert open_while_serving
    assert rates.client.is_closed
    assert get_engine() is not engine
