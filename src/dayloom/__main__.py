"""Run the app: python -m dayloom"""

import ctypes
import os
import sys
from pathlib import Path

from dayloom import popups, single_copy, startup, updates
from dayloom.api import WEB_FOLDER, create_app
from dayloom.backup import Backups
from dayloom.desktop import run_window
from dayloom.ears import Ears
from dayloom.gemini import Gemini
from dayloom.icon import save_icon
from dayloom.models import DueReminder
from dayloom.popup_window import PopupWindow
from dayloom.reminders import ReminderChecker
from dayloom.secret_file import SecretFile
from dayloom.server import CannotStart, running
from dayloom.settings import SettingsFile
from dayloom.sound import Sound
from dayloom.store import Store
from dayloom.telegram import Telegram
from dayloom.voice import Voice
from dayloom.wake_name import WakeName


IS_EXE = getattr(sys, "frozen", False)  # PyInstaller sets this inside Dayloom.exe


def data_folder() -> Path:
    """%LOCALAPPDATA%\\Dayloom, unless DAYLOOM_DATA_DIR says otherwise (for development)."""
    custom = os.environ.get("DAYLOOM_DATA_DIR")
    return Path(custom) if custom else Path(os.environ["LOCALAPPDATA"]) / "Dayloom"


def stop(message: str) -> None:
    """Say why Dayloom can't start. Dayloom.exe has no console, so it needs a message box."""
    if IS_EXE:
        ctypes.windll.user32.MessageBoxW(None, message, "Dayloom", 0)
        sys.exit(1)
    sys.exit(message)


def main() -> None:
    if not (WEB_FOLDER / "index.html").exists():
        stop('The page is not built yet. Run "npm install" and "npm run build" in frontend.')
    hidden = startup.HIDDEN in sys.argv  # Windows started us, not the user
    folder = data_folder()
    try:
        only_copy = single_copy.lock(folder / "dayloom.lock")
    except single_copy.AlreadyRunning:
        if hidden or single_copy.ask_to_open():
            sys.exit()
        stop("Dayloom is already running. Look for its icon in the tray.")
    single_copy.tell_installer()

    if IS_EXE:  # no console, so keep errors from this run in a file
        sys.stdout = sys.stderr = (folder / "dayloom.log").open("w", encoding="utf8", buffering=1)

    icon_file = folder / "dayloom.ico"  # the window only takes the icon as a file
    save_icon(icon_file)
    with only_copy:
        store = Store(folder / "dayloom.db")
        settings = SettingsFile(folder / "settings.json")
        sound = Sound(settings, folder / "sounds")
        popup_window = PopupWindow(settings)
        settings.listeners.append(popup_window.change)
        reminders = popups.set_up(store, sound, popup_window, settings)
        settings.listeners.append(startup.apply)
        if IS_EXE and settings.current.start_with_windows:
            startup.apply(settings.current)  # the exe may have been moved since
        gemini = Gemini(SecretFile(folder / "gemini.key"))
        voice = Voice(folder / "voice", microphone=sound)
        backups = Backups(store, settings, folder)
        telegram_key = SecretFile(folder / "telegram.key")
        telegram = Telegram(
            telegram_key, store, settings, voice, gemini, reminders.answered_elsewhere
        )

        def notify(reminder: DueReminder) -> None:
            telegram.remind(reminder)
            popups.show_reminder(reminder)

        checker = ReminderChecker(store, notify)
        name = WakeName(folder / "wake_word.json")
        ears = Ears(store, settings, voice, gemini, sound, reminders, name)
        app = create_app(
            store, checker, settings, voice, gemini, sound, reminders, backups, telegram, ears
        )
        try:
            with running(app) as url:
                updates.start(folder / "update_check.txt", settings, reminders)
                run_window(url, icon_file, settings, reminders, hidden)
        except CannotStart as problem:
            stop(str(problem))


if __name__ == "__main__":
    main()
