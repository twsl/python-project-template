from pathlib import Path

import yaml

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
ROOT_WORKFLOW = REPOSITORY_ROOT / ".github/workflows/spec0.yaml"


def test_root_workflow_creates_one_aggregated_pr() -> None:
    workflow = yaml.safe_load(ROOT_WORKFLOW.read_text())
    steps = workflow["jobs"]["update"]["steps"]
    steps_by_name = {step["name"]: step for step in steps if "name" in step}

    assert (
        steps_by_name["Update SPEC 0 dependency floors"]["with"]["create_pr"] is False
    )

    ordered_steps = (
        "Synchronize upstream dev container proposals",
        "Synchronize template Python settings",
        "Refresh uv lock",
        "Check for changes",
        "Create or update PR",
    )
    step_names = [step.get("name") for step in steps]
    assert [step_names.index(name) for name in ordered_steps] == sorted(
        step_names.index(name) for name in ordered_steps
    )

    token_step = steps_by_name["Verify workflow update token"]
    assert token_step["env"]["PAT"] == "${{ secrets.PAT }}"
    assert "secrets.PAT is required" in token_step["run"]

    create_pr = steps_by_name["Create or update PR"]
    assert create_pr["if"] == "steps.check_changes.outputs.has_changes == 'true'"
    assert create_pr["with"]["token"] == "${{ secrets.PAT }}"
    assert sum(step.get("name") == "Create or update PR" for step in steps) == 1
