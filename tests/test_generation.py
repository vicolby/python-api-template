"""Cookiecutter's emitted metadata and HTTP application contracts."""

import json
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest

from cookiecutter.exceptions import FailedHookException
from cookiecutter.main import cookiecutter

ROOT = Path(__file__).resolve().parents[1]


class GenerationTests(unittest.TestCase):
    """Input text must survive generation and reach consumers literally."""

    def setUp(self):
        self.output = tempfile.TemporaryDirectory(
            dir=ROOT, prefix=".generation-"
        )
        self.addCleanup(self.output.cleanup)
        self.cookiecutter_config = {
            "replay_dir": str(Path(self.output.name) / "replay")
        }

    def test_special_characters_reach_metadata_and_openapi(self):
        """Caller-supplied text is the oracle; quoting or escape loss fails."""
        context = {
            "project_slug": "literal-check",
            "project_name": 'Name\\title "quoted" café 😀',
            "project_description": 'Handles "notes" \\ paths\nSecond line\t\x00\x7f 😀',
            "author_name": 'An "Author" \\ café\nName',
            "author_email": 'quoted"\\name@example.com',
        }
        project = Path(
            cookiecutter(
                str(ROOT),
                no_input=True,
                output_dir=self.output.name,
                extra_context=context,
                default_config=self.cookiecutter_config,
            )
        )
        metadata = tomllib.loads((project / "pyproject.toml").read_text())[
            "project"
        ]
        self.assertEqual(
            metadata["description"], context["project_description"]
        )
        self.assertEqual(
            metadata["authors"],
            [
                {
                    "name": context["author_name"],
                    "email": context["author_email"],
                }
            ],
        )
        result = subprocess.run(
            [
                "uv",
                "run",
                "--locked",
                "python",
                "-c",
                """
import json
import app
from fastapi.testclient import TestClient
from app.main import create_app
with TestClient(create_app()) as client:
    response = client.get("/openapi.json")
    response.raise_for_status()
    print(json.dumps({"title": response.json()["info"]["title"], "doc": app.__doc__}))
""",
            ],
            cwd=project,
            text=True,
            capture_output=True,
            check=True,
        )
        actual = json.loads(result.stdout)
        self.assertEqual(actual["title"], context["project_name"])
        self.assertEqual(
            actual["doc"],
            (
                context["project_name"] + ": " + context["project_description"]
            ).expandtabs(),
        )
        subprocess.run(
            ["uv", "run", "--locked", "pytest", "tests/test_main.py"],
            cwd=project,
            text=True,
            capture_output=True,
            check=True,
        )

    def test_invalid_slug_is_rejected_by_the_hook(self):
        """The documented normalized-name contract rejects quoted slugs."""
        with self.assertRaises(FailedHookException):
            cookiecutter(
                str(ROOT),
                no_input=True,
                output_dir=self.output.name,
                extra_context={"project_slug": 'invalid"slug'},
                default_config=self.cookiecutter_config,
            )


if __name__ == "__main__":
    unittest.main()
