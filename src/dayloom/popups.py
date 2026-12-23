"""Shows reminders as Windows popups."""

import pingpost
from pingpost.windows import WindowsPopup

from dayloom.models import DueReminder
from dayloom.timezone import LOCAL


def set_up() -> None:
    pingpost.register("windows", WindowsPopup("Dayloom"))


def show_reminder(reminder: DueReminder) -> None:
    title = f"Missed: {reminder.title}" if reminder.missed else reminder.title
    due = f"{reminder.due_at.astimezone(LOCAL):%a %d %b, %I:%M %p}"
    pingpost.send(pingpost.Message(channel="windows", title=title, body=f"Due {due}"))
