"""A permanent record of everything that happens to tasks. Entries are only ever added.

Each entry keeps the task's details as they were at that moment, so it stays true even when the
task is edited later. store.py adds entries together with the change they describe.
"""

import csv
import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import BaseModel

from dayloom.habits import start_of_day
from dayloom.settings import Priority
from dayloom.timezone import LOCAL

SCHEMA = """
CREATE TABLE history (
    id      TEXT PRIMARY KEY,
    at      TEXT NOT NULL,
    task_id TEXT NOT NULL,
    action  TEXT NOT NULL,  -- one of ACTIONS
    task    TEXT NOT NULL,  -- the task's details afterwards, as JSON
    before  TEXT            -- its details before, when it was changed
)
"""
ACTIONS = {
    "existing": "Already here",  # an open task from before there was a history
    "added": "Added",
    "changed": "Changed",
    "reminded": "Reminded",
    "missed": "Missed reminder",
    "snoozed": "Snoozed",
    "finished": "Finished",
    "unfinished": "Not finished after all",
    "skipped": "Not done",  # a habit's day that was never ticked off
    "deleted": "Deleted",
    "restored": "Brought back",
    "removed": "Deleted or not done",  # from before there was a history, which didn't say
    "went_back": "Went back to the backup from",
}
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class Entry(BaseModel):
    id: UUID
    at: datetime
    action: str  # in words, like title and details
    title: str
    details: str


class HistoryPage(BaseModel):
    entries: list[Entry]  # newest first
    more: bool  # there are older ones


def details_of(db: sqlite3.Connection, task_id: str) -> dict | None:
    """A task's details as they are now, or None if there is no such task."""
    task = db.execute(
        "SELECT title, due_at, has_time, duration_min, repeat_days, priority"
        " FROM tasks WHERE id = ?",
        (task_id,),
    ).fetchone()
    if task is None:
        return None
    reminders = db.execute(
        "SELECT DISTINCT offset_min FROM reminders WHERE task_id = ? AND deleted_at IS NULL"
        " ORDER BY offset_min DESC",
        (task_id,),
    )
    return {
        **task,
        "repeat_days": json.loads(task["repeat_days"]),
        "reminders_min": [reminder["offset_min"] for reminder in reminders],
    }


def record(
    db: sqlite3.Connection, at: str, action: str, task_id: str, before: dict | None = None, **extra
) -> None:
    """Add an entry. Part of the caller's transaction, so both are saved or neither is."""
    details = details_of(db, task_id) | extra
    if before != details:
        _insert(db, at, task_id, action, details, before)


def record_restore(db: sqlite3.Connection, at: str, made_at: datetime) -> None:
    """Not about one task, so the backup's time takes the place of a name."""
    _insert(db, at, "", "went_back", {"title": _moment(made_at.isoformat())}, None)


def _insert(
    db: sqlite3.Connection, at: str, task_id: str, action: str, task: dict, before: dict | None
) -> None:
    db.execute(
        "INSERT INTO history (id, at, task_id, action, task, before) VALUES (?, ?, ?, ?, ?, ?)",
        (
            str(uuid4()), at, task_id, action,
            json.dumps(task), json.dumps(before) if before else None,
        ),
    )  # fmt: skip


