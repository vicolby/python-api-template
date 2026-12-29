"""The dependency and supply-chain checks of a generated project."""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml
from cookiecutter.main import cookiecutter

ROOT = Path(__file__).resolve().parents[1]
PINNED = re.compile(r"[^@\s]+@[0-9a-f]{40}")


def load(path: Path) -> dict:
    """Parse a YAML file; `on` is a boolean to YAML 1.1, which is fine."""
    return yaml.safe_load(path.read_text())


class SupplyChainTests(unittest.TestCase):
    """The generated interfaces must honor the documented security contracts."""

    @classmethod
    def setUpClass(cls):
        output = tempfile.TemporaryDirectory(dir=ROOT, prefix=".supply-chain-")
        cls.addClassCleanup(output.cleanup)
        cls.project = Path(
            cookiecutter(
                str(ROOT),
                no_input=True,
                output_dir=output.name,
                default_config={"replay_dir": str(Path(output.name) / "r")},
            )
        )

    def test_dependabot_updates_uv_and_actions_weekly_in_groups(self):
        config = load(self.project / ".github" / "dependabot.yml")
        updates = {u["package-ecosystem"]: u for u in config["updates"]}
        self.assertEqual({"uv", "github-actions"}, set(updates))
        for update in updates.values():
            self.assertEqual("weekly", update["schedule"]["interval"])
            self.assertTrue(update["groups"], "updates must be grouped")

    def test_make_audit_propagates_export_and_auditor_failures(self):
        """The README's failure contract rejects masked failures and skipped audits."""
        with tempfile.TemporaryDirectory(
            dir=ROOT, prefix=".audit-tools-"
        ) as output:
            tools = Path(output)
            scripts = {
                "uv": (
                    "#!/bin/sh\n"
                    'printf "%s\\n" "$@" > "$EXPORT_ARGS"\n'
                    'printf "review-package==1.0\\n"\n'
                    'exit "$EXPORT_STATUS"\n'
                ),
                "uvx": (
                    "#!/bin/sh\n"
                    'printf "%s\\n" "$@" > "$AUDITOR_ARGS"\n'
                    'cat > "$AUDITOR_INPUT"\n'
                    'exit "$AUDIT_STATUS"\n'
                ),
            }
            for name, script in scripts.items():
                executable = tools / name
                executable.write_text(script)
                executable.chmod(0o755)
            audit_file = self.project / "audit"
            audit_file.touch()
            self.addCleanup(audit_file.unlink)
            for export_status, audit_status in ((0, 0), (7, 0), (0, 9), (7, 9)):
                with self.subTest(export=export_status, audit=audit_status):
                    for name in (
                        "export-args",
                        "auditor-args",
                        "auditor-input",
                    ):
                        (tools / name).unlink(missing_ok=True)
                    result = subprocess.run(
                        ["make", "audit"],
                        check=False,
                        cwd=self.project,
                        env={
                            **os.environ,
                            "PATH": str(tools)
                            + os.pathsep
                            + os.environ["PATH"],
                            "EXPORT_STATUS": str(export_status),
                            "AUDIT_STATUS": str(audit_status),
                            "EXPORT_ARGS": str(tools / "export-args"),
                            "AUDITOR_ARGS": str(tools / "auditor-args"),
                            "AUDITOR_INPUT": str(tools / "auditor-input"),
                        },
                        capture_output=True,
                        text=True,
                        timeout=10,
                    )
                    self.assertEqual(
                        result.returncode == 0,
                        export_status == 0 and audit_status == 0,
                        result.stdout + result.stderr,
                    )
                    export_args = (
                        (tools / "export-args").read_text().splitlines()
                    )
                    self.assertEqual(export_args[0], "export")
                    self.assertIn("--locked", export_args)
                    audit_args = (
                        (tools / "auditor-args").read_text().splitlines()
                    )
                    self.assertRegex(
                        audit_args[0], r"^pip-audit==\d+\.\d+\.\d+$"
                    )
                    self.assertIn("--strict", audit_args)
                    self.assertEqual(
                        (tools / "auditor-input").read_text(),
                        "review-package==1.0\n",
                    )

    def test_ci_audits_on_every_run_including_the_schedule(self):
        workflow = load(self.project / ".github" / "workflows" / "ci.yml")
        steps = workflow["jobs"]["audit"]["steps"]
        self.assertIn("make audit", [step.get("run") for step in steps])
        self.assertNotIn("if", workflow["jobs"]["audit"])
        self.assertIn("schedule", workflow[True])

    def test_every_workflow_action_is_pinned_to_a_commit(self):
        """The supply-chain policy requires immutable refs, in any YAML style."""
        for project in (ROOT, self.project):
            for workflow in (project / ".github" / "workflows").iterdir():
                if workflow.suffix not in {".yml", ".yaml"}:
                    continue
                for job_name, job in load(workflow)["jobs"].items():
                    for action in (job, *job.get("steps", [])):
                        if "uses" in action:
                            with self.subTest(workflow=workflow, job=job_name):
                                self.assertIsNotNone(
                                    PINNED.fullmatch(action["uses"])
                                )

    def test_secret_scanning_hook_runs_locally(self):
        config = load(self.project / ".pre-commit-config.yaml")
        hooks = {
            hook["id"] for repo in config["repos"] for hook in repo["hooks"]
        }
        self.assertIn("gitleaks", hooks)


class TemplateRepositoryTests(unittest.TestCase):
    """The template repository applies the same checks to itself."""

    def test_dependabot_updates_the_workflow_actions_weekly(self):
        config = load(ROOT / ".github" / "dependabot.yml")
        [update] = config["updates"]
        self.assertEqual("github-actions", update["package-ecosystem"])
        self.assertEqual("weekly", update["schedule"]["interval"])
        self.assertTrue(update["groups"])

    def test_ci_audits_the_generated_project_in_the_required_job(self):
        workflow = load(ROOT / ".github" / "workflows" / "ci.yml")
        job = workflow["jobs"]["generated-project"]
        self.assertEqual("generated project (Python 3.14)", job["name"])
        self.assertIn("make audit", [step.get("run") for step in job["steps"]])


if __name__ == "__main__":
    unittest.main()
