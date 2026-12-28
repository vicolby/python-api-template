"""The shared timestamp columns."""

from typing import TYPE_CHECKING

import pytest
from sqlalchemy import select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app.db.engine import create_db_engine
from app.db.mixin import TimestampMixin

if TYPE_CHECKING:
    from datetime import datetime

pytestmark = pytest.mark.docker


class OtherBase(DeclarativeBase):
    """A base of its own, so the test table stays out of the migrations."""


class Note(TimestampMixin, OtherBase):
    """A model that only has an id and the timestamps."""

    __tablename__ = "note"

    id: Mapped[int] = mapped_column(primary_key=True)


def test_timestamps_are_set_by_the_database(database_url: str) -> None:
    """A new row has both timestamps, with a time zone, set by the database."""
    engine = create_db_engine(database_url)
    OtherBase.metadata.create_all(engine)

    with Session(engine) as session:
        session.add(Note())
        session.commit()
        note = session.scalars(select(Note)).one()
        created_at: datetime = note.created_at
        updated_at: datetime = note.updated_at
    engine.dispose()

    assert created_at.utcoffset() is not None
    assert updated_at.utcoffset() is not None
