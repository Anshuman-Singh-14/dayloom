"""Check that the four modules are ours, at the versions dayloom pins."""

import importlib
from importlib.metadata import requires, version

import pytest


@pytest.mark.parametrize(
    ("module", "part"),
    [
        ("switchboard", "ActionResult"),
        ("pingpost", "Message"),
        ("earshot", "Utterance"),
        ("frostpane", "Glass"),
    ],
)
def test_module_matches_its_pin(module, part):
    url = f"https://github.com/Anshuman-Singh-14/{module}.git"
    pin = f"{module} @ git+{url}@v{version(module)}"

    assert pin in requires("dayloom")
    # A stranger's package with the same name would not have this part.
    assert hasattr(importlib.import_module(module), part)
