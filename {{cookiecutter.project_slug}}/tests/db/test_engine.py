"""The engine and the request-scoped session."""

from typing import TYPE_CHECKING

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.engine import create_db_engine, get_engine, get_session

if TYPE_CHECKING:
    from pathlib import Path

    from sqlalchemy import Engine


def test_in_memory_database_is_shared() -> None:
    """Without a shared connection each connection would see no tables."""
    engine = create_db_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE note (id INTEGER)"))

    with engine.connect() as connection:
        tables = connection.execute(
            text("SELECT name FROM sqlite_master"),
        ).scalars()

        assert list(tables) == ["note"]


def test_file_database_survives_new_engines(tmp_path: Path) -> None:
    """A file database keeps its data between engines."""
    database = tmp_path / "service.db"
    url = f"sqlite:///{database}"
    with create_db_engine(url).begin() as connection:
        connection.execute(text("CREATE TABLE note (id INTEGER)"))

    with create_db_engine(url).connect() as connection:
        tables = connection.execute(
            text("SELECT name FROM sqlite_master"),
        ).scalars()

        assert list(tables) == ["note"]


@pytest.mark.usefixtures("in_memory_database")
def test_engine_is_built_once_from_the_settings() -> None:
    """The configured URL decides the engine, and it is reused."""
    assert get_engine() is get_engine()
    assert get_engine().url.render_as_string() == "sqlite://"


@pytest.mark.usefixtures("in_memory_database")
def test_each_request_gets_its_own_closed_session() -> None:
    """A session works inside the request and is closed after it."""
    requests = get_session()
    session = next(requests)

    assert session.execute(text("SELECT 1")).scalar_one() == 1
    assert session.in_transaction()
    requests.close()
    assert not session.in_transaction()
    assert next(get_session()) is not session


def test_sqlite_rejects_orphan_children(sqlite_engine: Engine) -> None:
    """A session cannot commit a child whose referenced parent is absent."""
    with (
        Session(sqlite_engine) as session,
        pytest.raises(IntegrityError, match="FOREIGN KEY constraint failed"),
    ):
        session.execute(
            text("INSERT INTO child (id, parent_id) VALUES (1, 999)"),
        )
        session.commit()


def test_sqlite_cascades_parent_deletion(sqlite_engine: Engine) -> None:
    """Deleting a parent removes its child through the declared cascade."""
    with Session(sqlite_engine) as session:
        session.execute(text("INSERT INTO parent (id) VALUES (1)"))
        session.execute(text("INSERT INTO child (id, parent_id) VALUES (1, 1)"))
        session.commit()
        session.execute(text("DELETE FROM parent WHERE id = 1"))
        session.commit()

        assert session.execute(text("SELECT id FROM child")).first() is None


def test_sqlite_enforces_keys_on_new_connections(sqlite_engine: Engine) -> None:
    """Every pooled connection and a new pool retain foreign-key enforcement."""
    with sqlite_engine.connect() as first, sqlite_engine.connect() as second:
        assert first.scalar(text("PRAGMA foreign_keys")) == 1
        assert second.scalar(text("PRAGMA foreign_keys")) == 1
    sqlite_engine.dispose()
    with sqlite_engine.connect() as connection:
        assert connection.scalar(text("PRAGMA foreign_keys")) == 1
