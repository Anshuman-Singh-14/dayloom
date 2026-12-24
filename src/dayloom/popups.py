"""Shows reminders as Windows popups and carries out their buttons."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pingpost
from pingpost.windows import WindowsPopup

from dayloom.models import DueReminder, TaskChange
from dayloom.store import Store
from dayloom.timezone import LOCAL

SNOOZE_MIN = 10


def set_up(icon_file: Path, store: Store) -> None:
    popup = WindowsPopup(
        "Dayloom",
        app_id="Dayloom.App",
        icon=icon_file,
        on_click=lambda value: handle_click(value, store, datetime.now(UTC)),
    )
    pingpost.register("windows", popup)


def show_reminder(reminder: DueReminder) -> None:
    title = f"Missed: {reminder.title}" if reminder.missed else reminder.title
    due = f"{reminder.due_at.astimezone(LOCAL):%a %d %b, %I:%M %p}"
    buttons = [
        pingpost.Button(label=f"Snooze {SNOOZE_MIN} min", value=f"snooze:{reminder.id}"),
        pingpost.Button(label="Done", value=f"done:{reminder.task_id}"),
    ]
    pingpost.send(
        pingpost.Message(channel="windows", title=title, body=f"Due {due}", buttons=buttons)
    )


def handle_click(value: str, store: Store, now: datetime) -> None:
    action, _, id = value.partition(":")
    if action == "snooze":
        store.snooze(UUID(id), now + timedelta(minutes=SNOOZE_MIN), now)
    elif action == "done":
        store.change_task(UUID(id), TaskChange(done=True), now)
