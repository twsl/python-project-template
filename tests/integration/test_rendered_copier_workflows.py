import subprocess
import tomllib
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
    assert 'git worktree add --detach "$UPDATE_DIR"' in workflow
    assert 'git worktree add --detach "$RECOPY_DIR"' in workflow
    assert (
        "steps.copier-recopy.outputs.update_has_changes == 'false' && "
        "steps.copier-recopy.outputs.recopy_has_changes == 'true'" in workflow
    )
    assert 'git apply --3way --index "$RUNNER_TEMP/copier-recopy.patch"' in workflow
    assert "copier-diff-artifacts" in workflow
    assert "copier-recopy-comment.md" in workflow
    assert "pull-request-number" in workflow
    assert lock_step in workflow
    assert f'cron: "{expected_cron}"' in workflow


def test_rendered_spec0_workflow_synchronizes_selected_package_manager(
    rendered_project: tuple[str, Path, str],
) -> None:
    package_manager, destination, _ = rendered_project
    workflow = yaml.safe_load(
        (destination / ".github/workflows/spec0.yaml").read_text()
    )
    steps = {
        step["name"]: step
        for step in workflow["jobs"]["update"]["steps"]
        if "name" in step
    }

    assert (
        "python .github/scripts/sync_spec0.py --mode generated"
        in steps["Synchronize generated Python settings"]["run"]
    )
    token_step = steps["Verify workflow update token"]
    assert token_step["env"]["PAT"] == "${{ secrets.PAT }}"
    assert "secrets.PAT is required" in token_step["run"]
    assert steps["Update SPEC 0 dependency floors"]["with"]["create_pr"] is False

    display_name = "Poetry" if package_manager == "poetry" else "uv"
    assert steps[f"Refresh {display_name} lock"]["run"] == f"{package_manager} lock"

    derived_paths = {
        "pyproject.toml",
        ".copier-answers.yml",
        ".github/workflows/build.yaml",
        ".github/workflows/copier.yaml",
        ".github/workflows/release.yaml",
        ".devcontainer/devcontainer.json",
    }
    check_run = steps["Check for changes"]["run"]
    watched_paths = set()
    for line in check_run.splitlines():
        candidate = line.strip().removesuffix("\\").strip().split(" | ", 1)[0]
        if candidate in derived_paths | {"uv.lock", "poetry.lock"}:
            watched_paths.add(candidate)
    assert watched_paths == derived_paths | {"uv.lock", "poetry.lock"}

    create_pr = steps["Create or update PR"]
    added_paths = set(create_pr["with"]["add-paths"].split())
    assert added_paths == derived_paths | {"**/*.lock"}
    assert ".github/workflows/docs.yaml" not in watched_paths | added_paths
    assert create_pr["with"]["token"] == "${{ secrets.PAT }}"


