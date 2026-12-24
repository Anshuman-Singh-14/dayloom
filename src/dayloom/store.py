"""All database access. Times are stored as UTC text, which sorts in time order."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from dayloom.models import DueReminder, NewTask, Reminder, Task, TaskChange

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id           TEXT PRIMARY KEY,
    title        TEXT NOT NULL,
    due_at       TEXT,
    has_time     INTEGER NOT NULL,
    duration_min INTEGER,
    updated_at   TEXT NOT NULL,
    deleted_at   TEXT,
    done_at      TEXT
);
CREATE TABLE IF NOT EXISTS reminders (
    id         TEXT PRIMARY KEY,
    task_id    TEXT NOT NULL REFERENCES tasks(id),
    fire_at    TEXT NOT NULL,
    fired_at   TEXT,
    missed     INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    offset_min INTEGER NOT NULL DEFAULT 0
);
"""


class TaskNotFound(Exception):
    pass


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def _columns(new: NewTask) -> tuple:
    return new.title, _utc(new.due_at) if new.due_at else None, new.has_time, new.duration_min


def _add_reminders(
    db: sqlite3.Connection, task_id: str, new: NewTask, offsets: set[int], now: datetime
) -> None:
    # A reminder time that has already gone by fires straight away instead.
    # Using the time as the key stops two of those from firing together.
    times = {max(new.due_at - timedelta(minutes=offset), now): offset for offset in offsets}
    db.executemany(
        "INSERT INTO reminders (id, task_id, fire_at, offset_min, updated_at)"
        " VALUES (?, ?, ?, ?, ?)",
        [(str(uuid4()), task_id, _utc(time), offset, _utc(now)) for time, offset in times.items()],
    )


def _upgrade(db: sqlite3.Connection) -> None:
    """Add the columns that databases made by version 0.1.0 don't have."""
    if any(column["name"] == "done_at" for column in db.execute("PRAGMA table_info(tasks)")):
        return
    db.execute("ALTER TABLE tasks ADD COLUMN done_at TEXT")
    db.execute("ALTER TABLE reminders ADD COLUMN offset_min INTEGER NOT NULL DEFAULT 0")
    # julianday counts in days, and a day has 1440 minutes.
    db.execute(
        "UPDATE reminders SET offset_min = (SELECT round((julianday(due_at)"
        " - julianday(fire_at)) * 1440) FROM tasks WHERE tasks.id = task_id)"
    )


class Store:
    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)
            _upgrade(db)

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
        with self._connect() as db:
            db.execute(
                "INSERT INTO tasks (id, title, due_at, has_time, duration_min, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (task_id, *_columns(new), _utc(now)),
            )
            _add_reminders(db, task_id, new, set(new.reminder_offsets_min), now)
        return self._get(task_id)

    def edit_task(self, task_id: UUID, new: NewTask, now: datetime) -> Task:
        """Replace a task's details. Reminders that stay the same don't fire again."""
        old = self._get(task_id)
        wanted = set(new.reminder_offsets_min)
        kept = {r.offset_min for r in old.reminders} & wanted if new.due_at == old.due_at else set()
        with self._connect() as db:
            db.execute(
                "UPDATE tasks SET title = ?, due_at = ?, has_time = ?, duration_min = ?,"
                " updated_at = ? WHERE id = ?",
                (*_columns(new), _utc(now), str(task_id)),
            )
            db.executemany(
                "UPDATE reminders SET deleted_at = ?, updated_at = ? WHERE id = ?",
                [
                    (_utc(now), _utc(now), str(r.id))
                    for r in old.reminders
                    if r.offset_min not in kept
                ],
            )
            _add_reminders(db, str(task_id), new, wanted - kept, now)
        return self._get(task_id)

    def change_task(self, task_id: UUID, change: TaskChange, now: datetime) -> None:
        """Tick off or delete a task, or undo that. Its reminders stay silent meanwhile."""
        with self._connect() as db:
            for column, on in (("done_at", change.done), ("deleted_at", change.deleted)):
                if on is None:
                    continue
                changed = db.execute(
                    f"UPDATE tasks SET {column} = ?, updated_at = ? WHERE id = ?",
                    (_utc(now) if on else None, _utc(now), str(task_id)),
                )
                if not changed.rowcount:
                    raise TaskNotFound

    def snooze(self, reminder_id: UUID, until: datetime, now: datetime) -> None:
        """Let a reminder fire once more. Does nothing if an edit has replaced it since."""
        with self._connect() as db:
            db.execute(
                "UPDATE reminders SET fire_at = ?, fired_at = NULL, updated_at = ?"
                " WHERE id = ? AND deleted_at IS NULL",
                (_utc(until), _utc(now), str(reminder_id)),
            )

    def _get(self, task_id: UUID | str) -> Task:
        for task in self.list_tasks():
            if str(task.id) == str(task_id):
                return task
        raise TaskNotFound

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
                " AND task_id IN (SELECT id FROM tasks WHERE deleted_at IS NULL AND done_at IS NULL)"
                " RETURNING id, task_id, fire_at, missed",
                {"now": _utc(now), "missed": _utc(missed_before)},
            ).fetchall()
            due = []
            for reminder in sorted(claimed, key=lambda r: r["fire_at"]):
                task = db.execute(
                    "SELECT title, due_at FROM tasks WHERE id = ?", (reminder["task_id"],)
                ).fetchone()
                due.append(DueReminder(**reminder, **task))
        return due
