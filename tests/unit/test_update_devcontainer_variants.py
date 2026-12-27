import importlib.util
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPOSITORY_ROOT / ".github/scripts/update_devcontainer_variants.py"
SPEC = importlib.util.spec_from_file_location(
    "update_devcontainer_variants", SCRIPT_PATH
)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load synchronization script from {SCRIPT_PATH}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ParseProposalsTests(unittest.TestCase):
    def test_splits_python_and_os_variants(self) -> None:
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
                        "3.12-bookworm",
                    ]
                }
            }
        }

        python_versions, os_variants, proposals = MODULE.parse_proposals(
            payload, (3, 13)
        )

        self.assertEqual(python_versions, ["3.13", "3.14", "3.15"])
        self.assertEqual(os_variants, ["trixie", "bookworm"])
        self.assertEqual(proposals[0], "3-trixie")

    def test_filters_proposals_below_the_repository_floor(self) -> None:
        payload = {
            "options": {
                "imageVariant": {
                    "proposals": [
                        "3-trixie",
                        "3.15-trixie",
                        "3.14-trixie",
                        "3.13-trixie",
                        "3-bookworm",
                        "3.14-bookworm",
                        "3.13-bookworm",
                    ]
                }
            }
        }

        python_versions, _, proposals = MODULE.parse_proposals(payload, (3, 14))

        self.assertEqual(python_versions, ["3.14", "3.15"])
        self.assertIn("3-trixie", proposals)
        self.assertNotIn("3.13-trixie", proposals)
        self.assertNotIn("3.13-bookworm", proposals)

    def test_requires_trixie(self) -> None:
        payload = {
            "options": {
                "imageVariant": {"proposals": ["3.15-bookworm", "3.14-bookworm"]}
            }
        }

        with self.assertRaisesRegex(ValueError, "trixie"):
            MODULE.parse_proposals(payload, (3, 13))

    def test_rejects_malformed_proposals(self) -> None:
        payload = {"options": {"imageVariant": {"proposals": ["3.15.trixie"]}}}

        with self.assertRaisesRegex(ValueError, "Malformed upstream proposal"):
            MODULE.parse_proposals(payload, (3, 13))

    def test_reads_minimum_version_from_pyproject(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pyproject.toml").write_text(
                '[project]\nrequires-python = ">=3.14"\n'
            )

            minimum_version = MODULE.read_minimum_python_version(root)

            self.assertEqual(minimum_version, (3, 14))


class CopierUpdateTests(unittest.TestCase):
    def test_choice_replacement_stays_inside_named_field(self) -> None:
        text = """python_version:
  type: str
  choices:
    - "3.12"
    - "3.13"

line_ending:
  type: str
  choices:
    LF: lf
    CLRF: crlf
"""

        updated = MODULE.replace_choice_block(text, "python_version", ["3.13", "3.14"])

        self.assertIn('    - "3.13"\n    - "3.14"', updated)
        self.assertIn("    LF: lf\n    CLRF: crlf", updated)
        self.assertNotIn('line_ending:\n  type: str\n  choices:\n    - "3.13"', updated)

    def test_choice_replacement_preserves_yaml_aliases(self) -> None:
        text = """github_runner_python_version:
  type: str
  choices: *python_versions
  validator: >-
    Selected values need to be supported.
"""

        updated = MODULE.replace_choice_block(
            text, "github_runner_python_version", ["3.14", "3.15"]
        )

        self.assertEqual(updated, text)

    def test_os_variant_field_is_added_and_bounded(self) -> None:
        text = """python_version:
  type: str
  choices:
    - "3.13"

python_package_distribution_name:
  type: str
"""

        updated = MODULE.ensure_os_variant_field(text, ["trixie", "bookworm"])

        self.assertIn("os_variant:", updated)
        self.assertIn("default: trixie", updated)
        self.assertIn('    - "trixie"', updated)
        self.assertIn('    - "bookworm"', updated)

    def test_answer_fixture_is_synchronized(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / ".copier-answers.yml"
            fixture.write_text("line_ending: lf\npackage_manager: uv\n")

            changed = MODULE.update_answer_fixture(fixture)

            self.assertTrue(changed)
            self.assertIn("line_ending: lf\nos_variant: trixie", fixture.read_text())

    def test_docker_comment_remains_synchronized_after_first_update(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            dockerfile = Path(directory) / "Dockerfile.jinja"
            dockerfile.write_text(
                "# [Choice] Python image variants: 3-trixie, 3.13-trixie, 3.12-trixie\n"
            )

            changed = MODULE.update_docker_comment(
                dockerfile, ["3-trixie", "3.14-trixie"]
            )

            self.assertTrue(changed)
            self.assertEqual(
                dockerfile.read_text(),
                "# [Choice] Python image variants: 3-trixie, 3.14-trixie\n",
            )


if __name__ == "__main__":
    unittest.main()
