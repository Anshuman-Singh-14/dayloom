"""What the Telegram chat should show right now. telegram.py makes the chat match it."""

from datetime import datetime, timedelta
from itertools import groupby
from uuid import UUID

from pydantic import BaseModel

from dayloom.models import Task
from dayloom.timezone import LOCAL

# Telegram allows 4096 characters in a message.
MOST_TASKS, LONGEST_TITLE = 25, 60


class Alert(BaseModel):
    """A reminder that was sent to the chat."""

    message_id: int
    text: str
    reminder_id: UUID
    task_id: UUID
    title: str
    state: str = ""  # what is written below it now


def task_list(tasks: list[Task], now: datetime) -> str:
    """The open tasks, one day after another. The tasks must be sorted, soonest first."""
    today = now.astimezone(LOCAL).date()

    def heading(task: Task) -> str:
        if task.due_at is None:
            return "No date"
        day = task.due_at.astimezone(LOCAL).date()
        if day < today:
            return "Overdue"
        names = {today: "Today", today + timedelta(days=1): "Tomorrow"}
        return names.get(day, f"{day:%a %d %b}")

    def line(task: Task) -> str:
        title = task.title
        if len(title) > LONGEST_TITLE:
            title = title[:LONGEST_TITLE] + "…"
        if not task.has_time:
            return f"• {title}"
        return f"• {task.due_at.astimezone(LOCAL):%I:%M %p}: {title}"

    planned = [task for task in tasks if task.done_at is None]
    if not planned:
        return "📋 Nothing planned."
    parts = ["📋 Your tasks"]
    for name, group in groupby(planned[:MOST_TASKS], heading):
        parts.append("\n".join([name, *map(line, group)]))
    if len(planned) > MOST_TASKS:
        parts.append(f"…and {len(planned) - MOST_TASKS} more in Dayloom")
    return "\n\n".join(parts)


def alert_state(alert: Alert, tasks: list[Task]) -> str:
    """What happened to a reminder's task since it was sent. Empty if it still needs an answer."""
    task = next((task for task in tasks if task.id == alert.task_id), None)
    if task is None:
        return "✗ No longer on your list"
    if task.done_at:
        return "✓ Done"
    reminder = next((r for r in task.reminders if r.id == alert.reminder_id), None)
    if reminder is None or task.title != alert.title:
        due = f", {task.due_at.astimezone(LOCAL):%a %d %b, %I:%M %p}" if task.has_time else ""
        return f"Changed to: {task.title}{due}"
    if reminder.fired_at is None:
        return f"Snoozed until {reminder.fire_at.astimezone(LOCAL):%I:%M %p}"
    return ""
