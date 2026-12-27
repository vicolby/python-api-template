"""The ASGI application."""

from app.main import app


def test_app_serves_the_configured_title() -> None:
    """The module-level app is built from the default settings."""
    assert app.title == {{ cookiecutter.project_name | string_literal }}
