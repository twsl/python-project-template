import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPOSITORY_ROOT / ".github/scripts/update_devcontainer_variants.py"
SPEC = importlib.util.spec_from_file_location(
    "update_devcontainer_variants", SCRIPT_PATH
)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load synchronization script from {SCRIPT_PATH}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_file(root: Path, relative_path: str, content: str) -> Path:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def write_repository_fixture(root: Path) -> None:
    write_file(root, "pyproject.toml", '[project]\nrequires-python = ">=3.14"\n')
    write_file(
        root,
        "copier.yml",
        """python_version:
  type: str
  choices: &python_versions
    - "3.13"
    - "3.14"

github_runner_python_version:
  type: str
  choices: *python_versions
  validator: Keep the alias synchronized.

line_ending:
  type: str
  choices:
    LF: lf
    CLRF: crlf

python_package_distribution_name:
  type: str
""",
    )
    write_file(
        root,
        "project/.devcontainer/Dockerfile.jinja",
        "# [Choice] Python image variants: 3-trixie, 3.13-trixie\n",
    )
    write_file(
        root,
        "project/.devcontainer/devcontainer.json.jinja",
        '{\n  "VARIANT": "{{ python_version }}-trixie"\n}\n',
    )
    write_file(
        root,
        ".github/assets/.copier-answers-uv.yml",
        "line_ending: lf\npackage_manager: uv\n",
    )
    write_file(
        root,
        ".github/assets/.copier-answers-poetry.yml",
        "line_ending: lf\nos_variant: bookworm\npackage_manager: poetry\n",
    )
    write_file(root, "README.md", "| `python_version` | `3.13` |\n")


class ParseProposalsTests(unittest.TestCase):
    def test_filters_and_sorts_proposals(self) -> None:
        payload = {
            "options": {
                "imageVariant": {
                    "proposals": [
                        "3-trixie",
                        "3.15-trixie",
                        "3.14-trixie",
                        "3.13-trixie",
                        "3.12-trixie",
                        "3-bookworm",
                        "3.14-bookworm",
                        "3.13-bookworm",
                        "3.12-bookworm",
                    ]
                }
            }
        }
        cases = (
            (
                (3, 13),
                ["3.13", "3.14", "3.15"],
                [
                    "3-trixie",
                    "3.15-trixie",
                    "3.14-trixie",
                    "3.13-trixie",
                    "3-bookworm",
                    "3.14-bookworm",
                    "3.13-bookworm",
                ],
            ),
            (
                (3, 14),
                ["3.14", "3.15"],
                [
                    "3-trixie",
                    "3.15-trixie",
                    "3.14-trixie",
                    "3-bookworm",
                    "3.14-bookworm",
                ],
            ),
        )

        for floor, expected_versions, expected_proposals in cases:
            with self.subTest(floor=floor):
                python_versions, os_variants, proposals = MODULE.parse_proposals(
                    payload, floor
                )

                self.assertEqual(python_versions, expected_versions)
                self.assertEqual(os_variants, ["trixie", "bookworm"])
                self.assertEqual(proposals, expected_proposals)

    def test_requires_trixie(self) -> None:
        payload = {
            "options": {
                "imageVariant": {"proposals": ["3.15-bookworm", "3.14-bookworm"]}
            }
        }

        with self.assertRaisesRegex(ValueError, "trixie"):
            MODULE.parse_proposals(payload, (3, 13))

    def test_rejects_malformed_proposals(self) -> None:
        cases = (
            ("3.15.trixie", ValueError, "Malformed upstream proposal"),
            ("3.15--trixie", ValueError, "Malformed upstream proposal"),
            ("-trixie", ValueError, "Malformed upstream proposal"),
            ("3.15-", ValueError, "Malformed upstream proposal"),
            ("4.0-trixie", ValueError, "Malformed Python prefix"),
            ("3.15-TRIXIE", ValueError, "Malformed OS variant"),
            (3.15, TypeError, "must be a string"),
        )

        for proposal, exception, message in cases:
            with self.subTest(proposal=proposal):
                payload = {"options": {"imageVariant": {"proposals": [proposal]}}}
                with self.assertRaisesRegex(exception, message):
                    MODULE.parse_proposals(payload, (3, 13))

    def test_reads_minimum_version_from_pyproject(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pyproject.toml").write_text(
                '[project]\nrequires-python = ">=3.14"\n'
            )

            minimum_version = MODULE.read_minimum_python_version(root)

            self.assertEqual(minimum_version, (3, 14))


