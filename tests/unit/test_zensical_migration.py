import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


class ZensicalMigrationTests(unittest.TestCase):
    def test_template_dependencies_use_zensical(self) -> None:
        pyproject = (REPOSITORY_ROOT / "project/pyproject.toml.jinja").read_text()

        self.assertIn('"zensical>=', pyproject)
        self.assertIn('"mkdocstrings-python>=', pyproject)
        self.assertIn('"nbconvert>=7.2.9,<8",', pyproject)
        self.assertIn('"jupytext>=1.13.8,<2",', pyproject)
        self.assertNotIn('"mkdocs>=', pyproject)
        self.assertNotIn('"mkdocs-material>=', pyproject)
        self.assertNotIn('"mkapi>=', pyproject)

    def test_docs_config_preserves_classic_theme_and_supported_plugins(self) -> None:
        config = (
            REPOSITORY_ROOT
            / "project/{% if include_docs %}zensical.toml{% endif %}.jinja"
        ).read_text()

        self.assertIn('site_dir = "_build"', config)
        self.assertEqual(config.count('variant = "classic"'), 1)
        self.assertIn("[project.plugins.api-autonav]", config)
        self.assertIn("[project.plugins.gh-admonitions]", config)
        self.assertIn("[project.plugins.mkdocs-jupyter]", config)
        self.assertNotIn("[project.plugins.mkapi]", config)
        self.assertNotIn("[project.plugins.awesome-nav]", config)

    def test_template_builds_docs_in_strict_mode(self) -> None:
        workflow = (
            REPOSITORY_ROOT
            / "project/.github/workflows/{% if include_docs %}docs.yaml{% endif %}.jinja"
        ).read_text()

        self.assertIn("zensical build --clean --strict", workflow)
        self.assertNotIn("mkdocs build", workflow)


if __name__ == "__main__":
    unittest.main()
