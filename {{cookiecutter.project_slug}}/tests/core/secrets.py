"""Secret values to look for in what the service shows."""

from typing import Final

DB_LOGIN: Final = "hunter2-database-login"
SECRETS: Final = (DB_LOGIN,)


def leaked(text: object) -> list[str]:
    """Name the secrets that the text shows."""
    shown = str(text)
    return [secret for secret in SECRETS if secret in shown]
