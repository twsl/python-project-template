import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
ROOT_WORKFLOW = REPOSITORY_ROOT / ".github/workflows/spec0.yaml"
GENERATED_WORKFLOW = REPOSITORY_ROOT / "project/.github/workflows/spec0.yaml.jinja"


class Spec0WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = ROOT_WORKFLOW.read_text()
        cls.generated = GENERATED_WORKFLOW.read_text()

    def test_root_workflow_creates_one_aggregated_pr(self) -> None:
        self.assertIn("create_pr: false", self.root)
        self.assertIn("update_devcontainer_variants.py", self.root)
        self.assertIn("sync_spec0.py --mode template --root .", self.root)
        self.assertLess(
            self.root.index("update_devcontainer_variants.py"),
            self.root.index("sync_spec0.py --mode template --root ."),
        )
        self.assertIn("uv lock", self.root)
        self.assertIn(".github/workflows/spec0.yaml", self.root)
        self.assertIn("project/.devcontainer/Dockerfile.jinja", self.root)
        self.assertIn("project/.devcontainer/devcontainer.json.jinja", self.root)
        self.assertIn(
            "project/.devcontainer/Dockerfile.jinja",
            self.root.split("Check for changes", 1)[1].split("Create or update PR", 1)[
                0
            ],
        )
        self.assertNotIn("update-devcontainer-variants.yaml", self.root)
        self.assertNotIn("devcontainers/template-update", self.root)
        self.assertEqual(self.root.count("runs-on:"), 1)
        self.assertEqual(self.root.count("Verify workflow update token"), 1)
        self.assertIn("token: ${{ secrets.PAT }}", self.root)

    def test_generated_workflow_synchronizes_and_commits_every_derived_path(
        self,
    ) -> None:
        self.assertIn("sync_spec0.py --mode generated", self.generated)
        self.assertNotIn(
            "pip install --disable-pip-version-check tomlkit", self.generated
        )
        for path in (
            ".copier-answers.yml",
            ".github/workflows/build.yaml",
            ".github/workflows/copier.yaml",
            ".github/workflows/docs.yaml",
            ".github/workflows/release.yaml",
            ".devcontainer/devcontainer.json",
        ):
            self.assertGreaterEqual(self.generated.count(path), 2, path)

    def test_both_workflows_require_workflow_update_token(self) -> None:
        self.assertIn("secrets.PAT", self.root)
        self.assertIn("secrets.PAT is required", self.root)
        self.assertIn("secrets.PAT is required", self.generated)


if __name__ == "__main__":
    unittest.main()
