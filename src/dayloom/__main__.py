"""Run the backend: python -m dayloom"""

import os
from pathlib import Path
from zoneinfo import ZoneInfo

import uvicorn

from dayloom.api import HOST, PORT, create_app
from dayloom.models import DueReminder
from dayloom.reminders import ReminderChecker
from dayloom.store import Store

DISPLAY_TIMEZONE = ZoneInfo("Asia/Kolkata")


def data_folder() -> Path:
    """%LOCALAPPDATA%\\Dayloom, unless DAYLOOM_DATA_DIR says otherwise (for development)."""
    custom = os.environ.get("DAYLOOM_DATA_DIR")
    return Path(custom) if custom else Path(os.environ["LOCALAPPDATA"]) / "Dayloom"


def print_reminder(reminder: DueReminder) -> None:
    """Stands in for the Windows popup until step 6."""
    due = reminder.due_at.astimezone(DISPLAY_TIMEZONE)
    label = "MISSED REMINDER" if reminder.missed else "REMINDER"
    print(f"{label}: {reminder.title}, due {due:%d %b %I:%M %p}", flush=True)


def main() -> None:
    store = Store(data_folder() / "dayloom.db")
    app = create_app(store, ReminderChecker(store, print_reminder))
    uvicorn.run(app, host=HOST, port=PORT)


if __name__ == "__main__":
    main()
