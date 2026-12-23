"""All database access. Times are stored as UTC text, which sorts in time order."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from dayloom.models import DueReminder, NewTask, Reminder, Task

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id           TEXT PRIMARY KEY,
    title        TEXT NOT NULL,
    due_at       TEXT,
    has_time     INTEGER NOT NULL,
    duration_min INTEGER,
    updated_at   TEXT NOT NULL,
    deleted_at   TEXT
);
CREATE TABLE IF NOT EXISTS reminders (
    id         TEXT PRIMARY KEY,
    task_id    TEXT NOT NULL REFERENCES tasks(id),
    fire_at    TEXT NOT NULL,
    fired_at   TEXT,
    missed     INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);
"""


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


class Store:
    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """One connection per operation, so any thread can use the store."""
        db = sqlite3.connect(self._path, autocommit=False)
        db.row_factory = sqlite3.Row
        try:
            with db:  # commits at the end, or undoes everything after an error
                yield db
        finally:
            db.close()

    def add_task(self, new: NewTask, now: datetime) -> Task:
        task_id = str(uuid4())
        # A reminder time that has already gone by fires straight away instead.
        # The set stops two of those from firing together.
        fire_times = {
            max(new.due_at - timedelta(minutes=offset), now) for offset in new.reminder_offsets_min
        }
        with self._connect() as db:
            db.execute(
                "INSERT INTO tasks (id, title, due_at, has_time, duration_min, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    task_id,
                    new.title,
                    _utc(new.due_at) if new.due_at else None,
                    new.has_time,
                    new.duration_min,
                    _utc(now),
                ),
            )
            db.executemany(
                "INSERT INTO reminders (id, task_id, fire_at, updated_at) VALUES (?, ?, ?, ?)",
                [(str(uuid4()), task_id, _utc(time), _utc(now)) for time in fire_times],
            )
        return next(task for task in self.list_tasks() if str(task.id) == task_id)

    def list_tasks(self) -> list[Task]:
        """Soonest first, tasks without a date last."""
        with self._connect() as db:
            tasks = db.execute(
                "SELECT * FROM tasks WHERE deleted_at IS NULL ORDER BY due_at IS NULL, due_at"
            ).fetchall()
            reminders = db.execute(
                "SELECT * FROM reminders WHERE deleted_at IS NULL ORDER BY fire_at"
            ).fetchall()
        return [
            Task(**task, reminders=[Reminder(**r) for r in reminders if r["task_id"] == task["id"]])
            for task in tasks
        ]

    def claim_due_reminders(self, now: datetime, missed_before: datetime) -> list[DueReminder]:
        """Mark due reminders as fired and return them.

        Finding and marking happen in one UPDATE, so no reminder is ever returned twice.
        """
        with self._connect() as db:
            claimed = db.execute(
                "UPDATE reminders SET fired_at = :now, updated_at = :now, missed = fire_at < :missed"
                " WHERE fired_at IS NULL AND deleted_at IS NULL AND fire_at <= :now"
                " AND task_id IN (SELECT id FROM tasks WHERE deleted_at IS NULL)"
                " RETURNING task_id, fire_at, missed",
                {"now": _utc(now), "missed": _utc(missed_before)},
            ).fetchall()
            due = []
            for reminder in sorted(claimed, key=lambda r: r["fire_at"]):
                task = db.execute(
                    "SELECT title, due_at FROM tasks WHERE id = ?", (reminder["task_id"],)
                ).fetchone()
                due.append(DueReminder(**task, missed=reminder["missed"]))
        return due
