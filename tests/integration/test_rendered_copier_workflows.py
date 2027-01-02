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


def render_project(
    repository_root: Path,
    answers_file: Path,
    destination: Path,
) -> None:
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


def render_project_with_answers(
    repository_root: Path,
    source_answers_file: Path,
    destination: Path,
    overrides: dict[str, object],
) -> None:
    answers = yaml.safe_load(source_answers_file.read_text())
    answers.update(overrides)
    answers_file = destination.with_name(f"{destination.name}-answers.yml")
    answers_file.write_text(yaml.safe_dump(answers, sort_keys=False))
    render_project(repository_root, answers_file, destination)


def load_workflow(path: Path) -> dict:
    workflow = yaml.safe_load(path.read_text())
    if True in workflow and "on" not in workflow:
        workflow["on"] = workflow.pop(True)
    return workflow


CopierVariant = tuple[str, Path]
RenderedProject = tuple[str, Path]


@pytest.fixture(
    params=(
        pytest.param("uv", id="uv", marks=pytest.mark.uv),
        pytest.param("poetry", id="poetry", marks=pytest.mark.poetry),
    ),
)
def copier_variant(
    request: pytest.FixtureRequest,
    answer_fixtures: Path,
) -> CopierVariant:
    package_manager = str(request.param)
    return (
        package_manager,
        answer_fixtures / f".copier-answers-{package_manager}.yml",
    )


@pytest.fixture
def rendered_project(
    copier_variant: CopierVariant,
    tmp_path: Path,
    repository_root: Path,
) -> RenderedProject:
    package_manager, answers_file = copier_variant
    destination = tmp_path / package_manager
    render_project(repository_root, answers_file, destination)
    return package_manager, destination


def test_rendered_project_enforces_selected_line_endings(
    rendered_project: RenderedProject,
) -> None:
    package_manager, destination = rendered_project
    gitattributes = (destination / ".gitattributes").read_text()

    assert "* text=auto eol=lf" in gitattributes
    for relative_path in (
        "README.md",
        "src/example_project/__about__.py",
        "docs/index.md",
        "docs/styles/extra.css",
        "docs/notebooks/intro_notebook.ipynb",
    ):
        content = (destination / relative_path).read_bytes()
        assert b"\r\n" not in content
        assert b"\r" not in content


def test_dynamic_version_template_uses_lf(repository_root: Path) -> None:
    template = (
        repository_root
        / "project"
        / "src"
        / "{{python_package_import_name}}"
        / "__about__.py.jinja"
    )
    content = template.read_bytes()

    assert b"\r" not in content
    assert content.endswith(b"\n")


@pytest.fixture
def rendered_workflow(rendered_project: RenderedProject) -> tuple[str, dict]:
    package_manager, destination = rendered_project
    workflow = yaml.safe_load(
        (destination / ".github/workflows/copier.yaml").read_text()
    )
    return package_manager, workflow


def test_rendered_pyright_hook_uses_selected_package_manager(
    copier_variant: CopierVariant,
    tmp_path: Path,
    repository_root: Path,
) -> None:
    package_manager, source_answers_file = copier_variant
    destination = tmp_path / f"pyright-{package_manager}"
    render_project_with_answers(
        repository_root,
        source_answers_file,
        destination,
        {"type_checker": "pyright"},
    )

    precommit = yaml.safe_load((destination / ".pre-commit-config.yaml").read_text())
    pyright_hook = next(
        hook
        for repo in precommit["repos"]
        for hook in repo["hooks"]
        if hook["id"] == "pyright"
    )
    assert pyright_hook["entry"] == f"{package_manager} run pyright"

    gitattributes = (destination / ".gitattributes").read_text()
    for pattern in ("*.md", "*.css", "*.ipynb"):
        assert f"{pattern} text eol=lf" in gitattributes


def test_rendered_copier_workflow_uses_the_selected_package_manager(
    rendered_workflow: tuple[str, dict],
) -> None:
    package_manager, workflow = rendered_workflow
    steps = {
        step["name"]: step
        for step in workflow["jobs"]["copier-update"]["steps"]
        if "name" in step
    }

    recopy_step = steps["Run Copier recopy for diff diagnostics"]
    assert recopy_step["env"]["PACKAGE_MANAGER"] == package_manager
    assert f"{package_manager} run copier recopy" in recopy_step["run"]

    fallback_step = steps["Use recopy when update has no changes"]
    assert "update_has_changes == 'false'" in fallback_step["if"]
    assert "recopy_has_changes == 'true'" in fallback_step["if"]
    assert "git apply" in fallback_step["run"]
    assert steps[f"Run {package_manager} lock"]["run"] == f"{package_manager} lock"

    assert "Upload Copier diff artifacts" in steps
    assert (
        "pull-request-number"
        in steps["Update Copier recopy PR comment"]["with"]["script"]
    )


