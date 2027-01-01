import importlib.util
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPOSITORY_ROOT / "project/.github/scripts/sync_spec0.py"
SPEC = importlib.util.spec_from_file_location("sync_spec0", SCRIPT_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load synchronization script from {SCRIPT_PATH}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_file(root: Path, relative_path: str, content: str) -> None:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


class GeneratedRepositorySyncTests(unittest.TestCase):
    def test_updates_all_python_settings_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_file(
                root,
                "pyproject.toml",
                """[project]
requires-python = \">=3.14\"

[tool.ty.environment]
python-version = \"3.13\" # keep target comment

[tool.poetry.dependencies]
python = \"^3.13\"

[tool.pyright]
pythonVersion = \"3.13\"
""",
            )
            write_file(
                root,
                ".copier-answers.yml",
                """# generated answers
github_runner_python_version:
- \"3.13\"
- \"3.15\"
python_version: \"3.13\"
""",
            )
            write_file(
                root,
                ".github/workflows/build.yaml",
                'python-version: ["3.13", "3.15"]\npython-version: "3.13"\n',
            )
            write_file(
                root,
                ".github/workflows/copier.yaml",
                'python-version: "3.13"\n',
            )
            write_file(
                root,
                ".github/workflows/docs.yaml",
                'python-version: "3.13"\n',
            )
            write_file(
                root,
                ".devcontainer/devcontainer.json",
                '{\n  "VARIANT": "3.13-trixie"\n}\n',
            )

            changed = MODULE.synchronize_generated(root)

            self.assertEqual(
                set(changed),
                {
                    root / "pyproject.toml",
                    root / ".copier-answers.yml",
                    root / ".github/workflows/build.yaml",
                    root / ".github/workflows/copier.yaml",
                    root / ".devcontainer/devcontainer.json",
                },
            )
            pyproject = (root / "pyproject.toml").read_text()
            self.assertIn('python-version = "3.14" # keep target comment', pyproject)
            self.assertIn('python = "^3.14"', pyproject)
            self.assertIn('pythonVersion = "3.14"', pyproject)
            answers = (root / ".copier-answers.yml").read_text()
            self.assertIn('python_version: "3.14"', answers)
            self.assertNotIn('- "3.13"', answers)
            self.assertEqual(answers.count('- "3.15"'), 1)
            build_workflow = (root / ".github/workflows/build.yaml").read_text()
            self.assertIn('["3.15"]', build_workflow)
            self.assertIn('python-version: "3.14"', build_workflow)
            self.assertIn(
                'python-version: "3.13"',
                (root / ".github/workflows/docs.yaml").read_text(),
            )
            self.assertIn(
                '"VARIANT": "3.14-trixie"',
                (root / ".devcontainer/devcontainer.json").read_text(),
            )
            self.assertEqual(MODULE.synchronize_generated(root), [])

    def test_replaces_runner_matrix_when_all_versions_are_below_floor(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_file(
                root, "pyproject.toml", '[project]\nrequires-python = ">=3.15"\n'
            )
            write_file(
                root,
                ".github/workflows/build.yaml",
                'python-version: ["3.13", "3.14"]\n',
            )

            MODULE.synchronize_generated(root)

            self.assertIn(
                'python-version: ["3.15"]',
                (root / ".github/workflows/build.yaml").read_text(),
            )

    def test_rejects_an_unsupported_python_constraint(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_file(root, "pyproject.toml", '[project]\nrequires-python = "^3.14"\n')

            with self.assertRaisesRegex(ValueError, "requires-python"):
                MODULE.synchronize_generated(root)


class TemplateRepositorySyncTests(unittest.TestCase):
    def test_updates_template_defaults_and_filters_old_choices(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_file(
                root, "pyproject.toml", '[project]\nrequires-python = ">=3.14"\n'
            )
            write_file(
                root,
                "copier.yml",
                """python_version:
  default: \"3.13\"
  choices: &python_versions
    - \"3.13\"
    - \"3.14\"
    - \"3.15\"

github_runner_python_version:
  default: [\"{{ python_version }}\"]
  choices: *python_versions
""",
            )
            write_file(
                root,
                ".github/assets/.copier-answers-uv.yml",
                """github_runner_python_version:
  - \"3.13\"
python_version: \"3.13\"
""",
            )
            write_file(
                root,
                ".github/assets/.copier-answers-poetry.yml",
                """github_runner_python_version:
  - \"3.13\"
python_version: \"3.13\"
""",
            )
            write_file(
                root,
                "README.md",
                """- Supports `Python 3.13` and [higher](https://example.invalid).

| `python_version` | `3.13` |
| `github_runner_python_version` | `[3.13]` |
""",
            )
            write_file(
                root,
                ".github/workflows/build.yaml",
                'python-version: "3.13"\nother-step:\n  python-version: "3.13"\n',
            )
            write_file(
                root,
                ".github/workflows/spec0.yaml",
                'python-version: "3.13"\n',
            )

            changed = MODULE.synchronize_template(root)

            self.assertEqual(
                set(changed),
                {
                    root / "copier.yml",
                    root / ".github/assets/.copier-answers-uv.yml",
                    root / ".github/assets/.copier-answers-poetry.yml",
                    root / "README.md",
                    root / ".github/workflows/build.yaml",
                    root / ".github/workflows/spec0.yaml",
                },
            )
            copier = (root / "copier.yml").read_text()
            self.assertIn('default: "3.14"', copier)
            self.assertNotIn('    - "3.13"', copier)
            self.assertIn('    - "3.14"\n    - "3.15"', copier)
            for fixture in ("uv", "poetry"):
                self.assertIn(
                    'python_version: "3.14"',
                    (
                        root / f".github/assets/.copier-answers-{fixture}.yml"
                    ).read_text(),
                )
            self.assertIn("Python 3.14`", (root / "README.md").read_text())
            self.assertIn(
                "| `python_version` | `3.14` |", (root / "README.md").read_text()
            )
            self.assertEqual(
                (root / ".github/workflows/build.yaml")
                .read_text()
                .count('python-version: "3.14"'),
                2,
            )
            self.assertIn(
                'python-version: "3.14"',
                (root / ".github/workflows/spec0.yaml").read_text(),
            )
            self.assertEqual(MODULE.synchronize_template(root), [])

    def test_requires_floor_to_remain_available_in_copier_choices(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_file(
                root, "pyproject.toml", '[project]\nrequires-python = ">=3.16"\n'
            )
            write_file(
                root,
                "copier.yml",
                """python_version:
  default: \"3.13\"
  choices:
    - \"3.14\"
    - \"3.15\"
""",
            )

            with self.assertRaisesRegex(ValueError, "Copier choices"):
                MODULE.synchronize_template(root)


if __name__ == "__main__":
    unittest.main()
