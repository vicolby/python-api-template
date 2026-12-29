"""Security headers, on the responses of the API."""

from http import HTTPStatus
from types import MappingProxyType

import pytest

from tests.core.probes import serve

HEALTH = "/health/live"
POLICY = "content-security-policy"
DENIED = "'none'"
SELF = "'self'"
ROUTE_PREFIXES = (
    ("", ""),
    ("/api", "/api"),
    ("/api/v1", "/api/v1"),
    ("/docs", "/docs"),
    ("/api", ""),
)
API_RESTRICTIONS = MappingProxyType(
    {
        "default-src": frozenset((DENIED,)),
        "frame-ancestors": frozenset((DENIED,)),
        "base-uri": frozenset((DENIED,)),
        "form-action": frozenset((DENIED,)),
    }
)
DOCS_RESOURCES = MappingProxyType(
    {
        "default-src": frozenset((DENIED,)),
        "script-src": frozenset(
            (SELF, "'unsafe-inline'", "https://cdn.jsdelivr.net")
        ),
        "style-src": frozenset(
            (
                SELF,
                "'unsafe-inline'",
                "https://cdn.jsdelivr.net",
                "https://fonts.googleapis.com",
            )
        ),
        "font-src": frozenset(("https://fonts.gstatic.com",)),
        "img-src": frozenset(
            (
                SELF,
                "data:",
                "https://fastapi.tiangolo.com",
                "https://cdn.redoc.ly",
            )
        ),
        "connect-src": frozenset((SELF,)),
        "worker-src": frozenset(("blob:",)),
        "frame-ancestors": frozenset((DENIED,)),
        "base-uri": frozenset((DENIED,)),
        "form-action": frozenset((SELF,)),
    }
)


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


@pytest.mark.parametrize(("root_path", "path_prefix"), ROUTE_PREFIXES)
@pytest.mark.parametrize("path", [HEALTH, "/openapi.json"])
def test_the_api_policy_allows_nothing(
    path: str,
    root_path: str,
    path_prefix: str,
) -> None:
    """Documented API restrictions reject any added resource permission."""
    response = serve(root_path).get(f"{path_prefix}{path}")

    assert response.status_code == HTTPStatus.OK
    assert directives(response.headers[POLICY]) == API_RESTRICTIONS


@pytest.mark.parametrize(("root_path", "path_prefix"), ROUTE_PREFIXES)
@pytest.mark.parametrize("path", ["/docs", "/redoc", "/docs/oauth2-redirect"])
def test_the_documentation_pages_can_load(
    path: str,
    root_path: str,
    path_prefix: str,
) -> None:
    """Documented CDN, schema fetch and worker needs reject missing sources."""
    response = serve(root_path).get(f"{path_prefix}{path}")

    assert response.status_code == HTTPStatus.OK
    assert directives(response.headers[POLICY]) == DOCS_RESOURCES


@pytest.mark.parametrize(("root_path", "path_prefix"), ROUTE_PREFIXES)
@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/things/abc", HTTPStatus.UNPROCESSABLE_CONTENT),
        ("/nowhere", HTTPStatus.NOT_FOUND),
        ("/docs-not-a-page", HTTPStatus.NOT_FOUND),
        ("/redoc-not-a-page", HTTPStatus.NOT_FOUND),
        ("/docs/oauth2-redirect-not-a-page", HTTPStatus.NOT_FOUND),
        ("/problems/conflict", HTTPStatus.CONFLICT),
        ("/boom", HTTPStatus.INTERNAL_SERVER_ERROR),
    ],
)
def test_failures_carry_the_headers_too(
    path: str,
    status: HTTPStatus,
    root_path: str,
    path_prefix: str,
) -> None:
    """Problems keep the documented API restrictions, including on crashes."""
    response = serve(root_path).get(f"{path_prefix}{path}")

    assert response.status_code == status
    assert response.headers["x-content-type-options"] == "nosniff"
    assert directives(response.headers[POLICY]) == API_RESTRICTIONS


def test_a_response_keeps_a_header_it_set() -> None:
    """A route that frames its own page is not overridden."""
    response = serve().get("/framed")

    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert response.headers["x-content-type-options"] == "nosniff"
