"""What the greetings API reads and answers."""

from app.core.schemas import BaseSchema


class GreetingRequest(BaseSchema):
    """A name to greet."""

    name: str


class GreetingRead(BaseSchema):
    """The greeting returned to the caller."""

    message: str
