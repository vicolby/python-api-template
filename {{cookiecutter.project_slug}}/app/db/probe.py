"""A bounded readiness query, shared by concurrent probes."""

import asyncio

from sqlalchemy import text

from app.core.config import get_settings
from app.db.engine import get_session_factory


class DatabaseProbe:
    """Bound readiness without waiting for the driver's cancellation cleanup.

    Only one probe can run at a time, including cleanup. A hung database
    must not accumulate tasks or checked-out connections on each request.
    """

    def __init__(self) -> None:
        """Start with no probe in flight."""
        self._task: asyncio.Task[None] | None = None

    async def check(self) -> None:
        """Ask the database, or fail within the readiness timeout."""
        if self._task is None:
            self._task = asyncio.create_task(self._query())
            self._task.add_done_callback(self._finished)
        task = self._task
        if task.cancelling():
            raise TimeoutError
        try:
            completed, _ = await asyncio.wait(
                {task},
                timeout=get_settings().ready_timeout,
            )
        except asyncio.CancelledError:
            if not task.cancelling():
                task.cancel()
            raise
        if not completed or task.cancelled():
            if not task.cancelling():
                task.cancel()
            raise TimeoutError
        task.result()

    async def close(self) -> None:
        """Finish a pending probe before the pool is disposed."""
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _query(self) -> None:
        """Keep the session alive until the query and its cleanup finish."""
        async with get_session_factory()() as session:
            await session.execute(text("SELECT 1"))

    def _finished(self, task: asyncio.Task[None]) -> None:
        """Release the query and observe errors, even without a waiter."""
        if not task.cancelled():
            task.exception()
        self._task = None
