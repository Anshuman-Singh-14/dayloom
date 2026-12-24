"""The user's choices for this PC, kept in a small file next to the database."""

from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError


class Settings(BaseModel):
    start_with_windows: bool = False
    translucent: bool = False
    # Percentages, used only while translucent.
    transparency: int = Field(default=75, ge=0, le=100)
    tint: int = Field(default=20, ge=0, le=100)


class SettingsFile:
    def __init__(self, path: Path) -> None:
        self._path = path
        self.listeners: list[Callable[[Settings], None]] = []  # called after every change
        try:
            self.current = Settings.model_validate_json(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, UnicodeDecodeError, ValidationError):
            self.current = Settings()  # first run, or a damaged file

    def save(self, new: Settings) -> Settings:
        self._path.write_text(new.model_dump_json(), encoding="utf-8")
        self.current = new
        for listener in self.listeners:
            listener(new)
        return new
