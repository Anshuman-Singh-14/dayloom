import subprocess
import sys
from pathlib import Path

from dayloom import single_copy

SCRIPT = (Path(__file__).parents[1] / "installer.iss").read_text(encoding="utf-8")

LOOK = """
import ctypes, sys
sys.exit(0 if ctypes.windll.kernel32.OpenMutexW(0x100000, False, sys.argv[1]) else 1)
"""


def test_installer_can_see_that_dayloom_runs():
    # Another program asks, just as the installer would.
    def seen(name):
        return subprocess.run([sys.executable, "-c", LOOK, name]).returncode == 0

    single_copy.tell_installer()

    assert seen(single_copy.RUNNING)
    assert not seen("Dayloom.SomethingElse")


def test_installer_uses_the_same_names_as_dayloom():
    assert "AppMutex={#AppName}.Running" in SCRIPT
    assert single_copy.RUNNING == "Dayloom.Running"
