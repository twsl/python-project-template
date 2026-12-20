# Agent Instructions

## Repository

This is a Copier-based Python project template.
Use the official [Copier documentation](https://copier.readthedocs.io/en/stable/) for Copier configuration and template behavior.
Consult the [Copier source repository](https://github.com/copier-org/copier) for internals when implementation details or edge cases are unclear.

- Generated projects come from files under `project/`.
- Copier configuration and prompts live in `copier.yml`.
- Template files use the `.jinja` suffix and follow Jinja formatting.
- Keep template variables, conditionals, loops, and filters consistent with their definitions in `copier.yml`.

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

After template changes, render at least one representative project and inspect the generated files:

```bash
copier copy ./ ./dist --data-file "./.github/assets/.copier-answers-uv.yml" -f --vcs-ref=HEAD
```

Also cover a conditional branch that could be affected, such as package manager, type checker, docs, notebooks, or sample code. Run project checks only from a generated project or a relevant test command.
