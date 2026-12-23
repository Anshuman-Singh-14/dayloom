"""Check that the three modules are ours, at the versions dayloom pins."""

import importlib
from importlib.metadata import requires, version

import pytest


@pytest.mark.parametrize(
    ("module", "message_model"),
    [("switchboard", "ActionResult"), ("pingpost", "Message"), ("earshot", "Utterance")],
)
def test_module_matches_its_pin(module, message_model):
    url = f"https://github.com/Anshuman-Singh-14/{module}.git"
    pin = f"{module} @ git+{url}@v{version(module)}"

    assert pin in requires("dayloom")
    # A stranger's package with the same name would not have our message model.
    assert hasattr(importlib.import_module(module), message_model)
