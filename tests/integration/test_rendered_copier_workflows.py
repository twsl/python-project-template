import subprocess
from pathlib import Path

import pytest
import yaml


@pytest.fixture(scope="module")
def repository_root() -> Path:
    return Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def answer_fixtures(repository_root: Path) -> Path:
    return repository_root / ".github/assets"


@pytest.fixture(
    params=(
        pytest.param(
            ("uv", "dist", "20 4 * * *"),
            id="uv",
            marks=pytest.mark.uv,
        ),
        pytest.param(
            ("poetry", "dist-poetry", "20 4 * * 1"),
            id="poetry",
            marks=pytest.mark.poetry,
        ),
    ),
)
def copier_variant(
    request: pytest.FixtureRequest,
    repository_root: Path,
    answer_fixtures: Path,
) -> tuple[str, Path, Path, str]:
    package_manager, destination_name, expected_cron = request.param
    return (
        str(package_manager),
        answer_fixtures / f".copier-answers-{package_manager}.yml",
        repository_root / str(destination_name),
        str(expected_cron),
    )


@pytest.fixture
def rendered_project(
    copier_variant: tuple[str, Path, Path, str],
    tmp_path: Path,
    repository_root: Path,
) -> tuple[str, Path, str]:
    package_manager, answers_file, destination, expected_cron = copier_variant
    if destination.is_dir():
        return package_manager, destination, expected_cron

    destination = tmp_path / package_manager
    result = subprocess.run(
        [
            "copier",
            "copy",
            str(repository_root),
            str(destination),
            "--trust",
            "--defaults",
            "--data-file",
            str(answers_file),
            "--force",
            "--vcs-ref=HEAD",
        ],
        check=False,
        cwd=repository_root,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    return package_manager, destination, expected_cron


@pytest.fixture
def rendered_workflow(
    rendered_project: tuple[str, Path, str],
) -> tuple[str, str, str]:
    package_manager, destination, expected_cron = rendered_project
    workflow = destination / ".github/workflows/copier.yaml"
    return package_manager, workflow.read_text(), expected_cron


def test_rendered_workflows_use_the_selected_package_manager(
    rendered_workflow: tuple[str, str, str],
) -> None:
    package_manager, workflow, expected_cron = rendered_workflow

    if package_manager == "uv":
        recopy_command = "uv run copier recopy"
        lock_step = "Run uv lock"
    else:
        recopy_command = "poetry run copier recopy"
        lock_step = "Run poetry lock"

    assert f'PACKAGE_MANAGER: "{package_manager}"' in workflow
    assert recopy_command in workflow
    assert lock_step in workflow
    assert f'cron: "{expected_cron}"' in workflow


def test_rendered_build_workflow_contains_docs_pipeline(
    rendered_project: tuple[str, Path, str],
) -> None:
    package_manager, destination, _ = rendered_project
    workflow = (destination / ".github/workflows/build.yaml").read_text()

    assert "  build-docs:" in workflow
    assert "    needs: build-and-test" in workflow
    assert "  deploy-docs:" in workflow
    assert "    needs: build-docs" in workflow
    assert "    if: github.ref == 'refs/heads/main'" in workflow
    download_step = workflow.split("- name: Download Artifacts", 1)[1].split(
        "- name: Upload artifact", 1
    )[0]
    assert "name: ${{ env.artifacts-name }}" in download_step
    assert "zensical build --clean --strict" in workflow
    assert not (destination / ".github/workflows/docs.yaml").exists()

    if package_manager == "uv":
        assert "run: uv run zensical build --clean --strict" in workflow
        assert "run: poetry run zensical build --clean --strict" not in workflow
    else:
        assert "run: poetry run zensical build --clean --strict" in workflow
        assert "run: uv run zensical build --clean --strict" not in workflow


def test_rendered_build_workflow_omits_docs_jobs_when_disabled(
    copier_variant: tuple[str, Path, Path, str],
    tmp_path: Path,
    repository_root: Path,
) -> None:
    package_manager, source_answers_file, _, _ = copier_variant
    answers = yaml.safe_load(source_answers_file.read_text())
    answers["include_docs"] = False
    answers["include_notebooks"] = False
    answers_file = tmp_path / f"answers-{package_manager}.yml"
    answers_file.write_text(yaml.safe_dump(answers, sort_keys=False))
    destination = tmp_path / f"without-docs-{package_manager}"

    result = subprocess.run(
        [
            "copier",
            "copy",
            str(repository_root),
            str(destination),
            "--trust",
            "--defaults",
            "--data-file",
            str(answers_file),
            "--force",
            "--vcs-ref=HEAD",
        ],
        check=False,
        cwd=repository_root,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    workflow = (destination / ".github/workflows/build.yaml").read_text()
    assert "  build-docs:" not in workflow
    assert "  deploy-docs:" not in workflow
    assert "  artifacts-name: docs" not in workflow
    assert not (destination / ".github/workflows/docs.yaml").exists()
