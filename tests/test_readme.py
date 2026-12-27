"""The README's project tree must match what generation produces."""

from pathlib import Path
import tempfile
import unittest

from cookiecutter.main import cookiecutter

ROOT = Path(__file__).resolve().parents[1]
TREE_START = "<!-- generated-tree:start -->"
TREE_END = "<!-- generated-tree:end -->"
# Directories shown as one line: their many files would drown the layout.
COLLAPSED = {Path(".june/rules")}


def render_tree(project: Path) -> str:
    """Draw the generated files as a tree, like the `tree` command."""
    lines = [f"{project.name}/"]

    def walk(directory: Path, prefix: str) -> None:
        entries = sorted(directory.iterdir(), key=lambda entry: entry.name)
        for index, entry in enumerate(entries):
            last = index == len(entries) - 1
            name = f"{entry.name}/" if entry.is_dir() else entry.name
            lines.append(f"{prefix}{'└── ' if last else '├── '}{name}")
            if entry.is_dir() and entry.relative_to(project) not in COLLAPSED:
                walk(entry, prefix + ("    " if last else "│   "))

    walk(project, "")
    return "\n".join(lines)


def readme_tree() -> str:
    """Return the README's tree block without its `# comments`."""
    readme = (ROOT / "README.md").read_text()
    block = readme.split(TREE_START, 1)[1].split(TREE_END, 1)[0]
    lines = block.strip().removeprefix("```text").removesuffix("```")
    return "\n".join(
        line.split("  #", 1)[0].rstrip()
        for line in lines.strip("\n").splitlines()
    )


class ReadmeTreeTests(unittest.TestCase):
    """Generation is the oracle for the tree the README shows."""

    maxDiff = None

    def test_readme_tree_matches_a_default_generation(self):
        with tempfile.TemporaryDirectory() as output:
            project = Path(
                cookiecutter(
                    str(ROOT),
                    no_input=True,
                    output_dir=output,
                    default_config={"replay_dir": str(Path(output) / "replay")},
                )
            )
            self.assertEqual(
                readme_tree(),
                render_tree(project),
                "README.md's tree drifted from the generated project. Fix: "
                "update the block between the generated-tree markers.",
            )


if __name__ == "__main__":
    unittest.main()
