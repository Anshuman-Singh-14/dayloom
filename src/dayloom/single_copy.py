"""Makes sure only one copy of Dayloom runs."""

import msvcrt
from pathlib import Path
from typing import IO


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