def test_rendered_project_tracks_dynamic_version_file(
    rendered_project: tuple[str, Path, str],
) -> None:
    _, destination, _ = rendered_project
    version_files = list((destination / "src").glob("*/__about__.py"))

    assert len(version_files) == 1
    relative_path = version_files[0].relative_to(destination).as_posix()
    result = subprocess.run(
        ["git", "ls-files", "--error-unmatch", relative_path],
        check=False,
        cwd=destination,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"


def test_rendered_build_workflow_uses_shared_setup_and_separate_docs(
    rendered_project: tuple[str, Path, str],
) -> None:
    package_manager, destination, _ = rendered_project
    build_workflow = (destination / ".github/workflows/build.yaml").read_text()
    docs_workflow = (destination / ".github/workflows/docs.yaml").read_text()
    setup_action = (
        destination / ".github/actions/setup-python-project/action.yml"
    ).read_text()
    copier_workflow = (destination / ".github/workflows/copier.yaml").read_text()
    release_workflow = (destination / ".github/workflows/release.yaml").read_text()
    pyproject = (destination / "pyproject.toml").read_text()
    zensical = tomllib.loads((destination / "zensical.toml").read_text())
    readme = (destination / "README.md").read_text()
    pyproject_data = tomllib.loads(pyproject)
    project_urls = pyproject_data["project"]["urls"]
    docs_dependencies = pyproject_data["dependency-groups"]["docs"]
    docs_config = zensical["project"]

    assert project_urls == {
        "homepage": "https://pages.test.ghe.com/twsl/example-project",
        "repository": "https://test.ghe.com/twsl/example-project",
        "documentation": "https://pages.test.ghe.com/twsl/example-project",
    }
    for dependency in ("zensical", "mkdocstrings-python", "nbconvert", "jupytext"):
        assert any(item.startswith(dependency) for item in docs_dependencies)
    for dependency in ("mkdocs>=", "mkdocs-material", "mkapi"):
        assert all(not item.startswith(dependency) for item in docs_dependencies)
    assert docs_config["site_dir"] == "_build"
    assert docs_config["edit_uri"] == "edit/main/docs/"
    assert {"Examples": "notebooks/index.md"} in docs_config["nav"]
    assert docs_config["theme"]["variant"] == "classic"
    assert {"api-autonav", "gh-admonitions", "mkdocs-jupyter"} <= set(
        docs_config["plugins"]
    )
    assert "mkapi" not in docs_config["plugins"]
    assert "awesome-nav" not in docs_config["plugins"]
    assert build_workflow.count("uses: ./.github/actions/setup-python-project") == 2
    assert "  build-docs:" in build_workflow
    assert "  deploy-docs:" not in build_workflow
    build_docs_job = build_workflow.split("  build-docs:", 1)[1]
    assert "zensical build --clean --strict" in build_docs_job
    assert "name: docs" in build_docs_job
    assert "path: ./_build/" in build_docs_job

    assert "on:\n  workflow_run:" in docs_workflow
    assert "      - Build" in docs_workflow
    assert "      - completed" in docs_workflow
    assert '      - "main"' in docs_workflow
    assert "  workflow_dispatch:" not in docs_workflow
    assert "  push:" not in docs_workflow
    assert "  pull_request:" not in docs_workflow
    assert "build_run_id" not in docs_workflow
    assert "  deploy-docs:" in docs_workflow
    assert "github.event.workflow_run.head_branch == 'main'" in docs_workflow
    assert "github.event.workflow_run.conclusion == 'success'" in docs_workflow
    assert "  build-docs:" not in docs_workflow
    assert "  detect-docs-changes:" not in docs_workflow
    assert "zensical build --clean --strict" not in docs_workflow
    assert 'run.path !== ".github/workflows/build.yaml"' in docs_workflow
    assert "run.head_branch !== process.env.PRIMARY_BRANCH" in docs_workflow
    assert '!["push", "workflow_dispatch"].includes(run.event)' in docs_workflow
    assert "run.head_sha !== branch.commit.sha" in docs_workflow
    assert "actions: read" in docs_workflow
    assert "cancel-in-progress: false" in docs_workflow
    assert "actions/checkout" not in docs_workflow

    download_step = docs_workflow.split("- name: Download Build artifact", 1)[1].split(
        "- name: Upload Pages artifact", 1
    )[0]
    assert "name: docs" in download_step
    assert "path: ${{ runner.temp }}/docs-artifact" in download_step
    assert "github-token: ${{ github.token }}" in download_step
    assert "run-id: ${{ github.event.workflow_run.id }}" in download_step
    assert (
        "actions/workflows/docs.yaml/badge.svg?branch=main&event=workflow_run" in readme
    )

    if package_manager == "uv":
        assert "uses: astral-sh/setup-uv@v7" in setup_action
        assert "uses: snok/install-poetry@v1" not in setup_action
        assert "run: uv sync --all-groups --all-extras" in setup_action
        assert "--frozen" not in setup_action
        assert "--frozen" not in copier_workflow
        assert "--frozen" not in release_workflow
        assert "run: uv run zensical build --clean --strict" in build_workflow
        assert "run: poetry run zensical build --clean --strict" not in build_workflow
        assert '"ty>=1.5.0"' in pyproject
    else:
        assert "uses: snok/install-poetry@v1" in setup_action
        assert "uses: astral-sh/setup-uv@v7" not in setup_action
        assert "run: poetry run zensical build --clean --strict" in build_workflow
        assert "run: uv run zensical build --clean --strict" not in build_workflow
        assert '"pyright[nodejs]>=1.1.414"' in pyproject


def test_rendered_docs_without_notebooks_use_primary_branch(
    copier_variant: tuple[str, Path, Path, str],
    tmp_path: Path,
    repository_root: Path,
) -> None:
    package_manager, source_answers_file, _, _ = copier_variant
    answers = yaml.safe_load(source_answers_file.read_text())
    answers["include_docs"] = True
    answers["include_notebooks"] = False
    answers["primary_branch"] = "trunk"
    answers_file = tmp_path / f"without-notebooks-answers-{package_manager}.yml"
    answers_file.write_text(yaml.safe_dump(answers, sort_keys=False))
    destination = tmp_path / f"docs-without-notebooks-{package_manager}"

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
    docs_workflow = (destination / ".github/workflows/docs.yaml").read_text()
    zensical = (destination / "zensical.toml").read_text()
    pyproject = (destination / "pyproject.toml").read_text()
    readme = (destination / "README.md").read_text()

    assert (destination / "docs/index.md").exists()
    assert not (destination / "docs/notebooks").exists()
    assert '      - "trunk"' in docs_workflow
    assert "github.event.workflow_run.head_branch == 'trunk'" in docs_workflow
    assert 'PRIMARY_BRANCH: "trunk"' in docs_workflow
    assert 'edit_uri = "edit/trunk/docs/"' in zensical
    assert '"Examples" = "notebooks/index.md"' not in zensical
    assert "[project.plugins.mkdocs-jupyter]" not in zensical
    assert "\ndocs = [" in pyproject
    assert '"zensical>=' in pyproject
    for dependency in (
        "ipykernel",
        "ipywidgets",
        "ipython",
        "jupytext",
        "nbconvert",
    ):
        assert dependency not in pyproject
    assert (
        "actions/workflows/docs.yaml/badge.svg?branch=trunk&event=workflow_run"
        in readme
    )


def test_rendered_project_urls_use_github_pages(
    copier_variant: tuple[str, Path, Path, str],
    tmp_path: Path,
    repository_root: Path,
) -> None:
    package_manager, source_answers_file, _, _ = copier_variant
    answers = yaml.safe_load(source_answers_file.read_text())
    answers["include_docs"] = True
    answers["repository_provider"] = "github.com"
    answers_file = tmp_path / f"github-pages-answers-{package_manager}.yml"
    answers_file.write_text(yaml.safe_dump(answers, sort_keys=False))
    destination = tmp_path / f"github-pages-{package_manager}"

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
    pyproject = (destination / "pyproject.toml").read_text()
    project_urls = tomllib.loads(pyproject)["project"]["urls"]
    assert project_urls == {
        "homepage": "https://twsl.github.io/example-project/",
        "repository": "https://github.com/twsl/example-project",
        "documentation": "https://twsl.github.io/example-project/",
    }


@pytest.mark.parametrize(
    ("include_docs", "homepage_url", "expected_urls"),
    (
        pytest.param(
            True,
            "https://www.example.test/widget",
            {
                "homepage": "https://www.example.test/widget",
                "repository": "https://code.example.test/acme/widget",
                "documentation": "https://docs.example.test/widget",
            },
            id="homepage-override",
        ),
        pytest.param(
            True,
            "",
            {
                "homepage": "https://docs.example.test/widget",
                "repository": "https://code.example.test/acme/widget",
                "documentation": "https://docs.example.test/widget",
            },
            id="documentation-homepage-fallback",
        ),
        pytest.param(
            False,
            "",
            {
                "homepage": "https://code.example.test/acme/widget",
                "repository": "https://code.example.test/acme/widget",
            },
            id="repository-homepage-fallback",
        ),
    ),
)
def test_rendered_project_urls_support_overrides(
    copier_variant: tuple[str, Path, Path, str],
    tmp_path: Path,
    repository_root: Path,
    include_docs: bool,
    homepage_url: str,
    expected_urls: dict[str, str],
) -> None:
    package_manager, source_answers_file, _, _ = copier_variant
    answers = yaml.safe_load(source_answers_file.read_text())
    answers.update(
        include_docs=include_docs,
        repository_url="https://code.example.test/acme/widget",
        documentation_url="https://docs.example.test/widget",
        homepage_url=homepage_url,
    )
    answers_file = tmp_path / f"url-overrides-answers-{package_manager}.yml"
    answers_file.write_text(yaml.safe_dump(answers, sort_keys=False))
    destination = tmp_path / f"url-overrides-{package_manager}"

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
    pyproject = (destination / "pyproject.toml").read_text()
    assert tomllib.loads(pyproject)["project"]["urls"] == expected_urls


def test_rendered_build_workflow_omits_docs_when_disabled(
    copier_variant: tuple[str, Path, Path, str],
    tmp_path: Path,
    repository_root: Path,
) -> None:
    package_manager, source_answers_file, _, _ = copier_variant
    answers = yaml.safe_load(source_answers_file.read_text())
    answers["include_docs"] = False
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
    readme = (destination / "README.md").read_text()
    pyproject = (destination / "pyproject.toml").read_text()
    codeowners = (destination / ".github/CODEOWNERS").read_text()
    issue_config = (destination / ".github/ISSUE_TEMPLATE/config.yml").read_text()

    assert "uses: ./.github/actions/setup-python-project" in workflow
    assert "  build-docs:" not in workflow
    assert "  deploy-docs:" not in workflow
    assert "name: docs" not in workflow
    assert "zensical build --clean --strict" not in workflow
    assert not (destination / ".github/workflows/docs.yaml").exists()
    assert not (destination / "zensical.toml").exists()
    assert not (destination / "docs").exists()
    assert not (destination / ".github/ISSUE_TEMPLATE/4_documentation.yaml").exists()
    assert "actions/workflows/docs.yaml/badge.svg" not in readme
    assert "\ndocs = [" not in pyproject
    assert tomllib.loads(pyproject)["project"]["urls"] == {
        "homepage": "https://test.ghe.com/twsl/example-project",
        "repository": "https://test.ghe.com/twsl/example-project",
    }
    for dependency in (
        "ipykernel",
        "ipywidgets",
        "ipython",
        "jupytext",
        "nbconvert",
        "zensical",
    ):
        assert dependency not in pyproject
    assert "/docs/ " not in codeowners
    assert "Read the documentation" not in issue_config
    assert (destination / ".github/actions/setup-python-project/action.yml").exists()
