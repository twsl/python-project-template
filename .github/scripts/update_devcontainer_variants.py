import argparse
import json
import re
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable
from pathlib import Path

UPSTREAM_URL = "https://raw.githubusercontent.com/devcontainers/templates/main/src/python/devcontainer-template.json"


def read_minimum_python_version(root: Path) -> tuple[int, int]:
    pyproject_path = root / "pyproject.toml"
    try:
        pyproject = tomllib.loads(pyproject_path.read_text())
        requires_python = pyproject["project"]["requires-python"]
    except (KeyError, OSError, tomllib.TOMLDecodeError) as error:
        raise ValueError(
            f"Could not read Python floor from {pyproject_path}: {error}"
        ) from error
    if not isinstance(requires_python, str):
        raise TypeError("pyproject.toml project.requires-python must be a string")
    match = re.match(r"^\s*>=(\d+)\.(\d+)(?:\.\d+)?(?:\s*,.*)?$", requires_python)
    if match is None:
        raise ValueError(
            f"Unsupported project.requires-python value: {requires_python!r}"
        )
    return int(match.group(1)), int(match.group(2))


def parse_proposals(
    payload: object, minimum_python_version: tuple[int, int]
) -> tuple[list[str], list[str], list[str]]:
    if not isinstance(payload, dict):
        raise TypeError("Upstream template JSON must be an object")

    options = payload.get("options")
    if not isinstance(options, dict):
        raise TypeError("Missing options in upstream template JSON")

    image_variant = options.get("imageVariant")
    if not isinstance(image_variant, dict):
        raise TypeError("Missing options.imageVariant in upstream template JSON")

    proposals = image_variant.get("proposals")
    if not isinstance(proposals, list) or not proposals:
        raise ValueError(
            "Missing options.imageVariant.proposals in upstream template JSON"
        )

    python_versions: set[str] = set()
    os_variants: set[str] = set()
    normalized_proposals: list[str] = []

    for proposal in proposals:
        if not isinstance(proposal, str):
            raise TypeError("Every upstream proposal must be a string")

        if proposal.count("-") != 1:
            raise ValueError(f"Malformed upstream proposal: {proposal!r}")

        prefix, os_variant = proposal.split("-", 1)
        if not prefix or not os_variant:
            raise ValueError(f"Malformed upstream proposal: {proposal!r}")

        supported = prefix == "3"
        if re.fullmatch(r"3\.\d+", prefix):
            major, minor = (int(part) for part in prefix.split(".", 1))
            supported = (major, minor) >= minimum_python_version
            if supported:
                python_versions.add(prefix)
        elif prefix != "3":
            raise ValueError(
                f"Malformed Python prefix in upstream proposal: {proposal!r}"
            )

        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", os_variant):
            raise ValueError(f"Malformed OS variant in upstream proposal: {proposal!r}")

        os_variants.add(os_variant)
        if supported:
            normalized_proposals.append(proposal)

    if not python_versions:
        raise ValueError("No Python minor-version proposals were found")
    if "trixie" not in os_variants:
        raise ValueError("The upstream proposals no longer contain the trixie default")

    def python_sort_key(version: str) -> tuple[int, int]:
        major, minor = version.split(".", 1)
        return int(major), int(minor)

    python_list = sorted(python_versions, key=python_sort_key)

    os_order = {
        os_variant: index
        for index, os_variant in enumerate(
            os_variant
            for proposal in normalized_proposals
            for os_variant in [proposal.split("-", 1)[1]]
        )
    }
    os_list = sorted(os_variants, key=os_order.__getitem__)

    return python_list, os_list, normalized_proposals


def fetch_proposals(
    url: str, minimum_python_version: tuple[int, int]
) -> tuple[list[str], list[str], list[str]]:
    if urllib.parse.urlsplit(url).scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported upstream URL scheme: {url!r}")
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "Accept-Encoding": "identity"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return parse_proposals(payload, minimum_python_version)


def replace_choice_block(text: str, field_name: str, choices: Iterable[str]) -> str:
    lines = text.splitlines(keepends=True)
    field_index = next(
        (
            index
            for index, line in enumerate(lines)
            if line.rstrip("\r\n") == f"{field_name}:"
        ),
        None,
    )
    if field_index is None:
        raise ValueError(f"Could not find Copier field {field_name!r}")

    field_end = len(lines)
    for index in range(field_index + 1, len(lines)):
        line = lines[index].rstrip("\r\n")
        if line and not line.startswith((" ", "\t", "#")):
            field_end = index
            break

    choices_index = next(
        (
            index
            for index in range(field_index + 1, field_end)
            if lines[index].strip().startswith("choices:")
        ),
        None,
    )
    if choices_index is None:
        raise ValueError(f"Could not find choices in Copier field {field_name!r}")
    if re.fullmatch(r"choices:\s+\*\w+", lines[choices_index].strip()):
        return text

    list_end = choices_index + 1
    while list_end < field_end and re.match(r"^    -\s+", lines[list_end]):
        list_end += 1

    choice_list = list(choices)
    newline = "\r\n" if "\r\n" in lines[choices_index] else "\n"
    replacement = [f'    - "{choice}"{newline}' for choice in choice_list]
    lines[choices_index + 1 : list_end] = replacement
    return "".join(lines)


