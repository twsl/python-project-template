from pathlib import Path

import yaml

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BUILD_WORKFLOW = REPOSITORY_ROOT / ".github/workflows/build.yaml"


def load_workflow() -> dict:
    return yaml.safe_load(BUILD_WORKFLOW.read_text())


def steps_by_name(job: dict) -> dict[str, dict]:
    return {step["name"]: step for step in job["steps"] if "name" in step}


def test_generated_project_validation_rejects_hook_changes() -> None:
    test_steps = steps_by_name(load_workflow()["jobs"]["test"])
    preparation_step = test_steps["Prepare generated project Git validation"]
    assert "matrix.answers_variant" in preparation_step["working-directory"]
    assert "git add" in preparation_step["run"]

    hook_step = test_steps["Run generated project hooks"]
    assert "git diff --exit-code" in hook_step["run"]


def test_generated_project_jobs_preserve_the_full_build_matrix() -> None:
    jobs = load_workflow()["jobs"]
    build_job = jobs["build"]
    unit_tests_job = jobs["unit-tests"]
    template_tests_job = jobs["template-tests"]
    test_job = jobs["test"]
    build_matrix = build_job["strategy"]["matrix"]

    assert "matrix" not in unit_tests_job.get("strategy", {})
    unit_test_run = steps_by_name(unit_tests_job)["Run unit tests"]["run"]
    assert "pytest" in unit_test_run
    assert "tests/unit" in unit_test_run

    assert len(build_matrix["runner"]) > 1
    assert set(build_matrix["answers_variant"]) == {"uv", "poetry"}
    template_test_run = steps_by_name(template_tests_job)["Run template tests"]["run"]
    assert "pytest" in template_test_run
    assert "tests/integration" in template_test_run
    assert "--answers-variant ${{ matrix.answers_variant }}" in template_test_run

    for job in (template_tests_job, test_job):
        assert job["strategy"]["matrix"] == build_matrix
        assert job["runs-on"] == "${{ matrix.runner }}"
        assert job["needs"] == "build"

    lint_step = steps_by_name(test_job)["Lint generated GitHub Actions workflows"]
    assert "matrix.answers_variant" in lint_step["with"]["files"]
    assert lint_step["with"]["files"].endswith("*.yaml")
