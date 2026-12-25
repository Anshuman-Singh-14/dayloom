import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from dayloom.models import NewTask
from dayloom.reminders import ReminderChecker
from dayloom.store import Store

NOW = datetime(2026, 1, 7, 10, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "dayloom.db"


def open_app(db_path, at, notify=None):
    """Start a fresh copy of the app at a given time. Returns it and what it has shown."""
    shown = []
    checker = ReminderChecker(Store(db_path), notify or shown.append)
    checker._opened_at = at
    return checker, shown


def add_lab(db_path, offsets=(30,), due=NOW + 60 * MINUTE):
    task = NewTask(title="dbms lab", due_at=due, has_time=True, reminder_offsets_min=list(offsets))
    return Store(db_path).add_task(task, NOW)


def test_fires_once_and_on_time(db_path):
    add_lab(db_path)
    app, shown = open_app(db_path, NOW)

    app.check(NOW + 29 * MINUTE)
    assert shown == []

    app.check(NOW + 30 * MINUTE)
    app.check(NOW + 31 * MINUTE)
    assert [(r.title, r.missed) for r in shown] == [("dbms lab", False)]


def test_survives_a_restart(db_path):
    add_lab(db_path)
    open_app(db_path, NOW)[0].check(NOW)

    app, shown = open_app(db_path, NOW + 10 * MINUTE)
    app.check(NOW + 30 * MINUTE)

    assert [r.missed for r in shown] == [False]


def test_missed_while_closed_fires_once_marked_as_missed(db_path):
    add_lab(db_path)

    app, shown = open_app(db_path, NOW + 45 * MINUTE)
    app.check(NOW + 45 * MINUTE)
    assert [r.missed for r in shown] == [True]

    app, shown = open_app(db_path, NOW + 50 * MINUTE)
    app.check(NOW + 50 * MINUTE)
    assert shown == []


def test_missed_only_seconds_before_opening(db_path):
    add_lab(db_path)
    opened = NOW + 30 * MINUTE + timedelta(seconds=10)

    app, shown = open_app(db_path, opened)
    app.check(opened)

    assert [r.missed for r in shown] == [True]


def test_noticed_late_after_sleep_counts_as_missed(db_path):
    add_lab(db_path)
    app, shown = open_app(db_path, NOW)

    app.check(NOW + 40 * MINUTE)

    assert [r.missed for r in shown] == [True]


def test_two_copies_do_not_both_fire(db_path):
    add_lab(db_path)
    first, shown_first = open_app(db_path, NOW)
    second, shown_second = open_app(db_path, NOW)

    first.check(NOW + 30 * MINUTE)
    second.check(NOW + 30 * MINUTE)

    assert (len(shown_first), len(shown_second)) == (1, 0)


def test_reminder_times_already_past_fire_once_straight_away(db_path):
    task = add_lab(db_path, offsets=(120, 90, 30))

    waiting = [r.fire_at for r in task.reminders if r.fired_at is None]
    assert waiting == [NOW, NOW + 30 * MINUTE]


def test_one_failed_popup_does_not_stop_the_next(db_path):
    add_lab(db_path, offsets=(30, 29))
    tried = []

    def broken(reminder):
        tried.append(reminder)
        raise RuntimeError("notifications are turned off")

    app, _ = open_app(db_path, NOW, notify=broken)
    app.check(NOW + 31 * MINUTE)

    assert len(tried) == 2


def test_deleted_task_does_not_fire(db_path):
    add_lab(db_path)
    db = sqlite3.connect(db_path)
    db.execute("UPDATE tasks SET deleted_at = 'some time'")
    db.commit()
    db.close()

    app, shown = open_app(db_path, NOW)
    app.check(NOW + 30 * MINUTE)

    assert shown == []