def ensure_os_variant_field(text: str, os_variants: Iterable[str]) -> str:
    lines = text.splitlines(keepends=True)
    field_index = next(
        (
            index
            for index, line in enumerate(lines)
            if line.rstrip("\r\n") == "os_variant:"
        ),
        None,
    )

    if field_index is not None:
        return replace_choice_block(text, "os_variant", os_variants)

    insertion_index = next(
        (
            index
            for index, line in enumerate(lines)
            if line.rstrip("\r\n") == "python_package_distribution_name:"
        ),
        None,
    )
    if insertion_index is None:
        raise ValueError("Could not find the insertion point for os_variant")

    os_choices = "\n".join(f'    - "{variant}"' for variant in os_variants)
    field = (
        "os_variant:\n"
        "  type: str\n"
        "  help: Which OS variant do you want for the dev container?\n"
        "  default: trixie\n"
        "  choices:\n"
        f"{os_choices}\n"
        '  when: "{{ custom_install }}"\n'
        "\n"
    )
    lines[insertion_index:insertion_index] = [field]
    return "".join(lines)


def update_answer_fixture(path: Path) -> bool:
    text = path.read_text()
    if re.search(r"^os_variant:", text, re.MULTILINE):
        text = re.sub(
            r"^os_variant:.*$", "os_variant: trixie", text, count=1, flags=re.MULTILINE
        )
        if text != path.read_text():
            path.write_text(text)
            return True
        return False

    line_ending = re.search(r"^line_ending:.*$", text, re.MULTILINE)
    if line_ending is None:
        raise ValueError(f"Could not find line_ending in {path}")

    text = (
        text[: line_ending.end()] + "\nos_variant: trixie" + text[line_ending.end() :]
    )
    path.write_text(text)
    return True


def update_readme(path: Path) -> bool:
    text = path.read_text()
    if re.search(r"^\| `os_variant`\s", text, re.MULTILINE):
        return False

    python_row = re.search(r"^\| `python_version`.*$", text, re.MULTILINE)
    if python_row is None:
        raise ValueError(f"Could not find python_version in {path}")

    row = "| `os_variant`                      | `trixie`                                         |"
    text = text[: python_row.end()] + "\n" + row + text[python_row.end() :]
    path.write_text(text)
    return True


def update_docker_comment(path: Path, proposals: Iterable[str]) -> bool:
    text = path.read_text()
    proposal_text = ", ".join(proposals)
    updated = re.sub(
        r"^# \[Choice\] Python (?:version|image variants).*$",
        f"# [Choice] Python image variants: {proposal_text}",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if updated == text:
        return False
    path.write_text(updated)
    return True


def update_repository(
    root: Path, python_versions: list[str], os_variants: list[str], proposals: list[str]
) -> list[Path]:
    changed: list[Path] = []

    copier_path = root / "copier.yml"
    copier_text = copier_path.read_text()
    copier_text = replace_choice_block(copier_text, "python_version", python_versions)
    copier_text = ensure_os_variant_field(copier_text, os_variants)
    copier_text = replace_choice_block(
        copier_text, "github_runner_python_version", python_versions
    )
    if copier_text != copier_path.read_text():
        copier_path.write_text(copier_text)
        changed.append(copier_path)

    dockerfile_path = root / "project/.devcontainer/Dockerfile.jinja"
    if update_docker_comment(dockerfile_path, proposals):
        changed.append(dockerfile_path)

    for relative_path in (
        ".github/assets/.copier-answers-uv.yml",
        ".github/assets/.copier-answers-poetry.yml",
    ):
        fixture_path = root / relative_path
        if update_answer_fixture(fixture_path):
            changed.append(fixture_path)

    readme_path = root / "README.md"
    if update_readme(readme_path):
        changed.append(readme_path)

    devcontainer_path = root / "project/.devcontainer/devcontainer.json.jinja"
    devcontainer_text = devcontainer_path.read_text()
    devcontainer_updated = devcontainer_text.replace(
        '"VARIANT": "{{ python_version }}-trixie"',
        '"VARIANT": "{{ python_version }}-{{ os_variant }}"',
    )
    if devcontainer_updated != devcontainer_text:
        devcontainer_path.write_text(devcontainer_updated)
        changed.append(devcontainer_path)

    return changed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=UPSTREAM_URL)
    parser.add_argument("--json-file", type=Path)
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[2]
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit nonzero when repository files are out of sync",
    )
    args = parser.parse_args()

    try:
        minimum_python_version = read_minimum_python_version(args.root)
        if args.json_file:
            payload = json.loads(args.json_file.read_text())
            python_versions, os_variants, proposals = parse_proposals(
                payload, minimum_python_version
            )
        else:
            python_versions, os_variants, proposals = fetch_proposals(
                args.url, minimum_python_version
            )

        if args.check:
            candidate_paths = (
                args.root / "copier.yml",
                args.root / "project/.devcontainer/Dockerfile.jinja",
                args.root / "project/.devcontainer/devcontainer.json.jinja",
                args.root / ".github/assets/.copier-answers-uv.yml",
                args.root / ".github/assets/.copier-answers-poetry.yml",
                args.root / "README.md",
            )
            before = {path: path.read_text() for path in candidate_paths}
            changed = update_repository(
                args.root, python_versions, os_variants, proposals
            )
            if changed:
                print("Upstream devcontainer choices are out of sync:")
                for path in changed:
                    print(f"  {path.relative_to(args.root)}")
                for path in changed:
                    path.write_text(before[path])
                return 1
            return 0

        changed = update_repository(args.root, python_versions, os_variants, proposals)
        if changed:
            print("Updated:")
            for path in changed:
                print(f"  {path.relative_to(args.root)}")
        else:
            print("Devcontainer choices are already in sync")
    except (
        OSError,
        TypeError,
        json.JSONDecodeError,
        ValueError,
        urllib.error.URLError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
