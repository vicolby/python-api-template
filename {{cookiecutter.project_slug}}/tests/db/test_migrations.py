"""The Alembic setup, run against a throwaway database."""

import io
from pathlib import Path

from alembic import command
from alembic.config import Config

PROJECT = Path(__file__).resolve().parents[2]


def alembic_config(database: Path) -> Config:
    """Configure Alembic as the CLI would, on a file database.

    Its messages go to a buffer, as the process stdout may be closed.
    """
    config = Config(str(PROJECT / "alembic.ini"), stdout=io.StringIO())
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    return config


def test_migrations_apply_to_an_empty_database(tmp_path: Path) -> None:
    """``alembic upgrade head`` runs, creating the version table."""
    config = alembic_config(tmp_path / "service.db")

    command.upgrade(config, "head")

    assert (tmp_path / "service.db").exists()


def test_models_match_the_migrations(tmp_path: Path) -> None:
    """An ORM change without its migration fails this test."""
    config = alembic_config(tmp_path / "service.db")
    command.upgrade(config, "head")

    command.check(config)
