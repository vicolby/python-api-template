"""Literal serialization shared by the template's TOML and Python output."""

import json

from jinja2.ext import Extension


def string_literal(value: str) -> str:
    """Serialize Unicode text as a TOML and Python compatible string."""
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


class LiteralExtension(Extension):
    """Make string serialization available during Cookiecutter rendering."""

    def __init__(self, environment):
        super().__init__(environment)
        environment.filters["string_literal"] = string_literal
