"""Makes sure only one copy of Dayloom runs."""

import ctypes
import msvcrt
from pathlib import Path
from typing import IO


RUNNING = "Dayloom.Running"  # installer.iss looks for this name


class AlreadyRunning(Exception):
    pass


def lock(path: Path) -> IO[str]:
    """Lock a file for as long as the returned file stays open.

    Windows releases the lock when the program ends, even after a crash.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    file = path.open("a")
    try:
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        file.close()
        raise AlreadyRunning from None
    return file


def tell_installer() -> None:
    """Create a named mutex, so the installer can see that Dayloom is running.

    Windows removes it when the program ends.
    """
    ctypes.windll.kernel32.CreateMutexW(None, False, RUNNING)
