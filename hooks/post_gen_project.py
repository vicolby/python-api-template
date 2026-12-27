"""Re-lock the dependencies when the project targets another Python.

The bundled uv.lock is resolved for Python 3.14. uv keeps its pinned
versions where they still resolve.
"""

import shutil
import subprocess
import sys

BUNDLED_LOCK_PYTHON = "3.14"
PYTHON_VERSION = "{{ cookiecutter.python_version }}"

if PYTHON_VERSION != BUNDLED_LOCK_PYTHON:
    uv = shutil.which("uv")
    if uv is None:
        sys.stderr.write(
            "warning: uv is not installed, so uv.lock still targets Python "
            f"{BUNDLED_LOCK_PYTHON}. Fix: install uv, then run `uv lock`.\n",
        )
    else:
        subprocess.run([uv, "lock"], check=True)
