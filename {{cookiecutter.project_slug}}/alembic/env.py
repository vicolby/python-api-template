"""Alembic environment: runs migrations against the service database."""

import contextlib
import importlib
from logging.config import fileConfig

from alembic import context

from app.core.config import get_settings
from app.db.base import Base
from app.db.engine import create_db_engine

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Importing the routes imports every module, which registers its ORM models
# on ``Base.metadata`` for ``alembic revision --autogenerate`` to see.
importlib.import_module("app.routes")


def database_url() -> str:
    """Return the URL set on the Alembic config, else the service's own."""
    return (
        config.get_main_option(
            "sqlalchemy.url",
        )
        or get_settings().database_url.get_secret_value()
    )


def run_migrations_offline() -> None:
    """Write the migration SQL out, without connecting to the database."""
    context.configure(
        url=database_url(),
        target_metadata=Base.metadata,
        literal_binds=True,
        compare_type=True,
        render_as_batch=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run the migrations on a connection to the database."""
    engine = create_db_engine(database_url())
    with contextlib.ExitStack() as cleanup:
        cleanup.callback(engine.dispose)
        connection = cleanup.enter_context(engine.connect())
        if connection.dialect.name == "sqlite":
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            compare_type=True,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
