"""What a browser sends, for the tests of CORS."""

from typing import Final

APP: Final = "https://app.example.com"
OTHER: Final = "https://other.example.com"
ORIGIN: Final = "Origin"
ORIGINS: Final = "CORS_ALLOWED_ORIGINS"
ALLOW_ORIGIN: Final = "access-control-allow-origin"
ALLOW_CREDENTIALS: Final = "access-control-allow-credentials"
HEALTH: Final = "/health/live"


def preflight(origin: str = APP, method: str = "POST") -> dict[str, str]:
    """Describe the headers of the preflight a browser sends."""
    return {
        ORIGIN: origin,
        "Access-Control-Request-Method": method,
        "Access-Control-Request-Headers": "content-type, x-request-id",
    }
