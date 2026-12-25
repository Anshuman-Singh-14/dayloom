"""Daily copies of the user's tasks, settings and sounds, and going back to one of them.

A backup is a zip file. Next to them is history.csv, which can be opened in Excel. The Gemini key
is left out, because it is encrypted for this PC and could not be used on another one.
"""

import logging
import os
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from pydantic import BaseModel

from dayloom.settings import Settings, SettingsFile
from dayloom.store import Store
from dayloom.timezone import LOCAL

DAYS_KEPT = 7
SAFETY_COPIES_KEPT = 3  # made just before going back to a backup
SUBFOLDER = "Dayloom backups"  # inside the folder the user picks
NAME = re.compile(r"Dayloom (\d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d)( before restore)?\.zip")
TIME = "%Y-%m-%d %H.%M.%S"
# These describe this PC, so a backup doesn't change them.
KEPT_SETTINGS = {
    "backups_on", "backup_folder", "start_with_windows", "microphone", "speaker", "hands_free"
}  # fmt: skip

log = logging.getLogger(__name__)


class BackupProblem(Exception):
    """The message is shown to the user."""


class Backup(BaseModel):
    name: str
    made_at: datetime
    before_restore: bool


class BackupStatus(BaseModel):
    folder: str
    backups: list[Backup]  # newest first
    problem: str | None  # why the last daily backup failed


class Backups:
    def __init__(self, store: Store, settings: SettingsFile, data_folder: Path) -> None:
        self._store, self._settings, self._data = store, settings, data_folder
        self._problem: str | None = None
        self._lock = Lock()  # one backup or restore at a time
        self._stop = Event()
        self._thread = Thread(target=self._run, name="backups", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join()

    def status(self) -> BackupStatus:
        return BackupStatus(
            folder=str(self._folder()), backups=self._list(), problem=self._problem
        )

    def open_folder(self) -> None:
        try:
            self._folder().mkdir(exist_ok=True)
            os.startfile(self._folder())
        except OSError:
            raise BackupProblem(self._unreachable()) from None

    def check(self, now: datetime) -> None:
        """Make today's backup if there is none yet."""
        if not self._settings.current.backups_on:
            self._problem = None
            return
        days = {b.made_at.date() for b in self._list() if not b.before_restore}
        # A new, empty Dayloom shouldn't push out the backups of an old PC.
        if now.astimezone(LOCAL).date() in days or not self._store.list_tasks():
            return
        try:
            self.make(now)
        except BackupProblem as problem:
            self._problem = str(problem)

    def make(self, now: datetime) -> None:
        with self._lock:
            self._make(now)
            self._problem = None

    def restore(self, name: str, now: datetime) -> None:
        """Go back to a backup. What there is now is saved first, and no history is lost."""
        with self._lock:
            chosen = next((backup for backup in self._list() if backup.name == name), None)
            if chosen is None:
                raise BackupProblem("That backup isn't there any more.")
            with TemporaryDirectory(dir=self._data, ignore_cleanup_errors=True) as folder:
                try:
                    with ZipFile(self._folder() / name) as backup:
                        database = Path(backup.extract("dayloom.db", folder))
                        settings = Settings.model_validate_json(backup.read("settings.json"))
                        # Path(...).name, so a file can never end up in another folder
                        sounds = {
                            Path(file).name: backup.read(file)
                            for file in backup.namelist()
                            if file.startswith("sounds/")
                        }
                    Store.check(database)
                except (OSError, BadZipFile, KeyError, ValueError, sqlite3.DatabaseError):
                    log.exception("Could not read the backup %s", name)
                    raise BackupProblem("That backup can't be read. Try another one.") from None
                self._make(now, before_restore=True)
                self._store.restore_from(database, chosen.made_at, now)
            (self._data / "sounds").mkdir(exist_ok=True)
            for file, sound in sounds.items():
                if not (self._data / "sounds" / file).exists():
                    (self._data / "sounds" / file).write_bytes(sound)
            kept = self._settings.current.model_dump(include=KEPT_SETTINGS)
            self._settings.save(settings.model_copy(update=kept))

    def _make(self, now: datetime, before_restore: bool = False) -> None:
        folder = self._folder()
        name = f"Dayloom {now.astimezone(LOCAL):{TIME}}{' before restore' * before_restore}.zip"
        unfinished = folder / "unfinished backup.tmp"
        try:
            # Not "parents": a missing USB drive or folder should be noticed, not created.
            folder.mkdir(exist_ok=True)
            with TemporaryDirectory(dir=self._data, ignore_cleanup_errors=True) as temporary:
                database = Path(temporary) / "dayloom.db"
                self._store.copy_to(database)
                with ZipFile(unfinished, "w", ZIP_DEFLATED) as backup:
                    backup.write(database, "dayloom.db")
                    backup.writestr("settings.json", self._settings.current.model_dump_json())
                    for sound in (self._data / "sounds").glob("*.*"):
                        backup.write(sound, f"sounds/{sound.name}")
            with ZipFile(unfinished) as backup:
                if backup.testzip():
                    raise OSError("the backup was damaged while it was written")
            unfinished.replace(folder / name)  # only now does it count as a backup
        except (OSError, BadZipFile):
            log.exception("Could not make a backup")
            raise BackupProblem(self._unreachable()) from None
        self._write_history()
        self._remove_old()

    def _write_history(self) -> None:
        try:
            self._store.write_history(
                self._folder() / "history.csv", self._settings.current.priorities
            )
        except OSError:  # Excel locks a file while it is open. The next backup writes it again.
            log.warning("Could not write history.csv")

    def _remove_old(self) -> None:
        """Keep the newest backup of each of the last days, and a few safety copies."""
        daily: dict = {}
        for backup in self._list():
            if not backup.before_restore:
                daily.setdefault(backup.made_at.date(), backup)
        safety = [backup for backup in self._list() if backup.before_restore]
        kept = [*list(daily.values())[:DAYS_KEPT], *safety[:SAFETY_COPIES_KEPT]]
        for backup in self._list():
            if backup not in kept:
                try:
                    (self._folder() / backup.name).unlink()
                except OSError:
                    log.warning("Could not remove the old backup %s", backup.name)

    def _list(self) -> list[Backup]:
        found = []
        try:
            for file in self._folder().iterdir():
                if match := NAME.fullmatch(file.name):  # never touch the user's other files
                    made_at = datetime.strptime(match[1], TIME).replace(tzinfo=LOCAL)
                    found.append(
                        Backup(name=file.name, made_at=made_at, before_restore=bool(match[2]))
                    )
        except OSError:  # no folder yet, or the drive isn't connected
            return []
        return sorted(found, key=lambda backup: backup.made_at, reverse=True)

    def _folder(self) -> Path:
        chosen = self._settings.current.backup_folder
        return Path(chosen) / SUBFOLDER if chosen else self._data / "backups"

    def _unreachable(self) -> str:
        return f"Couldn't save to {self._folder()}. Is the folder still there, with enough space?"

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.check(datetime.now(UTC))
            except Exception:  # keep checking, whatever goes wrong
                log.exception("Backup check failed")
            self._stop.wait(60)
