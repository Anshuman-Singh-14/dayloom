import sys
import winreg

import pytest

from dayloom import startup
from dayloom.settings import Settings

TEST_KEY = r"Software\DayloomTest"


@pytest.fixture
def commands(monkeypatch):
    """Use a list of our own, so tests never change what Windows really starts."""
    monkeypatch.setattr(startup, "RUN_KEY", TEST_KEY)

    def read():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, TEST_KEY) as key:
            return [winreg.EnumValue(key, i)[1] for i in range(winreg.QueryInfoKey(key)[1])]

    yield read
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, TEST_KEY)


def test_switch_adds_and_removes_one_command(commands):
    on, off = Settings(start_with_windows=True), Settings()

    startup.apply(on)
    startup.apply(on)
    assert commands() == [startup.command()]

    startup.apply(off)
    startup.apply(off)
    assert commands() == []


def test_exe_starts_itself_hidden(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\My Apps\Dayloom.exe")

    assert startup.command() == r'"C:\My Apps\Dayloom.exe" --hidden'
