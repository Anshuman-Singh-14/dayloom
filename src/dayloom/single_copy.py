"""Makes sure only one copy of Dayloom runs."""

import ctypes
import msvcrt
import time
from collections.abc import Callable
from pathlib import Path
from threading import Thread
from typing import IO


RUNNING = "Dayloom.Running"  # installer.iss looks for this name
OPEN = "Dayloom.Open"  # a signal between two copies: "show your window"
MAY_SEND, FOREVER, ANY_PROGRAM = 0x2, 0xFFFFFFFF, -1

kernel32 = ctypes.WinDLL("kernel32")
kernel32.CreateEventW.restype = kernel32.OpenEventW.restype = ctypes.c_void_p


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


def ask_to_open(wait_seconds: float = 10) -> bool:
    """Ask the copy that is running to show its window. False if it doesn't listen."""
    deadline = time.monotonic() + wait_seconds  # it may still be starting
    while not (event := kernel32.OpenEventW(MAY_SEND, False, OPEN)):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.1)
    # Windows only lets the program that was just clicked come to the front, so pass that on.
    ctypes.windll.user32.AllowSetForegroundWindow(ANY_PROGRAM)
    kernel32.SetEvent(ctypes.c_void_p(event))
    kernel32.CloseHandle(ctypes.c_void_p(event))
    return True


def when_asked_to_open(show: Callable[[], None]) -> None:
    """Call show each time another copy is started."""
    event = ctypes.c_void_p(kernel32.CreateEventW(None, False, False, OPEN))

    def wait() -> None:
        while kernel32.WaitForSingleObject(event, FOREVER) == 0:
            show()

    Thread(target=wait, name="open", daemon=True).start()
