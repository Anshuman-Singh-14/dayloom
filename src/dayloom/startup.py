"""Starts Dayloom when the user signs in to Windows, hidden in the tray."""

import sys
import winreg
from pathlib import Path

from dayloom.settings import Settings

# Windows runs every command listed here when the user signs in.
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Dayloom"
HIDDEN = "--hidden"


def command() -> str:
    if getattr(sys, "frozen", False):  # inside Dayloom.exe
        return f'"{sys.executable}" {HIDDEN}'
    # pythonw is Python without a console window.
    return f'"{Path(sys.executable).with_name("pythonw.exe")}" -m dayloom {HIDDEN}'


def apply(settings: Settings) -> None:
    """Add or remove our line in the list, to match the setting."""
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, access=winreg.KEY_ALL_ACCESS) as key:
        if settings.start_with_windows:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass  # it wasn't there
