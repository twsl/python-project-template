import subprocess
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def repository_root() -> Path:
    return Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def answer_fixtures(repository_root: Path) -> Path:
    return repository_root / ".github/assets"


@pytest.fixture(
    params=(
        pytest.param(
            ("uv", "dist"),
            id="uv",
            marks=pytest.mark.uv,
        ),
        pytest.param(
            ("poetry", "dist-poetry"),
            id="poetry",
            marks=pytest.mark.poetry,
        ),
    ),
)
def copier_variant(
    request: pytest.FixtureRequest,
    repository_root: Path,
    answer_fixtures: Path,
) -> tuple[str, Path, Path]:
    package_manager, destination_name = request.param
    return (
        str(package_manager),
        answer_fixtures / f".copier-answers-{package_manager}.yml",
        repository_root / str(destination_name),
    )


@pytest.fixture
def rendered_workflow(
    copier_variant: tuple[str, Path, Path],
    tmp_path: Path,
    repository_root: Path,
) -> tuple[str, str]:
    package_manager, answers_file, destination = copier_variant
    workflow_path = destination / ".github/workflows/copier.yaml"
    if workflow_path.is_file():
        return package_manager, workflow_path.read_text()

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
    return package_manager, workflow_path.read_text()


def test_rendered_workflows_use_the_selected_package_manager(
    rendered_workflow: tuple[str, str],
) -> None:
    package_manager, workflow = rendered_workflow

    if package_manager == "uv":
        recopy_command = "uv run copier recopy"
        lock_step = "Run uv lock"
    else:
        recopy_command = "poetry run copier recopy"
        lock_step = "Run poetry lock"

    assert f'PACKAGE_MANAGER: "{package_manager}"' in workflow
    assert recopy_command in workflow
    assert lock_step in workflow
