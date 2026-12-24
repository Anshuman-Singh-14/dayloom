"""Checks the database for due reminders, and habits to bring back, every few seconds."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from threading import Event, Thread

from dayloom.models import DueReminder
from dayloom.store import Store

Notify = Callable[[DueReminder], None]

LATE = timedelta(minutes=1)  # e.g. the laptop was asleep
log = logging.getLogger(__name__)


class ReminderChecker:
    def __init__(self, store: Store, notify: Notify, every_seconds: float = 5) -> None:
        self._store = store
        self._notify = notify
        self._every_seconds = every_seconds
        self._opened_at = datetime.now(UTC)
        self._stop = Event()
        self._thread = Thread(target=self._run, name="reminders", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join()

    def check(self, now: datetime) -> None:
        # Missed: due before the app opened, or noticed more than a minute late.
        missed_before = max(self._opened_at, now - LATE)
        for reminder in self._store.claim_due_reminders(now, missed_before):
            try:
                self._notify(reminder)
            except Exception:
                log.exception("Could not show the reminder for %r", reminder.title)
        # Afterwards, so a reminder missed yesterday is still shown first.
        self._store.bring_back_habits(now)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.check(datetime.now(UTC))
            except Exception:  # keep checking, whatever goes wrong
                log.exception("Reminder check failed")
            self._stop.wait(self._every_seconds)
