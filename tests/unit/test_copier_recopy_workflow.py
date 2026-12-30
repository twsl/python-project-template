from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def repository_root() -> Path:
    return Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def workflow_path(repository_root: Path) -> Path:
    copier_file_name = "{% if copier_auto_update %}copier.yaml{% endif %}.jinja"
    return repository_root / f"project/.github/workflows/{copier_file_name}"


@pytest.fixture(scope="module")
def workflow_template(workflow_path: Path) -> str:
    if not workflow_path.is_file():
        pytest.fail(f"Workflow template not found: {workflow_path}")

    return workflow_path.read_text()


def test_template_runs_recopy_in_isolated_worktrees(workflow_template: str) -> None:
    assert "id: copier-recopy" in workflow_template
    assert "git worktree add --detach" in workflow_template
    assert (
        "copier recopy --trust -A --defaults --overwrite --vcs-ref=HEAD"
        in workflow_template
    )
    assert "copier-update-vs-recopy.patch" in workflow_template


def test_template_falls_back_only_when_update_has_no_changes(
    workflow_template: str,
) -> None:
    assert (
        "steps.copier-recopy.outputs.update_has_changes == 'false'" in workflow_template
    )
    assert (
        "steps.copier-recopy.outputs.recopy_has_changes == 'true'" in workflow_template
    )
    assert "git apply --3way --index" in workflow_template


def test_template_reports_artifact_and_sticky_pr_comment(
    workflow_template: str,
) -> None:
    assert "id: create-pr" in workflow_template
    assert "actions/upload-artifact@v7" in workflow_template
    assert "actions/github-script@v9" in workflow_template
    assert "copier-recopy-diff" in workflow_template
    assert "pull-request-number" in workflow_template
