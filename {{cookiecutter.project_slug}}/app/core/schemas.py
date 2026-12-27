"""Schemas every module builds on."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class BaseSchema(BaseModel):
    """Base of every API schema: immutable and strict about unknown fields."""

    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)


class HealthRead(BaseSchema):
    """The answer of the health check."""

    status: Literal["ok"]
