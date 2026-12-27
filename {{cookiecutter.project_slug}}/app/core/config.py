"""Settings, read from the environment."""

import functools

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Service settings, from variables prefixed ``{{ cookiecutter.__env_prefix }}``."""

    model_config = SettingsConfigDict(
        env_prefix="{{ cookiecutter.__env_prefix }}",
        frozen=True,
    )

    app_name: str = {{ cookiecutter.project_name | string_literal }}
    debug: bool = False


@functools.cache
def get_settings() -> Settings:
    """Return the settings, read once per process."""
    return Settings()