class RepositoryUpdateTests(unittest.TestCase):
    def test_synchronizes_repository_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_repository_fixture(root)
            proposals = [
                "3-trixie",
                "3.15-trixie",
                "3.14-trixie",
                "3-bookworm",
                "3.15-bookworm",
                "3.14-bookworm",
            ]

            changed = MODULE.update_repository(
                root, ["3.14", "3.15"], ["trixie", "bookworm"], proposals
            )

            expected_changed = {
                root / "copier.yml",
                root / "project/.devcontainer/Dockerfile.jinja",
                root / "project/.devcontainer/devcontainer.json.jinja",
                root / ".github/assets/.copier-answers-uv.yml",
                root / ".github/assets/.copier-answers-poetry.yml",
                root / "README.md",
            }
            self.assertEqual(set(changed), expected_changed)

            copier = (root / "copier.yml").read_text()
            python_field = copier.split("python_version:", 1)[1].split(
                "github_runner_python_version:", 1
            )[0]
            self.assertIn('    - "3.14"\n    - "3.15"', python_field)
            self.assertNotIn('    - "3.13"', python_field)
            runner_field = copier.split("github_runner_python_version:", 1)[1].split(
                "line_ending:", 1
            )[0]
            self.assertIn("choices: *python_versions", runner_field)
            os_field = copier.split("os_variant:", 1)[1].split(
                "python_package_distribution_name:", 1
            )[0]
            self.assertIn("default: trixie", os_field)
            self.assertIn('    - "trixie"\n    - "bookworm"', os_field)

            for package_manager in ("uv", "poetry"):
                fixture = (
                    root / f".github/assets/.copier-answers-{package_manager}.yml"
                ).read_text()
                self.assertIn("line_ending: lf\nos_variant: trixie", fixture)
            self.assertIn(
                "| `os_variant`                      | `trixie`",
                (root / "README.md").read_text(),
            )
            self.assertIn(
                "# [Choice] Python image variants: " + ", ".join(proposals),
                (root / "project/.devcontainer/Dockerfile.jinja").read_text(),
            )
            self.assertIn(
                '"VARIANT": "{{ python_version }}-{{ os_variant }}"',
                (root / "project/.devcontainer/devcontainer.json.jinja").read_text(),
            )

            synchronized = {path: path.read_text() for path in expected_changed}
            self.assertEqual(
                MODULE.update_repository(
                    root, ["3.14", "3.15"], ["trixie", "bookworm"], proposals
                ),
                [],
            )
            self.assertEqual(
                {path: path.read_text() for path in expected_changed}, synchronized
            )

    def test_check_reports_drift_and_restores_every_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_repository_fixture(root)
            candidates = (
                root / "copier.yml",
                root / "project/.devcontainer/Dockerfile.jinja",
                root / "project/.devcontainer/devcontainer.json.jinja",
                root / ".github/assets/.copier-answers-uv.yml",
                root / ".github/assets/.copier-answers-poetry.yml",
                root / "README.md",
            )
            before = {path: path.read_text() for path in candidates}
            json_file = write_file(
                root,
                "upstream.json",
                """{"options":{"imageVariant":{"proposals":[
"3-trixie","3.15-trixie","3.14-trixie","3-bookworm",
"3.15-bookworm","3.14-bookworm"]}}}""",
            )

            with patch.object(
                MODULE.sys,
                "argv",
                [
                    "update_devcontainer_variants.py",
                    "--root",
                    str(root),
                    "--json-file",
                    str(json_file),
                    "--check",
                ],
            ):
                result = MODULE.main()

            self.assertEqual(result, 1)
            self.assertEqual({path: path.read_text() for path in candidates}, before)


if __name__ == "__main__":
    unittest.main()
