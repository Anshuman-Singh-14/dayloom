"""The user's choices for this PC, kept in a small file next to the database."""

from collections.abc import Callable
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field, ValidationError, model_validator


class Settings(BaseModel):
    start_with_windows: bool = False
    translucent: bool = False
    # Percentages, used only while translucent.
    transparency: int = Field(default=75, ge=0, le=100)
    tint: int = Field(default=20, ge=0, le=100)
    # Used when suggesting a free time. The hours are Indian time, and 24 is midnight.
    suggest_from_hour: int = Field(default=9, ge=0, le=23)
    suggest_until_hour: int = Field(default=21, ge=1, le=24)
    usual_length_min: int = Field(default=60, ge=5, le=720)  # for tasks that don't say
    setup_done: bool = False  # the first-run questions have been answered

    @model_validator(mode="after")
    def hours_in_order(self) -> Self:
        if self.suggest_from_hour >= self.suggest_until_hour:
            raise ValueError("the first hour must come before the last")
        return self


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
