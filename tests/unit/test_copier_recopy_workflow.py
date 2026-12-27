import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_TEMPLATE = (
    REPOSITORY_ROOT
    / "project/.github/workflows/{% if copier_auto_update %}copier.yaml{% endif %}.jinja"
)
UV_WORKFLOW = REPOSITORY_ROOT / "dist/.github/workflows/copier.yaml"
POETRY_WORKFLOW = REPOSITORY_ROOT / "dist-poetry/.github/workflows/copier.yaml"


class CopierRecopyWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = WORKFLOW_TEMPLATE.read_text()

    def test_template_runs_recopy_in_isolated_worktrees(self) -> None:
        self.assertIn("id: copier-recopy", self.template)
        self.assertIn("git worktree add --detach", self.template)
        self.assertIn(
            "copier recopy --trust -A --defaults --overwrite --vcs-ref=HEAD",
            self.template,
        )
        self.assertIn("copier-update-vs-recopy.patch", self.template)

    def test_template_falls_back_only_when_update_has_no_changes(self) -> None:
        self.assertIn(
            "steps.copier-recopy.outputs.update_has_changes == 'false'",
            self.template,
        )
        self.assertIn(
            "steps.copier-recopy.outputs.recopy_has_changes == 'true'",
            self.template,
        )
        self.assertIn("git apply --3way --index", self.template)

    def test_template_reports_artifact_and_sticky_pr_comment(self) -> None:
        self.assertIn("id: create-pr", self.template)
        self.assertIn("actions/upload-artifact@v7", self.template)
        self.assertIn("actions/github-script@v9", self.template)
        self.assertIn("copier-recopy-diff", self.template)
        self.assertIn("pull-request-number", self.template)

    def test_rendered_workflows_use_the_selected_package_manager(self) -> None:
        uv_text = UV_WORKFLOW.read_text()
        poetry_text = POETRY_WORKFLOW.read_text()

        self.assertIn('PACKAGE_MANAGER: "uv"', uv_text)
        self.assertIn("uv run copier recopy", uv_text)
        self.assertIn("Run uv lock", uv_text)

        self.assertIn('PACKAGE_MANAGER: "poetry"', poetry_text)
        self.assertIn("poetry run copier recopy", poetry_text)
        self.assertIn("Run poetry lock", poetry_text)


if __name__ == "__main__":
    unittest.main()
