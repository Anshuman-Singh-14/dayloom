"""What the Telegram chat shows for each state of the tasks."""

from datetime import UTC, datetime, timedelta

import pytest

from dayloom.models import NewTask, TaskChange
from dayloom.phone_view import Alert, alert_state, task_list
from dayloom.store import Store

NOW = datetime(2026, 12, 25, 6, 30, tzinfo=UTC)  # noon in India, a Friday


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "dayloom.db")


def add(store, title, due_in=None, has_time=True, **more):
    due_at = None if due_in is None else NOW + timedelta(hours=due_in)
    new = NewTask(title=title, due_at=due_at, has_time=has_time and due_at is not None, **more)
    return store.add_task(new, NOW)


def test_the_list_is_grouped_by_day(store):
    add(store, "milk")
    add(store, "gym", 24 * 6)
    add(store, "essay", 24, has_time=False)
    add(store, "lab", 4)
    add(store, "earlier today", -2)
    add(store, "bill", -24)
    finished = add(store, "old", 1)
    store.change_task(finished.id, TaskChange(done=True), NOW)
    assert task_list(store.list_tasks(), NOW) == (
        "📋 Your tasks\n\n"
        "Overdue\n• 12:00 PM: bill\n\n"
        "Today\n• 10:00 AM: earlier today\n• 04:00 PM: lab\n\n"
        "Tomorrow\n• essay\n\n"
        "Thu 31 Dec\n• 12:00 PM: gym\n\n"
        "No date\n• milk"
    )


def test_an_empty_and_a_very_long_list(store):
    assert task_list([], NOW) == "📋 Nothing planned."
    for number in range(40):
        add(store, "🎓" * 200, 24 * number)
    text = task_list(store.list_tasks(), NOW)
    assert text.endswith("…and 15 more in Dayloom")
    assert len(text.encode("utf-16-le")) // 2 <= 4096  # how Telegram counts


def test_an_alert_follows_its_task(store):
    task = add(store, "lab", 0, reminder_offsets_min=[0])
    [reminder] = store.claim_due_reminders(NOW, NOW - timedelta(minutes=1))
    alert = Alert(
        message_id=1, text="lab", reminder_id=reminder.id, task_id=task.id, title="lab"
    )

    def state():
        return alert_state(alert, store.list_tasks())

    assert state() == ""
    store.change_task(task.id, TaskChange(done=True), NOW)
    assert state() == "✓ Done"
    store.change_task(task.id, TaskChange(done=False), NOW)
    assert state() == ""
    store.snooze(reminder.id, NOW + timedelta(minutes=10), NOW)
    assert state() == "Snoozed until 12:10 PM"
    later = NewTask(title="lab", due_at=NOW + timedelta(hours=5), has_time=True)
    store.edit_task(task.id, later, NOW)
    assert state() == "Changed to: lab, Fri 25 Dec, 05:00 PM"
    store.edit_task(task.id, NewTask(title="lab"), NOW)
    assert state() == "Changed to: lab"
    store.change_task(task.id, TaskChange(deleted=True), NOW)
    assert state() == "✗ No longer on your list"
