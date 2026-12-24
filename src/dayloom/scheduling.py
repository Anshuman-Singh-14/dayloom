"""Finds a free time for a task that doesn't have one."""

from datetime import UTC, datetime, timedelta

from dayloom.habits import start_of_day
from dayloom.models import Task
from dayloom.settings import Settings
from dayloom.timezone import LOCAL

STEP = timedelta(minutes=15)
DAYS_AHEAD = 14


def length_of(task: Task, settings: Settings) -> timedelta:
    return timedelta(minutes=task.duration_min or settings.usual_length_min)


def find_time(
    task: Task,
    others: list[Task],
    settings: Settings,
    now: datetime,
    after: datetime | None = None,
) -> datetime | None:
    """The first free start, later than "after" if given. None if there isn't one."""
    # A habit's time would have to be free on every day it repeats, so we don't guess one.
    if task.has_time or task.done_at or task.repeat_days:
        return None
    today = now.astimezone(LOCAL).date()
    days = [today + timedelta(n) for n in range(DAYS_AHEAD)]
    if task.due_at and task.due_at.astimezone(LOCAL).date() >= today:
        days = [task.due_at.astimezone(LOCAL).date()]  # keep the date that was chosen

    length = length_of(task, settings)
    for day in days:
        start = start_of_day(day) + timedelta(hours=settings.suggest_from_hour)
        closes = start_of_day(day) + timedelta(hours=settings.suggest_until_hour)
        while start + length <= closes:
            wanted = start >= now and (after is None or start > after)
            if wanted and not any(_clashes(o, settings, start, start + length) for o in others):
                return start.astimezone(UTC)
            start += STEP
    return None


def _clashes(other: Task, settings: Settings, start: datetime, end: datetime) -> bool:
    if not other.has_time or other.done_at:
        return False
    first = other.due_at.astimezone(LOCAL)
    starts = [first]
    # A habit also takes up the days it will come back on. The day before counts
    # too, because something late in the evening can run past midnight.
    for day in (start.date() - timedelta(1), start.date()):
        if day > first.date() and day.weekday() in other.repeat_days:
            starts.append(datetime.combine(day, first.time(), LOCAL))
    length = length_of(other, settings)
    return any(begin < end and start < begin + length for begin in starts)
