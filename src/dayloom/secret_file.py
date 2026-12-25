"""Keeps a secret in a file that only this Windows account can read.

Windows does the encryption (its name for this is DPAPI), so there is no password to manage.
"""

import ctypes
from ctypes import wintypes
from pathlib import Path

from dayloom.safe_file import write_safely

NO_WINDOWS_PROMPTS = 1


class Blob(ctypes.Structure):
    """How Windows passes bytes around: a length and a pointer."""

    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def _convert(function: str, data: bytes) -> bytes:
    source = ctypes.create_string_buffer(data, len(data))
    before, after = Blob(len(data), ctypes.addressof(source)), Blob()
    convert = getattr(ctypes.WinDLL("crypt32", use_last_error=True), function)
    if not convert(
        ctypes.byref(before), None, None, None, None, NO_WINDOWS_PROMPTS, ctypes.byref(after)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(after.data, after.size)
    finally:
        ctypes.WinDLL("kernel32").LocalFree(ctypes.c_void_p(after.data))


class SecretFile:
    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self) -> str | None:
        try:
            return _convert("CryptUnprotectData", self._path.read_bytes()).decode()
        except OSError:  # not saved, damaged, or copied from another account
            return None

    def save(self, secret: str) -> None:
        write_safely(self._path, _convert("CryptProtectData", secret.encode()))

    def delete(self) -> None:
        self._path.unlink(missing_ok=True)
