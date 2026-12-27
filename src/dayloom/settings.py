"""The user's choices for this PC, kept in a small file next to the database."""

from collections.abc import Callable
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field, ValidationError, model_validator

from dayloom.safe_file import write_safely


class Priority(BaseModel):
    id: str = Field(min_length=1)  # what tasks remember, so the name can change
    name: str = Field(min_length=1)
    color: str = Field(pattern="^#[0-9a-f]{6}$")
    # One of the user's sound files, or empty for the jingle. None means the usual alarm.
    alarm: str | None = None


PRIORITIES = [
    Priority(id="low", name="Low", color="#3fa7d6"),
    Priority(id="medium", name="Medium", color="#f2a600"),
    Priority(id="high", name="High", color="#ec4647"),
]


class Settings(BaseModel):
    start_with_windows: bool = False
    check_updates: bool = True  # ask GitHub for a newer version, once a week
    translucent: bool = False
    # Percentages, used only while translucent.
    blur: int = Field(default=100, ge=0, le=100)
    transparency: int = Field(default=75, ge=0, le=100)
    tint: int = Field(default=20, ge=0, le=100)
    # For tasks with a time that don't mention a reminder. None means no reminder.
    usual_reminder_min: int | None = Field(default=0, ge=0, le=24 * 60)
    # Names of sound devices. Empty means the one Windows uses.
    microphone: str = ""
    speaker: str = ""
    hands_free: bool = False  # listen for "Hey Nozick" all the time
    alarm: str = ""  # one of the user's own sound files. Empty means Dayloom's jingle
    keep_popups: bool = False  # a reminder stays until it is answered, not only while it rings
    priorities_on: bool = True  # turning this off keeps the list, and every task's priority
    priorities: list[Priority] = PRIORITIES
    telegram_reminders: bool = True  # only used once a bot is connected
    backups_on: bool = True
    backup_folder: str = ""  # empty means next to the database
    # Used when suggesting a free time. The hours are Indian time, and 24 is midnight.
    suggest_from_hour: int = Field(default=9, ge=0, le=23)
    suggest_until_hour: int = Field(default=21, ge=1, le=24)
    usual_length_min: int = Field(default=60, ge=5, le=720)  # for tasks that don't say
    setup_done: bool = False  # the first-run questions have been answered

    def find_priority(self, id: str | None) -> Priority | None:
        """None if the task has no priority, it was removed, or priorities are off."""
        found = (priority for priority in self.priorities if priority.id == id)
        return next(found, None) if self.priorities_on else None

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
        write_safely(self._path, new.model_dump_json().encode())
        self.current = new
        for listener in self.listeners:
            listener(new)
        return new
