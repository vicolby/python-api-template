"""Database failures keep request values out of emitted logs."""

from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from tests.logs import LOG_FORMAT_VARIABLE, flush_logs

PRIVATE_SKU = "private-order-sku"
TRACEBACK = ("DataError", "Traceback (most recent call last):")

pytestmark = pytest.mark.docker


@pytest.mark.parametrize("log_format", ["text", "json"])
@pytest.mark.usefixtures("migrated_database")
def test_failed_order_does_not_log_request_values(
    log_format: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A PostgreSQL JSONB rejection exposes neither parameters nor context."""
    monkeypatch.setenv(LOG_FORMAT_VARIABLE, log_format)
    get_settings.cache_clear()

    with TestClient(create_app(), raise_server_exceptions=False) as client:
        response = client.post(
            "/v1/orders",
            json={
                "items": [
                    {
                        "sku": f"{PRIVATE_SKU}\0",
                        "unit_price": "1",
                        "quantity": 1,
                    },
                ],
                "customer_currency": "USD",
            },
        )
    flush_logs()

    logged = capsys.readouterr().err
    assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
    assert "X-Request-ID" not in response.headers
    assert logged.count("Unhandled exception") == 1
    assert all(line in logged for line in TRACEBACK)
    assert PRIVATE_SKU not in logged
