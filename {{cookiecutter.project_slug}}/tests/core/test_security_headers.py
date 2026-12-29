"""Security headers, on the responses of the API."""

from http import HTTPStatus

import pytest

from app.core.security_headers import API_POLICY, DOCS_POLICY
from tests.core.probes import serve

HEALTH = "/health/live"
POLICY = "content-security-policy"


def test_every_response_carries_the_fixed_headers() -> None:
    """MIME sniffing, framing and referrers are closed off."""
    headers = serve().get(HEALTH).headers

    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"


def test_the_api_policy_allows_nothing() -> None:
    """A JSON API renders no page, so no source is allowed."""
    headers = serve().get(HEALTH).headers

    assert headers[POLICY] == API_POLICY
    assert API_POLICY.startswith("default-src 'none'")
    assert "frame-ancestors 'none'" in API_POLICY


@pytest.mark.parametrize("path", ["/docs", "/redoc"])
def test_the_documentation_pages_can_load(path: str) -> None:
    """Swagger UI and ReDoc need their CDN and an inline script."""
    response = serve().get(path)

    assert response.status_code == HTTPStatus.OK
    assert response.headers[POLICY] == DOCS_POLICY
    assert "https://cdn.jsdelivr.net" in DOCS_POLICY


def test_the_openapi_document_has_the_api_policy() -> None:
    """Only the pages are relaxed, not the document they read."""
    assert serve().get("/openapi.json").headers[POLICY] == API_POLICY


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/things/abc", HTTPStatus.UNPROCESSABLE_CONTENT),
        ("/nowhere", HTTPStatus.NOT_FOUND),
        ("/problems/conflict", HTTPStatus.CONFLICT),
    ],
)
def test_failures_carry_the_headers_too(path: str, status: HTTPStatus) -> None:
    """A problem is a response like any other."""
    response = serve().get(path)

    assert response.status_code == status
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers[POLICY] == API_POLICY


def test_a_response_keeps_a_header_it_set() -> None:
    """A route that frames its own page is not overridden."""
    response = serve().get("/framed")

    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert response.headers["x-content-type-options"] == "nosniff"
