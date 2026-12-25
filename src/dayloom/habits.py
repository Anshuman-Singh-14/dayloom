"""Works out when a repeating task comes back. Days are numbered from 0, Monday."""

from datetime import UTC, date, datetime, time, timedelta

from dayloom.models import NewTask
from dayloom.settings import Settings
from dayloom.timezone import LOCAL

DAY_MIN = 24 * 60


def start_of_day(day: date) -> datetime:
    return datetime.combine(day, time(), LOCAL)


def next_due(due_at: datetime, repeat_days: list[int], now: datetime) -> datetime | None:
    """The next time a habit is due, or None while its current day isn't over."""
    due, today = due_at.astimezone(LOCAL), now.astimezone(LOCAL).date()
    if due.date() >= today:
        return None
    week = (today + timedelta(n) for n in range(7))
    day = next(day for day in week if day.weekday() in repeat_days)
    return datetime.combine(day, due.time(), LOCAL).astimezone(UTC)


def earliest_reminder(due_at: datetime, repeat_days: list[int]) -> int:
    """How many minutes before it's due a habit can remind you.

    It comes back at midnight after its last day, so it can't remind you before that.
    """
    days = sorted(set(repeat_days))
    days_between = min((b - a - 1) % 7 for a, b in zip(days, days[1:] + days[:1], strict=True))
    due = due_at.astimezone(LOCAL)
    return days_between * DAY_MIN + due.hour * 60 + due.minute


def usual_reminder(task: NewTask, settings: Settings, now: datetime) -> list[int]:
    """The reminder from Settings, for a task that doesn't mention one."""
    minutes = settings.usual_reminder_min
    if minutes is None or not task.has_time or task.due_at <= now:
        return []
    if task.repeat_days:  # these are for every day it comes back, not only for the first
        return [min(minutes, earliest_reminder(task.due_at, task.repeat_days))]
    if task.due_at - timedelta(minutes=minutes) < now:
        return [0]  # too late for that, so remind when it's due
    return [minutes]
