"""The engine and the request-scoped session."""

from typing import TYPE_CHECKING

import pytest
from sqlalchemy import text

from app.db.engine import create_db_engine, get_engine, get_session

if TYPE_CHECKING:
    from pathlib import Path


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