def test_rendered_spec0_workflow_synchronizes_selected_package_manager(
    rendered_project: RenderedProject,
) -> None:
    package_manager, destination = rendered_project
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

    check_run = steps["Check for changes"]["run"]
    for path in ("pyproject.toml", f"{package_manager}.lock", ".copier-answers.yml"):
        assert path in check_run

    create_pr = steps["Create or update PR"]
    added_paths = create_pr["with"]["add-paths"]
    assert "pyproject.toml" in added_paths
    assert "**/*.lock" in added_paths
    assert ".copier-answers.yml" in added_paths
    assert create_pr["with"]["token"] == "${{ secrets.PAT }}"


def test_rendered_workflows_install_dependencies_and_deploy_docs(
    rendered_project: RenderedProject,
) -> None:
    package_manager, destination = rendered_project
    build_workflow = load_workflow(destination / ".github/workflows/build.yaml")
    docs_workflow = load_workflow(destination / ".github/workflows/docs.yaml")
    release_workflow = load_workflow(destination / ".github/workflows/release.yaml")
    setup_action = yaml.safe_load(
        (destination / ".github/actions/setup-python-project/action.yml").read_text()
    )
    answers = yaml.safe_load((destination / ".copier-answers.yml").read_text())
    primary_branch = answers["primary_branch"]

    build_jobs = build_workflow["jobs"]
    for workflow in (build_workflow, release_workflow):
        assert all(
            step.get("name") != "Free Disk Space"
            for job in workflow["jobs"].values()
            for step in job.get("steps", [])
        )
    assert any(
        f"{package_manager} build" in step.get("run", "")
        for job in release_workflow["jobs"].values()
        for step in job.get("steps", [])
    )

    setup_steps = setup_action["runs"]["steps"]
    install_step_name = "Install uv" if package_manager == "uv" else "Install Poetry"
    excluded_step_name = "Install Poetry" if package_manager == "uv" else "Install uv"
    assert any(step.get("name") == install_step_name for step in setup_steps)
    assert all(step.get("name") != excluded_step_name for step in setup_steps)
    dependency_step = next(
        step for step in setup_steps if step.get("name") == "Install dependencies"
    )
    expected_install = "uv sync" if package_manager == "uv" else "poetry install"
    assert dependency_step["run"].startswith(expected_install)

    if package_manager == "poetry":
        path_step = next(
            step for step in setup_steps if step.get("name") == "Add poetry to path"
        )
        assert "poetry env info --path)/Scripts" in path_step["run"]
        assert "poetry env info --path)/bin" in path_step["run"]
        assert "GITHUB_PATH" in path_step["run"]

    build_docs_steps = build_jobs["build-docs"]["steps"]
    assert any(
        step.get("run", "").startswith(f"{package_manager} run ")
        for step in build_docs_steps
    )
    assert any(
        step.get("with", {}).get("name") == "docs"
        for step in build_docs_steps
        if step.get("uses", "").startswith("actions/upload-artifact@")
    )

    docs_trigger = docs_workflow["on"]["workflow_run"]
    assert "completed" in docs_trigger["types"]
    assert primary_branch in docs_trigger["branches"]
    deploy_job = docs_workflow["jobs"]["deploy-docs"]
    assert "github.event.workflow_run.conclusion == 'success'" in deploy_job["if"]
    assert (
        f"github.event.workflow_run.head_branch == '{primary_branch}'"
        in deploy_job["if"]
    )
    assert all(
        step.get("uses", "") != "actions/checkout" for step in deploy_job["steps"]
    )

    download_steps = [
        step
        for step in deploy_job["steps"]
        if step.get("uses", "").startswith("actions/download-artifact@")
    ]
    assert download_steps
    assert download_steps[0]["with"]["name"] == "docs"
    assert download_steps[0]["with"]["github-token"] == "${{ github.token }}"
    assert "run-id" in download_steps[0]["with"]

    readme = (destination / "README.md").read_text()
    assert (
        f"actions/workflows/docs.yaml/badge.svg?branch={primary_branch}"
        "&event=workflow_run" in readme
    )


def test_rendered_workflows_enable_runner_cleanup(
    copier_variant: CopierVariant,
    tmp_path: Path,
    repository_root: Path,
) -> None:
    package_manager, source_answers_file = copier_variant
    destination = tmp_path / f"runner-clean-{package_manager}"
    render_project_with_answers(
        repository_root,
        source_answers_file,
        destination,
        {"github_runner_clean": True},
    )

    workflow_paths = (
        destination / ".github/workflows/build.yaml",
        destination / ".github/workflows/release.yaml",
    )
    cleanup_steps = [
        step
        for workflow_path in workflow_paths
        for job in yaml.safe_load(workflow_path.read_text())["jobs"].values()
        for step in job.get("steps", [])
        if step.get("name") == "Free Disk Space"
    ]

    assert cleanup_steps
    assert all(step.get("uses") for step in cleanup_steps)


