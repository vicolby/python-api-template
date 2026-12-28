"""Schemas every module builds on."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BaseSchema(BaseModel):
    """Base of every API schema: immutable and strict about unknown fields."""

    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)


class HealthRead(BaseSchema):
    """The answer of the health check."""

    status: Literal["ok"]


class FieldProblem(BaseSchema):
    """One field of a request that failed validation."""

    loc: list[str | int] = Field(
        description=(
            'Where the value is: "body", "query", "path" or "header", '
            "then its path."
        ),
    )
    msg: str
    type: str = Field(description="The kind of validation that failed.")


class Problem(BaseSchema):
    """What every failed request answers, as RFC 9457 defines it."""

    type: str = Field(
        default="about:blank",
        description=(
            "Names the kind of problem: about:blank means the status "
            "says it all."
        ),
    )
    title: str = Field(description="The status's name.")
    status: int
    detail: str | None = Field(
        default=None,
        description="What went wrong in this request.",
    )
    errors: list[FieldProblem] | None = Field(
        default=None,
        description="The fields of the request that are not valid.",
    )
