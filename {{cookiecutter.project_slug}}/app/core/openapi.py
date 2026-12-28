"""An application that answers its failures as problems, and documents them.

FastAPI describes every failure as JSON, and a failed validation as its own
``HTTPValidationError``. ``ProblemAPI`` rewrites the document it generates, so
that each failure is documented as the ``application/problem+json`` it is, and
installs the handlers that answer them (``app/core/exception_handlers.py``).
"""

from typing import TYPE_CHECKING, Any, Final, override

from fastapi import FastAPI

from app.core.exception_handlers import EXCEPTION_HANDLERS
from app.core.problems import PROBLEM_MEDIA_TYPE
from app.core.schemas import Problem

if TYPE_CHECKING:
    from collections.abc import Iterator

    from starlette.types import Lifespan

REF_TEMPLATE: Final = "#/components/schemas/{model}"
PROBLEM_REF: Final = REF_TEMPLATE.format(model="Problem")
FASTAPI_ERRORS: Final = ("HTTPValidationError", "ValidationError")
FAILURE_REFS: Final = tuple(
    REF_TEMPLATE.format(model=name) for name in ("Problem", *FASTAPI_ERRORS)
)


def responses_of(document: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Give every response of every operation of the document."""
    for path in document["paths"].values():
        for operation in path.values():
            yield from operation["responses"].values()


def is_failure(response: dict[str, Any]) -> bool:
    """Tell whether the response is JSON of a problem or a failed validation."""
    json = response.get("content", {}).get("application/json", {})
    return json.get("schema", {}).get("$ref") in FAILURE_REFS


def describe_problems(document: dict[str, Any]) -> None:
    """Document each failure as a problem, in place."""
    for response in responses_of(document):
        if is_failure(response):
            response["content"] = {
                PROBLEM_MEDIA_TYPE: {"schema": {"$ref": PROBLEM_REF}},
            }
    schemas = document.setdefault("components", {}).setdefault("schemas", {})
    for name in FASTAPI_ERRORS:
        schemas.pop(name, None)
    problem = Problem.model_json_schema(ref_template=REF_TEMPLATE)
    schemas.update(problem.pop("$defs", {}))
    schemas["Problem"] = problem


class ProblemAPI(FastAPI):
    """The application: it answers failures as problems, and documents them."""

    def __init__(
        self,
        *,
        title: str,
        debug: bool,
        lifespan: Lifespan[FastAPI],
    ) -> None:
        """Build the application, with the handlers of the problems."""
        super().__init__(
            title=title,
            debug=debug,
            lifespan=lifespan,
            exception_handlers=dict(EXCEPTION_HANDLERS),
        )

    @override
    def openapi(self) -> dict[str, Any]:
        """Build the document once, and describe its problems."""
        built = self.openapi_schema is not None
        document = super().openapi()
        if not built:
            describe_problems(document)
        return document
