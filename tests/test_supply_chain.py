"""The dependency and supply-chain checks of a generated project."""

from pathlib import Path
import re
import tempfile
import unittest

from cookiecutter.main import cookiecutter
import yaml

ROOT = Path(__file__).resolve().parents[1]
ACTION_USE = re.compile(r"^\s*(?:-\s+)?uses:\s*(?P<ref>\S+)", re.MULTILINE)
PINNED = re.compile(r"[^@\s]+@[0-9a-f]{40}")


def load(path: Path) -> dict:
    """Parse a YAML file; `on` is a boolean to YAML 1.1, which is fine."""
    return yaml.safe_load(path.read_text())


class SupplyChainTests(unittest.TestCase):
    """Generation is the oracle: the files a project starts with."""

    @classmethod
    def setUpClass(cls):
        output = tempfile.TemporaryDirectory()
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

    def test_nothing_merges_dependabot_pull_requests_automatically(self):
        for workflow in (self.project / ".github" / "workflows").glob("*.yml"):
            text = workflow.read_text()
            self.assertNotIn("dependabot/fetch-metadata", text)
            self.assertNotIn("gh pr merge", text)
            self.assertNotIn("--auto", text)

    def test_make_audit_checks_the_lock_with_pip_audit(self):
        makefile = (self.project / "Makefile").read_text()
        recipe = re.search(r"^audit:.*\n((?:\t.*\n)+)", makefile, re.MULTILINE)
        self.assertIsNotNone(recipe, "Makefile needs an audit target")
        self.assertIn("uv export --locked", recipe[1])
        self.assertIn("pip-audit==", recipe[1])
        self.assertIn("pipefail", recipe[1], "a failed export must fail")
        self.assertRegex(makefile, r"^\.PHONY:.*\baudit\b")

    def test_ci_audits_on_every_run_including_the_schedule(self):
        workflow = load(self.project / ".github" / "workflows" / "ci.yml")
        steps = workflow["jobs"]["audit"]["steps"]
        self.assertIn("make audit", [step.get("run") for step in steps])
        self.assertNotIn("if", workflow["jobs"]["audit"])
        self.assertIn("schedule", workflow[True])

    def test_every_workflow_action_is_pinned_to_a_commit(self):
        for workflow in (self.project / ".github" / "workflows").glob("*.yml"):
            for match in ACTION_USE.finditer(workflow.read_text()):
                self.assertRegex(match["ref"], PINNED, workflow.name)

    def test_secret_scanning_hook_runs_locally(self):
        config = load(self.project / ".pre-commit-config.yaml")
        hooks = {
            hook["id"] for repo in config["repos"] for hook in repo["hooks"]
        }
        self.assertIn("gitleaks", hooks)

    def test_readme_documents_the_checks(self):
        readme = (self.project / "README.md").read_text()
        for needle in ("## Dependency security", "make audit", "Dependabot"):
            self.assertIn(needle, readme)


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
