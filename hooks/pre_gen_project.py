"""Refuse a project slug that is not a normalized Python package name.

The slug is the distribution name in pyproject.toml and in the bundled
uv.lock, which records it in normalized form.
"""

import re
import sys

SLUG = {{ cookiecutter.project_slug | string_literal }}

if not re.fullmatch(r"[a-z][a-z0-9]*(-[a-z0-9]+)*", SLUG):
    sys.exit(
        f"project_slug {SLUG!r} is not a normalized package name. "
        "Fix: use lowercase letters, digits and single dashes, "
        "starting with a letter, such as 'my-service'.",
    )
