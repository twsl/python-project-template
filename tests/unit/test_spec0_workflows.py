import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
ROOT_WORKFLOW = REPOSITORY_ROOT / ".github/workflows/spec0.yaml"


class Spec0WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = ROOT_WORKFLOW.read_text()

    def test_root_workflow_creates_one_aggregated_pr(self) -> None:
        self.assertIn("create_pr: false", self.root)
        self.assertLess(
            self.root.index("update_devcontainer_variants.py"),
            self.root.index("sync_spec0.py --mode template --root ."),
        )
        self.assertEqual(self.root.count("run: uv lock"), 1)
        self.assertEqual(self.root.count("name: Create or update PR"), 1)
        self.assertIn("token: ${{ secrets.PAT }}", self.root)
        self.assertIn("secrets.PAT is required", self.root)

        change_detection = self.root.split("- name: Check for changes", 1)[1].split(
            "- name: Create or update PR", 1
        )[0]
        for path in (
            "pyproject.toml",
            "uv.lock",
            "copier.yml",
            "README.md",
            "project/.devcontainer/Dockerfile.jinja",
            "project/.devcontainer/devcontainer.json.jinja",
            ".github/assets",
            ".github/workflows",
        ):
            self.assertIn(path, change_detection)

        create_pr = self.root.split("- name: Create or update PR", 1)[1]
        for path in (
            "pyproject.toml",
            "uv.lock",
            "copier.yml",
            "README.md",
            "project/.devcontainer/Dockerfile.jinja",
            "project/.devcontainer/devcontainer.json.jinja",
            ".github/assets/.copier-answers-uv.yml",
            ".github/assets/.copier-answers-poetry.yml",
            ".github/workflows/spec0.yaml",
            ".github/workflows/build.yaml",
        ):
            self.assertIn(path, create_pr)


if __name__ == "__main__":
    unittest.main()
