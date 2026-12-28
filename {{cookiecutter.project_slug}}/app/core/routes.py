"""Service-wide routes that belong to no module."""

import asyncio
from http import HTTPStatus

from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.exceptions import UnavailableError
from app.core.problems import problem_docs
from app.core.schemas import HealthRead
from app.db.engine import SessionDep

router = APIRouter(prefix="/health", tags=["core"])


@router.get("/live")
def live() -> HealthRead:
    """Answer that the process is up, whatever it depends on.

    A platform restarts the service when this fails, so it asks nothing of
    the database: a database outage must not restart a healthy process.
    """
    return HealthRead(status="ok")


@router.get(
    "/ready",
    responses={
        HTTPStatus.SERVICE_UNAVAILABLE: problem_docs("The database is down"),
    },
)
async def ready(session: SessionDep) -> HealthRead:
    """Answer that the service can serve requests: the database answers.

    A platform stops sending requests while this fails, and restarts nothing.
    """
    try:
        async with asyncio.timeout(get_settings().ready_timeout):
            await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError) as error:
        message = "The database is not reachable."
        raise UnavailableError(message) from error
    return HealthRead(status="ok")
