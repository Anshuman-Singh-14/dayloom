"""Run the app: python -m dayloom"""

import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from dayloom import single_copy
from dayloom.api import WEB_FOLDER, create_app
from dayloom.desktop import run_window
from dayloom.models import DueReminder
from dayloom.reminders import ReminderChecker
from dayloom.server import running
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
    if not (WEB_FOLDER / "index.html").exists():
        sys.exit('The page is not built yet. Run "npm install" and "npm run build" in frontend.')
    folder = data_folder()
    try:
        only_copy = single_copy.lock(folder / "dayloom.lock")
    except single_copy.AlreadyRunning:
        sys.exit("Dayloom is already running. Look for its icon in the tray.")

    with only_copy:
        store = Store(folder / "dayloom.db")
        with running(create_app(store, ReminderChecker(store, print_reminder))) as url:
            run_window(url)


if __name__ == "__main__":
    main()
