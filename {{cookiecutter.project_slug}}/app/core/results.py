"""Turning a service ``Result`` into an HTTP answer."""

from typing import TYPE_CHECKING

from returns.pipeline import is_successful

if TYPE_CHECKING:
    from fastapi import HTTPException
    from returns.result import Result


def unwrap_or_raise[ValueT](outcome: Result[ValueT, HTTPException]) -> ValueT:
    """Return the success value, or raise the failure for FastAPI to answer.

    Map the service failure to an ``HTTPException`` first, with ``alt``.
    """
    if is_successful(outcome):
        return outcome.unwrap()
    raise outcome.failure()
