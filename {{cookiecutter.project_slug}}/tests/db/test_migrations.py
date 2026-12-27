"""The Alembic setup, run against a throwaway database."""

from typing import TYPE_CHECKING

from alembic import command

if TYPE_CHECKING:
    from pathlib import Path

    from alembic.config import Config


def test_migrations_apply_to_an_empty_database(
    alembic_config: Config,
    tmp_path: Path,
) -> None:
    """``alembic upgrade head`` runs, creating the version table."""
    command.upgrade(alembic_config, "head")

    assert (tmp_path / "service.db").exists()


def test_models_match_the_migrations(alembic_config: Config) -> None:
    """An ORM change without its migration fails this test."""
    command.upgrade(alembic_config, "head")

    command.check(alembic_config)
