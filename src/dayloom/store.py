"""All database access. Times are stored as UTC text, which sorts in time order."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

from dayloom import history
from dayloom.habits import earliest_reminder, next_due, start_of_day, usual_reminder
from dayloom.models import DueReminder, NewTask, Reminder, Suggestion, Task, TaskChange
from dayloom.scheduling import find_time, length_of
from dayloom.settings import Priority, Settings
from dayloom.timezone import LOCAL

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id           TEXT PRIMARY KEY,
    title        TEXT NOT NULL,
    due_at       TEXT,
    has_time     INTEGER NOT NULL,
    duration_min INTEGER,
    updated_at   TEXT NOT NULL,
    deleted_at   TEXT,
    done_at      TEXT,
    repeat_days  TEXT NOT NULL DEFAULT '[]',
    priority     TEXT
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


class ReminderTooEarly(Exception):
    """A habit's reminder would be due before the habit has come back."""


class TimeTaken(Exception):
    """A suggested time is no longer free."""


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def _columns(new: NewTask) -> tuple:
    due_at = _utc(new.due_at) if new.due_at else None
    repeat_days = json.dumps(sorted(set(new.repeat_days)))
    return new.title, due_at, new.has_time, new.duration_min, repeat_days, new.priority


def _check_reminders(new: NewTask) -> None:
    if new.repeat_days and new.reminder_offsets_min:
        if max(new.reminder_offsets_min) > earliest_reminder(new.due_at, new.repeat_days):
            raise ReminderTooEarly


def _insert(db: sqlite3.Connection, new: NewTask, now: datetime) -> str:
    task_id = str(uuid4())
    db.execute(
        "INSERT INTO tasks"
        " (id, title, due_at, has_time, duration_min, repeat_days, priority, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (task_id, *_columns(new), _utc(now)),
    )
    return task_id


def _add_reminders(
    db: sqlite3.Connection,
    task_id: str,
    new: NewTask,
    offsets: set[int],
    now: datetime,
    earliest: datetime,
) -> None:
    # A reminder time before the earliest one allowed is moved up to it. Of those, only one rings.
    # The others count as fired, so that a habit still has them on its next day.
    times = set()
    for offset in sorted(offsets):
        time = max(new.due_at - timedelta(minutes=offset), earliest)
        db.execute(
            "INSERT INTO reminders (id, task_id, fire_at, fired_at, offset_min, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                str(uuid4()), task_id, _utc(time), _utc(now) if time in times else None,
                offset, _utc(now),
            ),
        )  # fmt: skip
        times.add(time)