def start(db: sqlite3.Connection, now: str) -> None:
    """Create the history if there is none, with what the database still knows."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'history'").fetchone():
        return
    db.execute(SCHEMA)
    known = db.execute(
        "SELECT fired_at AS at, iif(missed, 'missed', 'reminded') AS action, task_id FROM reminders"
        " WHERE fired_at IS NOT NULL"
        " UNION ALL SELECT done_at, 'finished', id FROM tasks WHERE done_at IS NOT NULL"
        " UNION ALL SELECT deleted_at, 'removed', id FROM tasks WHERE deleted_at IS NOT NULL"
        " UNION ALL SELECT ?, 'existing', id FROM tasks"
        " WHERE done_at IS NULL AND deleted_at IS NULL"
        " ORDER BY at",
        (now,),
    ).fetchall()
    for at, action, task_id in known:
        record(db, at, action, task_id)


def read(
    db: sqlite3.Connection, priorities: list[Priority], search: str, day: date | None, limit: int
) -> HistoryPage:
    """The newest entries, for tasks whose name contains the search, and for one day if given."""
    first, last = "", "9"  # times are text, and every one of them is between these
    if day:
        first, last = (
            start_of_day(d).astimezone(UTC).isoformat(timespec="microseconds")
            for d in (day, day + timedelta(days=1))
        )
    rows = db.execute(
        "SELECT * FROM history WHERE at >= ? AND at < ?"
        " AND (instr(lower(json_extract(task, '$.title')), lower(?))"
        " OR instr(lower(json_extract(before, '$.title')), lower(?)))"
        " ORDER BY at DESC, rowid DESC LIMIT ?",
        (first, last, search, search, limit + 1),
    ).fetchall()
    names = {priority.id: priority.name for priority in priorities}
    return HistoryPage(entries=[_entry(row, names) for row in rows[:limit]], more=len(rows) > limit)


def write_csv(db: sqlite3.Connection, priorities: list[Priority], path: Path) -> None:
    """Everything, oldest first, as a table for Excel."""
    names = {priority.id: priority.name for priority in priorities}
    # Excel needs the "sig" to recognise UTF-8, and the csv module needs newline="".
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        table = csv.writer(file)
        table.writerow(["Date", "Time", "What happened", "Task", "Details", "Task ID"])
        for row in db.execute("SELECT * FROM history ORDER BY at, rowid"):
            entry, at = _entry(row, names), datetime.fromisoformat(row["at"]).astimezone(LOCAL)
            # Excel would run a name such as "=1+1" as a formula. A quote makes it text.
            title = f"'{entry.title}" if entry.title[0] in "=+-@" else entry.title
            cells = [f"{at:%Y-%m-%d}", f"{at:%H:%M:%S}", entry.action, title, entry.details]
            table.writerow([*cells, row["task_id"]])


def _entry(row: sqlite3.Row, names: dict[str, str]) -> Entry:
    task = json.loads(row["task"])
    now = _in_words(task, names)
    if row["before"]:
        old = _in_words(json.loads(row["before"]), names)
        parts = [f"{key}: {old[key]} → {now[key]}" for key in now if old[key] != now[key]]
    else:
        del now["Name"]  # the title already says it
        parts = [f"{key}: {value}" for key, value in now.items() if value != "none"]
    if "snoozed_until" in task:
        parts = [f"Until: {_moment(task['snoozed_until'])}"]
    return Entry(
        id=row["id"],
        at=row["at"],
        action=ACTIONS[row["action"]],
        title=task["title"],
        details="; ".join(parts),
    )


def _in_words(task: dict, names: dict[str, str]) -> dict[str, str]:
    if "due_at" not in task:  # see record_restore
        return {"Name": task["title"]}
    days, reminders = task["repeat_days"], task["reminders_min"]
    return {
        "Name": task["title"],
        "Due": _moment(task["due_at"], task["has_time"]) if task["due_at"] else "none",
        "Length": f"{task['duration_min']} min" if task["duration_min"] else "none",
        "Repeats": ", ".join(DAYS[day] for day in days) or "none",
        "Priority": names.get(task["priority"], "removed") if task["priority"] else "none",
        "Reminders": ", ".join(f"{n} min before" if n else "when due" for n in reminders) or "none",
    }


def _moment(text: str, has_time: bool = True) -> str:
    """For example "Fri 25 Dec 2026, 5:00 pm"."""
    moment = datetime.fromisoformat(text).astimezone(LOCAL)
    day = f"{moment:%a} {moment.day} {moment:%b %Y}"
    if not has_time:
        return day
    return f"{day}, {moment.hour % 12 or 12}:{moment:%M} {'am' if moment.hour < 12 else 'pm'}"
