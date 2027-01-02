from pathlib import Path

import yaml

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BUILD_WORKFLOW = REPOSITORY_ROOT / ".github/workflows/build.yaml"
COPIER_CONFIG = REPOSITORY_ROOT / "copier.yml"


def load_workflow() -> dict:
    return yaml.safe_load(BUILD_WORKFLOW.read_text())


def steps_by_name(job: dict) -> dict[str, dict]:
    return {step["name"]: step for step in job["steps"] if "name" in step}


def test_generated_project_validation_rejects_hook_changes() -> None:
    test_steps = steps_by_name(load_workflow()["jobs"]["test"])
    preparation_step = test_steps["Prepare generated project Git validation"]
    assert "matrix.answers_variant" in preparation_step["working-directory"]

    preparation_run = preparation_step["run"]
    normal_add = preparation_run.index("git add -A -- .")
    force_add = preparation_run.index("git add --force -- src/*/__about__.py")
    commit = preparation_run.index('git commit -qm "CI generated project validation"')
    ignore_changes = preparation_run.index(
        "git update-index --assume-unchanged -- src/*/__about__.py"
    )
    assert normal_add < force_add < commit < ignore_changes
    assert "git add -f -A" not in preparation_run

    hook_step = test_steps["Run generated project hooks"]
    assert "git diff --exit-code" in hook_step["run"]


def test_build_adds_poetry_virtualenv_to_path_before_hooks() -> None:
    test_steps = steps_by_name(load_workflow()["jobs"]["test"])
    install_step = test_steps["Install generated project dependencies"]
    path_step = test_steps["Add Poetry virtual environment to path"]
    hook_step = test_steps["Run generated project hooks"]

    test_runs = list(test_steps)
    assert (
        test_runs.index("Install generated project dependencies")
        < test_runs.index("Add Poetry virtual environment to path")
        < test_runs.index("Run generated project hooks")
    )
    assert path_step["if"] == "matrix.answers_variant == 'poetry'"
    assert path_step["working-directory"] == install_step["working-directory"]
    assert "poetry env info --path)/Scripts" in path_step["run"]
    assert "poetry env info --path)/bin" in path_step["run"]
    assert "GITHUB_PATH" in path_step["run"]


def test_build_normalizes_dynamic_about_line_endings_before_hooks() -> None:
    test_steps = steps_by_name(load_workflow()["jobs"]["test"])
    build_step = test_steps["Build generated project"]
    normalize_step = test_steps["Normalize generated version file line endings"]
    hook_step = test_steps["Run generated project hooks"]

    test_runs = list(test_steps)
    assert (
        test_runs.index("Build generated project")
        < test_runs.index("Normalize generated version file line endings")
        < test_runs.index("Run generated project hooks")
    )
    assert "__about__.py" in normalize_step["run"]
    assert 'replace(b"\\r\\n", b"\\n")' in normalize_step["run"]
    assert normalize_step["working-directory"] == build_step["working-directory"]


def test_copier_ignores_dynamic_about_changes_after_initial_stage() -> None:
    tasks = yaml.safe_load(COPIER_CONFIG.read_text())["_tasks"]
    about_tasks = [
        task for task in tasks if "__about__.py" in " ".join(task["command"])
    ]
    about_path = "src/{{ python_package_import_name }}/__about__.py"

    assert [task["command"] for task in about_tasks] == [
        ["git", "add", "--force", about_path],
        ["git", "update-index", "--assume-unchanged", "--", about_path],
    ]
    assert all(
        task["when"] == "{{ _copier_operation == 'copy' }}" for task in about_tasks
    )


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
    assert lint_step["if"] == "runner.os == 'Linux'"
    assert lint_step["timeout-minutes"] == 10
    assert "matrix.answers_variant" in lint_step["with"]["files"]
    assert lint_step["with"]["files"].endswith("*.yaml")
    assert lint_step["with"]["shellcheck"] is False
    assert lint_step["with"]["pyflakes"] is False
    assert lint_step["with"]["fail-on-error"] is True
