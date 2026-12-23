"""Run the app: python -m dayloom"""

import os
import sys
from pathlib import Path

from dayloom import popups, single_copy
from dayloom.api import WEB_FOLDER, create_app
from dayloom.desktop import run_window
from dayloom.reminders import ReminderChecker
from dayloom.server import running
from dayloom.settings import SettingsFile
from dayloom.store import Store


def data_folder() -> Path:
    """%LOCALAPPDATA%\\Dayloom, unless DAYLOOM_DATA_DIR says otherwise (for development)."""
    custom = os.environ.get("DAYLOOM_DATA_DIR")
    return Path(custom) if custom else Path(os.environ["LOCALAPPDATA"]) / "Dayloom"


def main() -> None:
    if not (WEB_FOLDER / "index.html").exists():
        sys.exit('The page is not built yet. Run "npm install" and "npm run build" in frontend.')
    folder = data_folder()
    try:
        only_copy = single_copy.lock(folder / "dayloom.lock")
    except single_copy.AlreadyRunning:
        sys.exit("Dayloom is already running. Look for its icon in the tray.")

    popups.set_up()
    with only_copy:
        store = Store(folder / "dayloom.db")
        settings = SettingsFile(folder / "settings.json")
        app = create_app(store, ReminderChecker(store, popups.show_reminder), settings)
        with running(app) as url:
            run_window(url, folder / "dayloom.ico", settings)


if __name__ == "__main__":
    main()
