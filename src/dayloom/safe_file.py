"""Saves small files so that a crash or a power cut can't leave half of one."""

import os
from pathlib import Path
from uuid import uuid4


def write_safely(path: Path, data: bytes) -> None:
    """Write next to the file first, then swap them. There is always a whole file."""
    new = path.with_name(f"{path.name}.{uuid4().hex}.tmp")
    try:
        with new.open("wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())  # really on the disk, not only on its way
        new.replace(path)
    finally:
        new.unlink(missing_ok=True)
