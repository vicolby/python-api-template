"""The generated Dockerfile: what it must hold, checked without building it.

CI builds the image and runs it; these tests fail earlier, and name the
contract that was broken.
"""

from pathlib import Path
import re
import tempfile
import unittest

from cookiecutter.main import cookiecutter

ROOT = Path(__file__).resolve().parents[1]


class DockerfileTests(unittest.TestCase):
    """The image builds in stages, runs unprivileged and checks its health."""

    @classmethod
    def setUpClass(cls):
        cls.output = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.output.cleanup)
        cls.project = Path(
            cookiecutter(
                str(ROOT),
                no_input=True,
                output_dir=cls.output.name,
                extra_context={"project_name": "Cool_Orders Service"},
                default_config={
                    "replay_dir": str(Path(cls.output.name) / "replay")
                },
            )
        )
        cls.dockerfile = (cls.project / "Dockerfile").read_text()

    def instructions(self, name):
        """Return the arguments of each instruction of the Dockerfile."""
        text = re.sub(r"\\\n", " ", self.dockerfile)
        return re.findall(rf"^{name}\s+(.*)$", text, re.MULTILINE)

    def test_the_build_has_a_builder_and_a_runtime_stage(self):
        stages = [
            stage.split()[-1].lower() for stage in self.instructions("FROM")
        ]
        self.assertIn("builder", stages)
        self.assertEqual(stages[-1], "runtime")

    def test_dependencies_come_from_the_lock_without_dev_tools(self):
        self.assertIn("uv sync --locked", self.dockerfile)
        self.assertIn("UV_NO_DEV=1", self.dockerfile)
        self.assertNotIn("COPY . ", self.dockerfile)

    def test_the_service_does_not_run_as_root(self):
        users = self.instructions("USER")
        self.assertTrue(users)
        self.assertNotIn(users[-1].split(":")[0], {"root", "0"})

    def test_the_healthcheck_asks_liveness_not_the_database(self):
        (check,) = self.instructions("HEALTHCHECK")
        self.assertIn("/health/live", check)
        self.assertNotIn("/health/ready", check)

    def test_the_server_is_the_process_that_gets_sigterm(self):
        (command,) = self.instructions("CMD")
        self.assertTrue(command.startswith('["uvicorn"'), command)
        self.assertIn("--timeout-graceful-shutdown", command)

    def test_the_log_format_variable_is_the_one_the_settings_read(self):
        config = (self.project / "app/core/config.py").read_text()
        prefix = re.search(r'env_prefix="(\w+)"', config).group(1)
        self.assertEqual(prefix, "COOL_ORDERS_SERVICE_")
        self.assertIn(f"{prefix}LOG_FORMAT=json", self.dockerfile)

    def test_nothing_is_left_unrendered(self):
        self.assertNotIn("{{", self.dockerfile)
        self.assertNotIn("{%", self.dockerfile)

    def test_the_build_context_leaves_out_secrets_and_local_state(self):
        ignored = set(
            (self.project / ".dockerignore").read_text().splitlines()
        )
        for entry in (".git", ".venv", ".env", "tests", "**/__pycache__"):
            self.assertIn(entry, ignored)
        # The build needs these two, and nothing else of the project's root.
        for needed in ("pyproject.toml", "uv.lock"):
            self.assertNotIn(needed, ignored)

    def test_make_image_builds_the_dockerfile(self):
        makefile = (self.project / "Makefile").read_text()
        self.assertIn("docker build --tag cool-orders-service .", makefile)


if __name__ == "__main__":
    unittest.main()
