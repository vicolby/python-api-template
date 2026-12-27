"""The service-wide routes."""

from http import HTTPStatus
from typing import TYPE_CHECKING

from app.core.schemas import HealthRead

if TYPE_CHECKING:
    from fastapi.testclient import TestClient


def test_health_answers_ok(client: TestClient) -> None:
    """The health check answers 200 with status ok."""
    response = client.get("/health")

    assert response.status_code == HTTPStatus.OK
    assert HealthRead.model_validate_json(response.content).status == "ok"
