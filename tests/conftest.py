import pytest

ANSWERS_VARIANTS = ("uv", "poetry")


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("copier")
    group.addoption(
        "--answers-variant",
        choices=ANSWERS_VARIANTS,
        help="run tests for the selected Copier answers variant",
    )


def pytest_configure(config: pytest.Config) -> None:
    for variant in ANSWERS_VARIANTS:
        config.addinivalue_line(
            "markers",
            f"{variant}: test a rendered project using the {variant} answers variant",
        )


def pytest_collection_modifyitems(
    config: pytest.Config,
    items: list[pytest.Item],
) -> None:
    selected_variant = config.getoption("answers_variant")
    if selected_variant is None:
        return

    for item in items:
        marked_variants = [
            variant
            for variant in ANSWERS_VARIANTS
            if item.get_closest_marker(variant) is not None
        ]
        if marked_variants and selected_variant not in marked_variants:
            item.add_marker(
                pytest.mark.skip(
                    reason=f"answers variant is {selected_variant}",
                )
            )
