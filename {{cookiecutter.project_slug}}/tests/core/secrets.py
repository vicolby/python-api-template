"""Secret values to look for in what the service shows."""

from typing import Final

DB_LOGIN: Final = "hunter2-database-login"
KEY: Final = "rates-key-4f9c2a71"
OTLP_AUTH: Final = "otlp-auth-77d1b3e0"
SECRETS: Final = (DB_LOGIN, KEY, OTLP_AUTH)
HEADERS: Final = f"authorization=Bearer%20{OTLP_AUTH},x-team=blue"


def leaked(text: object) -> list[str]:
    """Name the secrets that the text shows."""
    shown = str(text)
    return [secret for secret in SECRETS if secret in shown]
