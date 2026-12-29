"""The Alembic setup, run against a throwaway PostgreSQL database."""

from typing import TYPE_CHECKING

import pytest
from alembic import command
from sqlalchemy import inspect

from app.db.engine import create_db_engine

if TYPE_CHECKING:
    from alembic.config import Config

pytestmark = pytest.mark.docker


def test_migrations_apply_to_an_empty_database(
    alembic_config: Config,
    database_url: str,
) -> None:
    """``alembic upgrade head`` runs, creating the service's tables."""
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    tables = set(inspect(engine).get_table_names())
    engine.dispose()
    assert tables == {
        "alembic_version",
        "orders",
        "order_idempotency_keys",
    }


def test_models_match_the_migrations(alembic_config: Config) -> None:
    """An ORM change without its migration fails this test."""
    command.upgrade(alembic_config, "head")

    command.check(alembic_config)
