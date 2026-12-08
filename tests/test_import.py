import importlib

import pytest

SUBPACKAGES = [
    "ingest",
    "knowledge",
    "runtime",
    "routing",
    "briefing",
    "marking",
    "approval",
    "gateway",
    "merge",
    "updates",
]


def test_import_root() -> None:
    import placeholder_bridge

    assert placeholder_bridge.__version__ == "0.0.1"


@pytest.mark.parametrize("name", SUBPACKAGES)
def test_import_subpackage(name: str) -> None:
    importlib.import_module(f"placeholder_bridge.{name}")
