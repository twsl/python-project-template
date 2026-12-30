from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BUILD_WORKFLOW = REPOSITORY_ROOT / ".github/workflows/build.yaml"


def test_generated_project_validation_ignores_expected_version_changes() -> None:
    workflow = BUILD_WORKFLOW.read_text()

    preparation_step = workflow.split(
        "- name: Prepare generated project Git validation", 1
    )[1].split("- name: Install generated project dependencies", 1)[0]
    assert "':(exclude,glob)src/**/__about__.py'" in preparation_step

    hook_step = workflow.split("- name: Run generated project hooks", 1)[1]
    assert "SKIP: pre-commit-update,${{" in hook_step
    assert "git restore" not in hook_step
