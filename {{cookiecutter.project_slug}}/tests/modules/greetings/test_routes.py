"""The stateless greetings HTTP API."""

from http import HTTPStatus
from typing import TYPE_CHECKING, Final

import pytest

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

GREETINGS_URL: Final = "/greetings"
NAME_FIELD: Final = "name"
NAME: Final = "Ada"


def test_greeting_answers_the_normalized_name(client: TestClient) -> None:
    """Posting a name answers 200 with the greeting."""
    response = client.post(GREETINGS_URL, json={NAME_FIELD: "  Ada  "})

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"message": "Hello, Ada!"}


@pytest.mark.parametrize("name", ["", " ", "\t\n"])
def test_blank_name_answers_unprocessable(
    client: TestClient,
    name: str,
) -> None:
    """Service validation failures become HTTP 422 responses."""
    response = client.post(GREETINGS_URL, json={NAME_FIELD: name})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert response.json() == {"detail": "Name must not be blank"}


def test_greeting_is_logged_by_its_handler(
    client: TestClient,
    log_messages: list[str],
) -> None:
    """The route wires the service to the hub, so the handler runs."""
    client.post(GREETINGS_URL, json={NAME_FIELD: NAME})

    assert "Greeting created, 11 characters\n" in log_messages


def test_repeated_requests_are_independent(client: TestClient) -> None:
    """Posting the same name twice gives the same successful greeting."""
    client.post(GREETINGS_URL, json={NAME_FIELD: NAME})

    response = client.post(GREETINGS_URL, json={NAME_FIELD: NAME})

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"message": "Hello, Ada!"}


@pytest.mark.parametrize(
    "payload", [{}, {NAME_FIELD: 1}, {NAME_FIELD: NAME, "extra": 1}]
)
def test_invalid_request_answers_unprocessable(
    client: TestClient,
    payload: dict[str, str | int],
) -> None:
    """Missing names, wrong types and unknown fields fail schema validation."""
    response = client.post(GREETINGS_URL, json=payload)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT


def test_greetings_cannot_be_listed(client: TestClient) -> None:
    """The API exposes no collection of names submitted by other callers."""
    client.post(GREETINGS_URL, json={NAME_FIELD: NAME})

    response = client.get(GREETINGS_URL)

    assert response.status_code == HTTPStatus.METHOD_NOT_ALLOWED
