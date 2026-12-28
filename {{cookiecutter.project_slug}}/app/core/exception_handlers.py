"""The handlers that answer every failure as a problem.

Pass ``EXCEPTION_HANDLERS`` to ``FastAPI``: the exceptions of
``app/core/exceptions.py``, the validation of a request, the framework's own
HTTP errors, such as an unknown path, and any other exception, which is
answered as a generic 500 that tells nothing of what failed.
"""

from collections.abc import Callable, Coroutine, Mapping
from http import HTTPStatus
from types import MappingProxyType
from typing import Any, Final

from fastapi.exceptions import RequestValidationError
from loguru import logger
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request
from starlette.responses import Response

from app.core.exceptions import ApiError
from app.core.problems import phrase, problem_response
from app.core.schemas import FieldProblem

VALIDATION_DETAIL: Final = "The request is not valid."
UNEXPECTED_DETAIL: Final = "The service failed to handle the request."

type ExceptionHandler = Callable[[Request, Any], Coroutine[Any, Any, Response]]


async def handle_api_error(_: Request, error: ApiError) -> Response:
    """Answer a failure of the service with its status and message.

    A failure of the service itself is logged with its type and its cause's,
    which tell what failed, but never its message, which may tell more.
    """
    if error.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        record = logger.bind(status=error.status.value)
        if error.__cause__ is not None:
            record = record.bind(cause=type(error.__cause__).__name__)
        record.warning("{} answered a problem", type(error).__name__)
    return problem_response(error.status, detail=error.detail)


async def handle_validation_error(
    _: Request,
    error: RequestValidationError,
) -> Response:
    """Answer a request that failed validation, naming each field.

    Only where each field is, what is wrong with it and the kind of failure
    are kept: the error's context may hold anything.
    """
    errors = [
        FieldProblem(loc=found["loc"], msg=found["msg"], type=found["type"])
        for found in error.errors()
    ]
    return problem_response(
        HTTPStatus.UNPROCESSABLE_CONTENT,
        detail=VALIDATION_DETAIL,
        errors=errors,
    )


async def handle_http_error(
    _: Request,
    error: StarletteHTTPException,
) -> Response:
    """Answer an error of the framework, such as an unknown path."""
    detail = None
    if error.detail != phrase(error.status_code):
        detail = error.detail
    return problem_response(
        error.status_code,
        detail=detail,
        headers=dict(error.headers or {}),
    )


async def handle_unexpected(*_: object) -> Response:
    """Answer any other exception with a 500 that tells nothing of it.

    The middleware has already logged the exception with its traceback.
    """
    return problem_response(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        detail=UNEXPECTED_DETAIL,
    )


EXCEPTION_HANDLERS: Final[Mapping[int | type[Exception], ExceptionHandler]] = (
    MappingProxyType(
        {
            ApiError: handle_api_error,
            RequestValidationError: handle_validation_error,
            StarletteHTTPException: handle_http_error,
            Exception: handle_unexpected,
        }
    )
)