def _upgrade(db: sqlite3.Connection) -> None:
    """Add the columns that databases made by older versions don't have."""
    columns = {column["name"] for column in db.execute("PRAGMA table_info(tasks)")}
    if "repeat_days" not in columns:  # before 0.5.0
        db.execute("ALTER TABLE tasks ADD COLUMN repeat_days TEXT NOT NULL DEFAULT '[]'")
    if "priority" not in columns:  # before 0.8.0
        db.execute("ALTER TABLE tasks ADD COLUMN priority TEXT")
    if "done_at" in columns:
        return
    # Version 0.1.0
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
        self._scheduling = Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)
            _upgrade(db)
            history.start(db, _utc(datetime.now(UTC)))

    @contextmanager
    def _connect(self, reading: bool = False) -> Iterator[sqlite3.Connection]:
        """One connection per operation, so any thread can use the store."""
        db = sqlite3.connect(self._path, autocommit=True)
        db.row_factory = sqlite3.Row
        try:
            # IMMEDIATE makes changes wait for each other from the start. Without it, one that
            # reads first fails with "database is locked" if another one is writing.
            db.execute("BEGIN" if reading else "BEGIN IMMEDIATE")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        finally:
            db.close()

    def add_task(self, new: NewTask, now: datetime) -> Task:
        _check_reminders(new)
        with self._connect() as db:
            task_id = _insert(db, new, now)
            # A reminder time that has already gone by fires straight away instead.
            _add_reminders(db, task_id, new, set(new.reminder_offsets_min), now, earliest=now)
            history.record(db, _utc(now), "added", task_id)
        return self._get(task_id)

    def edit_task(self, task_id: UUID, new: NewTask, now: datetime) -> Task:
        """Replace a task's details. Reminders that stay the same don't fire again."""
        _check_reminders(new)
        old = self._get(task_id)
        wanted = set(new.reminder_offsets_min)
        kept = {r.offset_min for r in old.reminders} & wanted if new.due_at == old.due_at else set()
        with self._connect() as db:
            before = history.details_of(db, str(task_id))
            db.execute(
                "UPDATE tasks SET title = ?, due_at = ?, has_time = ?, duration_min = ?,"
                " repeat_days = ?, priority = ?, updated_at = ? WHERE id = ?",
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
            _add_reminders(db, str(task_id), new, wanted - kept, now, earliest=now)
            history.record(db, _utc(now), "changed", str(task_id), before)
        return self._get(task_id)

    def suggest_time(
        self, task_id: UUID, settings: Settings, now: datetime, after: datetime | None
    ) -> Suggestion:
        task = self._get(task_id)
        start = find_time(task, self.list_tasks(), settings, now, after)
        length = length_of(task, settings)
        return Suggestion(start=start, duration_min=length // timedelta(minutes=1))

    def schedule_task(
        self, task_id: UUID, start: datetime, settings: Settings, now: datetime
    ) -> Task:
        """Give a task a time the user approved, but only if it is still free."""
        with self._scheduling:  # one at a time, so two tasks can't take the same slot
            just_before = start - timedelta(microseconds=1)
            suggestion = self.suggest_time(task_id, settings, now, after=just_before)
            if suggestion.start != start:
                raise TimeTaken
            task = self._get(task_id)
            timed = {"due_at": start, "has_time": True, "duration_min": suggestion.duration_min}
            new = NewTask(title=task.title, priority=task.priority, **timed)
            new.reminder_offsets_min = usual_reminder(new, settings, now)
            return self.edit_task(task_id, new, now)

    def change_task(self, task_id: UUID, change: TaskChange, now: datetime) -> None:
        """Tick off or delete a task, or undo that. Its reminders stay silent meanwhile."""
        with self._connect() as db:
            task = db.execute("SELECT * FROM tasks WHERE id = ?", (str(task_id),)).fetchone()
            if task is None:
                raise TaskNotFound
            for column, on, yes, no in (
                ("done_at", change.done, "finished", "unfinished"),
                ("deleted_at", change.deleted, "deleted", "restored"),
            ):
                if on is None or on == bool(task[column]):
                    continue
                db.execute(
                    f"UPDATE tasks SET {column} = ?, updated_at = ? WHERE id = ?",
                    (_utc(now) if on else None, _utc(now), str(task_id)),
                )
                history.record(db, _utc(now), yes if on else no, str(task_id))

    def snooze(self, reminder_id: UUID, until: datetime, now: datetime) -> bool:
        """Let a reminder fire once more. False if an edit has replaced it since."""
        with self._connect() as db:
            snoozed = db.execute(
                "UPDATE reminders SET fire_at = ?, fired_at = NULL, updated_at = ?"
                " WHERE id = ? AND deleted_at IS NULL RETURNING task_id",
                (_utc(until), _utc(now), str(reminder_id)),
            ).fetchall()
            for (task_id,) in snoozed:
                history.record(db, _utc(now), "snoozed", task_id, snoozed_until=_utc(until))
        return bool(snoozed)

    def _get(self, task_id: UUID | str) -> Task:
        for task in self.list_tasks():
            if str(task.id) == str(task_id):
                return task
        raise TaskNotFound

    def last_added(self) -> Task | None:
        """The open task the user added last. A habit that came back by itself doesn't count."""
        with self._connect(reading=True) as db:
            found = db.execute(
                "SELECT task_id FROM history JOIN tasks ON tasks.id = task_id"
                " WHERE action = 'added' AND deleted_at IS NULL AND done_at IS NULL"
                " ORDER BY at DESC LIMIT 1"
            ).fetchone()
        return self._get(found["task_id"]) if found else None

    def list_tasks(self) -> list[Task]:
        """Soonest first, tasks without a date last."""
        with self._connect(reading=True) as db:
            tasks = db.execute(
                "SELECT * FROM tasks WHERE deleted_at IS NULL ORDER BY due_at IS NULL, due_at"
            ).fetchall()
            reminders = db.execute(
                "SELECT * FROM reminders WHERE deleted_at IS NULL ORDER BY fire_at"
            ).fetchall()
        return [
            Task(
                **{**task, "repeat_days": json.loads(task["repeat_days"])},
                reminders=[Reminder(**r) for r in reminders if r["task_id"] == task["id"]],
            )
            for task in tasks
        ]

    def bring_back_habits(self, now: datetime) -> None:
        """Once a habit's day is over, make a new task for its next day.

        The repeat moves to the new task, so a habit can never come back twice.
        """
        for old in self.list_tasks():
            due_at = next_due(old.due_at, old.repeat_days, now) if old.repeat_days else None
            if due_at is None:
                continue
            offsets = {r.offset_min for r in old.reminders}
            new = NewTask(**{**old.model_dump(include=set(NewTask.model_fields)), "due_at": due_at})
            with self._connect() as db:
                moved = db.execute(
                    # A day that wasn't ticked off is dropped, so they don't pile up.
                    "UPDATE tasks SET repeat_days = '[]', updated_at = :now,"
                    " deleted_at = iif(done_at IS NULL, :now, NULL)"
                    " WHERE id = :id AND deleted_at IS NULL AND repeat_days != '[]'",
                    {"now": _utc(now), "id": str(old.id)},
                )
                if moved.rowcount:
                    if old.done_at is None:
                        history.record(db, _utc(now), "skipped", str(old.id))
                    today = start_of_day(now.astimezone(LOCAL).date())
                    _add_reminders(db, _insert(db, new, now), new, offsets, now, earliest=today)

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
                    "SELECT title, due_at, priority FROM tasks WHERE id = ?", (reminder["task_id"],)
                ).fetchone()
                due.append(DueReminder(**reminder, **task))
                action = "missed" if reminder["missed"] else "reminded"
                history.record(db, _utc(now), action, reminder["task_id"])
        return due

    def read_history(
        self,
        priorities: list[Priority],
        search: str = "",
        day: date | None = None,
        limit: int = 100,
    ) -> history.HistoryPage:
        with self._connect(reading=True) as db:
            return history.read(db, priorities, search, day, limit)

    def write_history(self, path: Path, priorities: list[Priority]) -> None:
        with self._connect(reading=True) as db:
            history.write_csv(db, priorities, path)

    def copy_to(self, path: Path) -> None:
        """Copy the whole database. Safe while it is being used."""
        with closing(sqlite3.connect(self._path)) as db, closing(sqlite3.connect(path)) as copy:
            db.backup(copy)

    @staticmethod
    def check(path: Path) -> None:
        """Raises sqlite3.DatabaseError if a file isn't a healthy Dayloom database."""
        with closing(sqlite3.connect(path)) as db:
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("damaged")
            db.execute("SELECT id FROM tasks")

    def restore_from(self, path: Path, made_at: datetime, now: datetime) -> None:
        """Replace all tasks with the ones in a copy. History is only added to."""
        Store(path)  # brings a copy from an older version up to date
        # The default way of connecting can't attach a second database.
        with closing(sqlite3.connect(self._path, autocommit=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("ATTACH ? AS old", (str(path),))
            db.execute("BEGIN IMMEDIATE")
            try:
                # A reminder that has fired since then must not fire twice.
                db.execute(
                    "UPDATE old.reminders AS r SET fired_at = n.fired_at, missed = n.missed"
                    " FROM main.reminders AS n"
                    " WHERE n.id = r.id AND n.fired_at IS NOT NULL AND r.fired_at IS NULL"
                )
                for table in ("tasks", "reminders", "history"):
                    if table != "history":
                        db.execute(f"DELETE FROM main.{table}")
                    info = db.execute(f"PRAGMA main.table_info({table})")
                    columns = ", ".join(column["name"] for column in info)
                    db.execute(
                        f"INSERT OR IGNORE INTO main.{table} ({columns})"
                        f" SELECT {columns} FROM old.{table}"
                    )
                history.record_restore(db, _utc(now), made_at)
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