def test_rendered_docs_without_notebooks_use_primary_branch(
    copier_variant: CopierVariant,
    tmp_path: Path,
    repository_root: Path,
) -> None:
    package_manager, source_answers_file = copier_variant
    destination = tmp_path / f"docs-without-notebooks-{package_manager}"
    render_project_with_answers(
        repository_root,
        source_answers_file,
        destination,
        {
            "include_docs": True,
            "include_notebooks": False,
            "primary_branch": "trunk",
        },
    )

    docs_workflow = load_workflow(destination / ".github/workflows/docs.yaml")
    zensical = tomllib.loads((destination / "zensical.toml").read_text())
    pyproject = tomllib.loads((destination / "pyproject.toml").read_text())
    readme = (destination / "README.md").read_text()

    assert (destination / "docs/index.md").exists()
    assert not (destination / "docs/notebooks").exists()
    assert docs_workflow["on"]["workflow_run"]["branches"] == ["trunk"]
    deploy_job = docs_workflow["jobs"]["deploy-docs"]
    assert "github.event.workflow_run.head_branch == 'trunk'" in deploy_job["if"]
    validation_step = next(
        step
        for step in deploy_job["steps"]
        if step.get("name") == "Validate Build artifact"
    )
    assert validation_step["env"]["PRIMARY_BRANCH"] == "trunk"

    docs_config = zensical["project"]
    assert docs_config["edit_uri"] == "edit/trunk/docs/"
    assert {"Examples": "notebooks/index.md"} not in docs_config["nav"]
    assert "mkdocs-jupyter" not in docs_config["plugins"]
    assert "docs" in pyproject["dependency-groups"]
    notebook_dependencies = {
        "ipykernel",
        "ipywidgets",
        "ipython",
        "jupytext",
        "nbconvert",
    }
    dependency_specifiers = {
        dependency
        for group in pyproject["dependency-groups"].values()
        for dependency in group
    }
    assert all(
        not dependency_specifier.startswith(notebook_dependency)
        for dependency_specifier in dependency_specifiers
        for notebook_dependency in notebook_dependencies
    )
    assert (
        "actions/workflows/docs.yaml/badge.svg?branch=trunk&event=workflow_run"
        in readme
    )


def test_rendered_project_urls_use_github_pages(
    copier_variant: CopierVariant,
    tmp_path: Path,
    repository_root: Path,
) -> None:
    package_manager, source_answers_file = copier_variant
    destination = tmp_path / f"github-pages-{package_manager}"
    render_project_with_answers(
        repository_root,
        source_answers_file,
        destination,
        {
            "include_docs": True,
            "repository_provider": "github.com",
            "repository_namespace": "acme",
            "repository_name": "widget",
        },
    )

    pyproject = tomllib.loads((destination / "pyproject.toml").read_text())
    assert pyproject["project"]["urls"] == {
        "homepage": "https://acme.github.io/widget/",
        "repository": "https://github.com/acme/widget",
        "documentation": "https://acme.github.io/widget/",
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
    copier_variant: CopierVariant,
    tmp_path: Path,
    repository_root: Path,
    include_docs: bool,
    homepage_url: str,
    expected_urls: dict[str, str],
) -> None:
    package_manager, source_answers_file = copier_variant
    destination = tmp_path / f"url-overrides-{package_manager}"
    render_project_with_answers(
        repository_root,
        source_answers_file,
        destination,
        {
            "include_docs": include_docs,
            "repository_url": "https://code.example.test/acme/widget",
            "documentation_url": "https://docs.example.test/widget",
            "homepage_url": homepage_url,
        },
    )

    pyproject = tomllib.loads((destination / "pyproject.toml").read_text())
    assert pyproject["project"]["urls"] == expected_urls


def test_rendered_build_workflow_omits_docs_when_disabled(
    copier_variant: CopierVariant,
    tmp_path: Path,
    repository_root: Path,
) -> None:
    package_manager, source_answers_file = copier_variant
    destination = tmp_path / f"without-docs-{package_manager}"
    render_project_with_answers(
        repository_root,
        source_answers_file,
        destination,
        {"include_docs": False},
    )

    build_workflow = load_workflow(destination / ".github/workflows/build.yaml")
    readme = (destination / "README.md").read_text()
    pyproject = tomllib.loads((destination / "pyproject.toml").read_text())

    assert "build-docs" not in build_workflow["jobs"]
    assert not (destination / ".github/workflows/docs.yaml").exists()
    assert not (destination / "zensical.toml").exists()
    assert not (destination / "docs").exists()
    assert not (destination / ".github/ISSUE_TEMPLATE/4_documentation.yaml").exists()
    assert "actions/workflows/docs.yaml/badge.svg" not in readme
    assert "docs" not in pyproject["dependency-groups"]
