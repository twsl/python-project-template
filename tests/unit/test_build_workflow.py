from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BUILD_WORKFLOW = REPOSITORY_ROOT / ".github/workflows/build.yaml"
COPIER_CONFIG = REPOSITORY_ROOT / "copier.yml"


def test_copier_stages_dynamic_version_file() -> None:
    copier_config = COPIER_CONFIG.read_text()

    assert (
        "      - --force\n"
        "      - src/{{ python_package_import_name }}/__about__.py" in copier_config
    )


def test_generated_project_validation_uses_stable_version_file() -> None:
    workflow = BUILD_WORKFLOW.read_text()

    preparation_step = workflow.split(
        "- name: Prepare generated project Git validation", 1
    )[1].split("- name: Install generated project dependencies", 1)[0]
    assert (
        "working-directory: ./dist${{ matrix.answers_variant == 'poetry' "
        "&& '-poetry' || '' }}" in preparation_step
    )
    assert "git add -f -A --" in preparation_step
    assert "':(exclude,glob)src/**/__about__.py'" not in preparation_step

    hook_step = workflow.split("- name: Run generated project hooks", 1)[1]
    assert "SKIP: pre-commit-update,${{" in hook_step
    assert "git restore" not in hook_step


def test_generated_project_jobs_preserve_the_full_build_matrix() -> None:
    workflow = BUILD_WORKFLOW.read_text()
    build_job = workflow.split("  build:\n", 1)[1].split("\n  template-tests:\n", 1)[0]
    template_tests_job = workflow.split("  template-tests:\n", 1)[1].split(
        "\n  test:\n", 1
    )[0]
    test_job = workflow.split("  test:\n", 1)[1]

    assert "matrix: &build-matrix" in build_job
    assert "runner: [ubuntu-latest, windows-latest]" in build_job
    assert 'answers_variant: ["uv", "poetry"]' in build_job

    for job in (template_tests_job, test_job):
        assert "matrix: *build-matrix" in job
        assert "runs-on: ${{ matrix.runner }}" in job
        assert "needs.build.outputs" not in job

    generated_project_path = (
        "./dist${{ matrix.answers_variant == 'poetry' && '-poetry' || '' }}"
    )
    assert f'files: "{generated_project_path}/.github/workflows/*.yaml"' in workflow
