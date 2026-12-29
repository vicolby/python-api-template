"""Security headers, on the responses of the API."""

from http import HTTPStatus

import pytest

from tests.core.probes import serve

HEALTH = "/health/live"
POLICY = "content-security-policy"
DENIED = "'none'"
SELF = "'self'"
API_RESTRICTIONS = {
    "default-src": {DENIED},
    "frame-ancestors": {DENIED},
    "base-uri": {DENIED},
    "form-action": {DENIED},
}
DOCS_RESOURCES = {
    "default-src": {DENIED},
    "script-src": {SELF, "'unsafe-inline'", "https://cdn.jsdelivr.net"},
    "style-src": {
        SELF,
        "'unsafe-inline'",
        "https://cdn.jsdelivr.net",
        "https://fonts.googleapis.com",
    },
    "font-src": {"https://fonts.gstatic.com"},
    "img-src": {
        SELF,
        "data:",
        "https://fastapi.tiangolo.com",
        "https://cdn.redoc.ly",
    },
    "connect-src": {SELF},
    "worker-src": {"blob:"},
    "frame-ancestors": {DENIED},
    "base-uri": {DENIED},
    "form-action": {SELF},
}


def directives(policy: str) -> dict[str, set[str]]:
    """Normalize a response's CSP into directives and allowed sources."""
    entries = (part.split() for part in policy.split(";") if part.strip())
    return {name: set(sources) for name, *sources in entries}


def test_every_response_carries_the_fixed_headers() -> None:
    """MIME sniffing, framing and referrers are closed off."""
    headers = serve().get(HEALTH).headers

    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"


@pytest.mark.parametrize("path", [HEALTH, "/openapi.json"])
def test_the_api_policy_allows_nothing(path: str) -> None:
    """Documented API restrictions reject any added resource permission."""
    response = serve().get(path)

    assert response.status_code == HTTPStatus.OK
    assert directives(response.headers[POLICY]) == API_RESTRICTIONS


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/docs/oauth2-redirect"])
def test_the_documentation_pages_can_load(path: str) -> None:
    """Documented CDN, schema fetch and worker needs reject missing sources."""
    response = serve().get(path)

    assert response.status_code == HTTPStatus.OK
    assert directives(response.headers[POLICY]) == DOCS_RESOURCES


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/things/abc", HTTPStatus.UNPROCESSABLE_CONTENT),
        ("/nowhere", HTTPStatus.NOT_FOUND),
        ("/problems/conflict", HTTPStatus.CONFLICT),
        ("/boom", HTTPStatus.INTERNAL_SERVER_ERROR),
    ],
)
def test_failures_carry_the_headers_too(path: str, status: HTTPStatus) -> None:
    """Problems keep the documented API restrictions, including on crashes."""
    response = serve().get(path)

    assert response.status_code == status
    assert response.headers["x-content-type-options"] == "nosniff"
    assert directives(response.headers[POLICY]) == API_RESTRICTIONS


def test_a_response_keeps_a_header_it_set() -> None:
    """A route that frames its own page is not overridden."""
    response = serve().get("/framed")

    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert response.headers["x-content-type-options"] == "nosniff"
