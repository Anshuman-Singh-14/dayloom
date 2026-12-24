"""What is written down when tasks change, and how it can be found again."""

import sqlite3
from datetime import date, datetime, timedelta

import pytest

from dayloom.models import NewTask, TaskChange
from dayloom.settings import PRIORITIES
from dayloom.store import Store
from dayloom.timezone import LOCAL

NOW = datetime(2026, 1, 7, 10, 0, tzinfo=LOCAL)  # a Wednesday
MINUTE, DAY = timedelta(minutes=1), timedelta(days=1)
LAB = NewTask(
    title="dbms lab",
    due_at=NOW + 60 * MINUTE,
    has_time=True,
    reminder_offsets_min=[30],
    priority="high",
)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "dayloom.db")


def entries(store, **filters):
    """Oldest first, which is easier to follow here."""
    return store.read_history(PRIORITIES, **filters).entries[::-1]


def actions(store):
    return [entry.action for entry in entries(store)]


def test_a_whole_life_is_written_down(store):
    task = store.add_task(LAB, NOW)
    later = {"title": "os lab", "due_at": NOW + 90 * MINUTE, "priority": None}
    moved = LAB.model_copy(update=later)
    store.edit_task(task.id, moved, NOW + MINUTE)
    [reminder] = store.claim_due_reminders(NOW + 60 * MINUTE, missed_before=NOW)
    store.snooze(reminder.id, NOW + 71 * MINUTE, NOW + 61 * MINUTE)
    store.change_task(task.id, TaskChange(done=True), NOW + 65 * MINUTE)
    store.change_task(task.id, TaskChange(done=False), NOW + 66 * MINUTE)
    store.change_task(task.id, TaskChange(deleted=True), NOW + 67 * MINUTE)
    store.change_task(task.id, TaskChange(deleted=False), NOW + 68 * MINUTE)

    seen = entries(store)
    assert [(e.action, e.title) for e in seen] == [
        ("Added", "dbms lab"),
        ("Changed", "os lab"),
        ("Reminded", "os lab"),
        ("Snoozed", "os lab"),
        ("Finished", "os lab"),
        ("Not finished after all", "os lab"),
        ("Deleted", "os lab"),
        ("Brought back", "os lab"),
    ]
    assert seen[0].details == (
        "Due: Wed 7 Jan 2026, 11:00 am; Priority: High; Reminders: 30 min before"
    )
    assert seen[1].details == (
        "Name: dbms lab → os lab; Due: Wed 7 Jan 2026, 11:00 am → Wed 7 Jan 2026, 11:30 am;"
        " Priority: High → none"
    )
    assert seen[3].details == "Until: Wed 7 Jan 2026, 11:11 am"
    assert seen[4].at == NOW + 65 * MINUTE


def test_only_real_changes_are_written_down(store):
    task = store.add_task(LAB, NOW)
    store.edit_task(task.id, LAB, NOW)  # Save without changing anything
    store.change_task(task.id, TaskChange(done=True), NOW)
    store.change_task(task.id, TaskChange(done=True), NOW + MINUTE)  # e.g. in the popup too

    assert actions(store) == ["Added", "Finished"]
    assert store.list_tasks()[0].done_at == NOW


def test_nothing_is_written_down_when_a_change_fails(store, monkeypatch):
    task = store.add_task(LAB, NOW)
    monkeypatch.setattr("dayloom.store._add_reminders", lambda *a, **k: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        store.edit_task(task.id, LAB.model_copy(update={"title": "os lab"}), NOW)

    assert actions(store) == ["Added"]
    assert store.list_tasks()[0].title == "dbms lab"


def test_a_habit_shows_the_days_it_was_not_done(store):
    gym = NewTask(title="gym", due_at=NOW + 60 * MINUTE, has_time=True, repeat_days=list(range(7)))
    task = store.add_task(gym, NOW)
    store.change_task(task.id, TaskChange(done=True), NOW + 60 * MINUTE)
    store.bring_back_habits(NOW + DAY)
    store.bring_back_habits(NOW + 2 * DAY)

    assert actions(store) == ["Added", "Finished", "Not done"]
    assert "Due: Thu 8 Jan 2026, 11:00 am" in entries(store)[-1].details


def test_a_missed_reminder_says_so(store):
    store.add_task(LAB, NOW)
    store.claim_due_reminders(NOW + DAY, missed_before=NOW + DAY)

    assert actions(store) == ["Added", "Missed reminder"]


def test_search_and_day(store):
    task = store.add_task(LAB, NOW)
    store.add_task(NewTask(title="100% Physics"), NOW + 13 * 60 * MINUTE)  # 11 pm
    store.add_task(NewTask(title="milk"), NOW + 14 * 60 * MINUTE)  # midnight, so the next day
    store.edit_task(task.id, LAB.model_copy(update={"title": "os lab"}), NOW + 2 * DAY)

    def titles(**filters):
        return [entry.title for entry in entries(store, **filters)]

    assert titles(search="PHYS") == titles(search="100%") == ["100% Physics"]
    assert titles(search="dbms") == ["dbms lab", "os lab"]  # also under its old name
    assert titles(day=date(2026, 1, 7)) == ["dbms lab", "100% Physics"]
    assert titles(day=date(2026, 1, 8)) == ["milk"]
    assert titles(day=date(2026, 1, 8), search="lab") == []


def test_newest_first_and_says_when_there_is_more(store):
    for number in range(3):
        store.add_task(NewTask(title=str(number)), NOW)

    page = store.read_history(PRIORITIES, limit=2)
    assert ([entry.title for entry in page.entries], page.more) == (["2", "1"], True)
    assert not store.read_history(PRIORITIES, limit=3).more


def test_a_priority_that_was_removed(store):
    store.add_task(LAB, NOW)

    assert "Priority: removed" in store.read_history([]).entries[0].details


def test_older_databases_start_with_what_is_known(store, tmp_path):
    for title in ("open", "done", "gone"):
        store.add_task(LAB.model_copy(update={"title": title}), NOW)
    tasks = {task.title: task.id for task in store.list_tasks()}
    store.change_task(tasks["done"], TaskChange(done=True), NOW + MINUTE)
    store.change_task(tasks["gone"], TaskChange(deleted=True), NOW + 2 * MINUTE)
    store.claim_due_reminders(NOW + 30 * MINUTE, missed_before=NOW)
    db = sqlite3.connect(tmp_path / "dayloom.db")
    db.execute("DROP TABLE history")
    db.close()

    upgraded = Store(tmp_path / "dayloom.db")
    Store(tmp_path / "dayloom.db")  # opening it again adds nothing

    assert [(e.action, e.title) for e in entries(upgraded)] == [
        ("Finished", "done"),
        ("Deleted or not done", "gone"),
        ("Reminded", "open"),
        ("Already here", "open"),
    ]
