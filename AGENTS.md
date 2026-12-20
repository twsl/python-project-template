# Agent Instructions

## Repository

This is a Copier-based Python project template.
Use the official [Copier documentation](https://copier.readthedocs.io/en/stable/) for Copier configuration and template behavior.
Consult the [Copier source repository](https://github.com/copier-org/copier) for internals when implementation details or edge cases are unclear.

- Generated projects come from files under `project/`.
- Copier configuration and prompts live in `copier.yml`.
- Template files use the `.jinja` suffix and follow Jinja formatting.
- Keep template variables, conditionals, loops, and filters consistent with their definitions in `copier.yml`.

## Target Scope

Before an edit or command, identify the intended scope:

- **Template repository:** root files such as `.vscode/`, `.github/`, `pyproject.toml`, `uv.lock`, and `copier.yml`.
- **Generated-project template:** files under `project/`; these become defaults in rendered projects.
- **Rendered project:** `dist/`, `dist-poetry/`, or another generated directory. Do not edit these as the fix; rerender after template changes.

For `.vscode/...`, use root files for repository tooling and `project/.vscode/...` for generated-project defaults. If the scope is unclear, infer it from the request or ask before making potentially modifying changes.

After template changes, rerender `dist/` and validate the affected file and relevant Copier branch.

## Jinja Formatting

- Preserve Jinja delimiters exactly: `{{ ... }}`, `{% ... %}`, and `{# ... #}`.
- Quote Jinja expressions in YAML when the expression is a scalar value.
- Keep whitespace control explicit and deliberate: use `{{-`, `-}}`, `{%-`, and `-%}` only when trimming is required.
- Prefer the existing formatting style when editing Jinja: short expressions on one line and block expressions for conditionals or loops.
- Do not run formatting or replacement tools over Jinja templates unless they understand `.jinja` syntax.
- Preview data-dependent branches and preserve valid output when variables are optional or false.

## Editing

- Make the smallest change that addresses the request.
- Reuse existing variables and patterns from `copier.yml` and neighboring templates.
- When editing `copier.yml`, keep the `Variables` table in `README.md` synchronized: add, remove, rename, or update parameter names and default values, including Jinja expressions and choices where applicable.
- Do not remove generated-file comments or Jinja control structures without verifying the rendered result.
- Keep Python, Markdown, YAML, and shell code in the same style as the surrounding files.

## Validation

After template changes, render both example configurations:

```bash
uv run copier copy ./ ./dist --trust --data-file "./.github/assets/.copier-answers-uv.yml" -f --vcs-ref=HEAD
```

Inspect the affected files in both outputs. Then run `prek` inside each rendered project and verify formatting leaves the files unchanged:

```bash
cd dist
git init -q
git add -f -A -- . ':(exclude).venv/**' ':(exclude)dist/**' ':(exclude)build/**' ':(exclude)*.whl' ':(exclude)*.tar.gz'
uvx prek run --all-files
git diff --exit-code -- .
uvx prek run --all-files
git diff --exit-code -- .
```

If a hook changes a generated file, rerun it until stable, then fix the source template and rerender.
Do not edit `dist/` as the fix.
Generated files should contain valid formatting and remain unchanged by a second `prek` run.
Adapt the commands for `poetry` and rerun upon request.
