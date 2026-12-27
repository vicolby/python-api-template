"""The Alembic setup, run against a throwaway PostgreSQL database."""

from typing import TYPE_CHECKING

from alembic import command
from sqlalchemy import inspect

from app.db.engine import create_db_engine

if TYPE_CHECKING:
    from alembic.config import Config


def test_migrations_apply_to_an_empty_database(
    alembic_config: Config,
    database_url: str,
) -> None:
    """``alembic upgrade head`` runs, creating the version table."""
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    assert inspect(engine).has_table("alembic_version")
    engine.dispose()


def test_models_match_the_migrations(alembic_config: Config) -> None:
    """An ORM change without its migration fails this test."""
    command.upgrade(alembic_config, "head")

    command.check(alembic_config)
