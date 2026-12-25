from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    model_validator,
)

ONE_YEAR_MIN = 366 * 24 * 60


class NewTask(BaseModel):
    """What the API accepts. The field names match switchboard's ActionResult."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1)
    due_at: AwareDatetime | None = None
    has_time: bool = False
    reminder_offsets_min: list[Annotated[NonNegativeInt, Field(le=ONE_YEAR_MIN)]] = []
    duration_min: PositiveInt | None = None
    repeat_days: list[Annotated[NonNegativeInt, Field(le=6)]] = []  # 0 is Monday
    priority: str | None = None  # the id of a Priority in Settings

    @model_validator(mode="after")
    def reminders_need_a_time(self) -> Self:
        if self.has_time and self.due_at is None:
            raise ValueError("has_time needs a due_at")
        if self.reminder_offsets_min and not self.has_time:
            raise ValueError("a reminder needs a due date with a time")
        if self.repeat_days and self.due_at is None:
            raise ValueError("a repeating task needs a first date")
        if self.due_at and not 2000 <= self.due_at.year < 3000:
            raise ValueError("not a year to plan for")  # some of them can't be shown either
        return self


class TaskChange(BaseModel):
    """Tick off or delete a task, or undo that. Leave out what should stay the same."""

    done: bool | None = None
    deleted: bool | None = None


class Reminder(BaseModel):
    id: UUID
    offset_min: int  # minutes before the task is due
    fire_at: datetime
    fired_at: datetime | None = None
    missed: bool = False


class Task(BaseModel):
    id: UUID
    title: str
    due_at: datetime | None
    has_time: bool
    duration_min: int | None
    repeat_days: list[int]
    priority: str | None
    done_at: datetime | None
    updated_at: datetime
    reminders: list[Reminder]


class Suggestion(BaseModel):
    """A free time for a task. start is None when there isn't one."""

    start: datetime | None
    duration_min: int


class ScheduledTime(BaseModel):
    """A suggested time that the user approved."""

    start: AwareDatetime


class DueReminder(BaseModel):
    """A reminder that should be shown now."""

    id: UUID
    task_id: UUID
    title: str
    due_at: datetime
    priority: str | None = None
    missed: bool
