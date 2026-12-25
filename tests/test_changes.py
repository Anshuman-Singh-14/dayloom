"""Ticking off, deleting and editing tasks, and what that does to their reminders."""

import sqlite3
from datetime import UTC, datetime, timedelta
from threading import Thread
from uuid import uuid4

import pytest

from dayloom import popups
from dayloom.models import NewTask, TaskChange
from dayloom.store import Store, TaskNotFound

NOW = datetime(2026, 1, 7, 10, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
LAB = NewTask(
    title="dbms lab", due_at=NOW + 60 * MINUTE, has_time=True, reminder_offsets_min=[30]
)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "dayloom.db")


def fired(store, at):
    return [r.title for r in store.claim_due_reminders(at, missed_before=NOW)]


@pytest.mark.parametrize("what", ["done", "deleted"])
def test_finished_and_deleted_tasks_stay_silent_until_undone(store, what):
    task = store.add_task(LAB, NOW)

    store.change_task(task.id, TaskChange(**{what: True}), NOW)
    assert fired(store, NOW + 30 * MINUTE) == []

    store.change_task(task.id, TaskChange(**{what: False}), NOW)
    assert fired(store, NOW + 30 * MINUTE) == ["dbms lab"]


def test_finished_tasks_are_listed_but_deleted_ones_are_not(store):
    task = store.add_task(LAB, NOW)

    store.change_task(task.id, TaskChange(done=True), NOW)
    assert [t.done_at for t in store.list_tasks()] == [NOW]

    store.change_task(task.id, TaskChange(deleted=True), NOW)
    assert store.list_tasks() == []


def test_changing_the_time_moves_the_reminder(store):
    task = store.add_task(LAB, NOW)

    later = LAB.model_copy(update={"due_at": NOW + 120 * MINUTE})
    edited = store.edit_task(task.id, later, NOW)

    assert [r.fire_at for r in edited.reminders] == [NOW + 90 * MINUTE]
    assert fired(store, NOW + 89 * MINUTE) == []
    assert fired(store, NOW + 90 * MINUTE) == ["dbms lab"]


def test_fixing_the_title_does_not_repeat_a_reminder(store):
    task = store.add_task(LAB, NOW)
    fired(store, NOW + 30 * MINUTE)

    edited = store.edit_task(task.id, LAB.model_copy(update={"title": "os lab"}), NOW + 31 * MINUTE)

    assert edited.title == "os lab"
    assert fired(store, NOW + 32 * MINUTE) == []


def test_adding_a_reminder_keeps_the_one_that_already_fired(store):
    task = store.add_task(LAB, NOW)
    fired(store, NOW + 30 * MINUTE)

    both = LAB.model_copy(update={"reminder_offsets_min": [30, 10]})
    store.edit_task(task.id, both, NOW + 31 * MINUTE)

    assert fired(store, NOW + 32 * MINUTE) == []
    assert fired(store, NOW + 50 * MINUTE) == ["dbms lab"]


def test_removing_the_reminder(store):
    task = store.add_task(LAB, NOW)

    store.edit_task(task.id, LAB.model_copy(update={"reminder_offsets_min": []}), NOW)

    assert fired(store, NOW + 60 * MINUTE) == []


def test_snooze_button_reminds_again_later_but_only_once(store):
    store.add_task(LAB, NOW)
    [reminder] = store.claim_due_reminders(NOW + 30 * MINUTE, missed_before=NOW)

    popups.handle_click(f"snooze:{reminder.id}", store, NOW + 31 * MINUTE)

    assert fired(store, NOW + 40 * MINUTE) == []
    assert fired(store, NOW + 41 * MINUTE) == ["dbms lab"]
    assert fired(store, NOW + 60 * MINUTE) == []


def test_snooze_does_nothing_once_the_time_was_changed(store):
    task = store.add_task(LAB, NOW)
    [reminder] = store.claim_due_reminders(NOW + 30 * MINUTE, missed_before=NOW)
    store.edit_task(task.id, LAB.model_copy(update={"due_at": NOW + 600 * MINUTE}), NOW)

    popups.handle_click(f"snooze:{reminder.id}", store, NOW + 31 * MINUTE)

    assert fired(store, NOW + 60 * MINUTE) == []


def test_done_button_finishes_the_task_and_silences_a_snooze(store):
    store.add_task(LAB, NOW)
    [reminder] = store.claim_due_reminders(NOW + 30 * MINUTE, missed_before=NOW)
    popups.handle_click(f"snooze:{reminder.id}", store, NOW + 31 * MINUTE)

    popups.handle_click(f"done:{reminder.task_id}", store, NOW + 32 * MINUTE)

    assert store.list_tasks()[0].done_at == NOW + 32 * MINUTE
    assert fired(store, NOW + 60 * MINUTE) == []


def test_unknown_and_deleted_tasks_cannot_be_changed(store):
    with pytest.raises(TaskNotFound):
        store.change_task(uuid4(), TaskChange(done=True), NOW)

    task = store.add_task(LAB, NOW)
    store.change_task(task.id, TaskChange(deleted=True), NOW)
    with pytest.raises(TaskNotFound):
        store.edit_task(task.id, LAB, NOW)


def test_a_database_from_version_0_1_0_keeps_its_tasks(store, tmp_path):
    task = store.add_task(LAB, NOW)
    db = sqlite3.connect(tmp_path / "dayloom.db")
    db.execute("ALTER TABLE tasks DROP COLUMN done_at")
    db.execute("ALTER TABLE reminders DROP COLUMN offset_min")
    db.close()

    upgraded = Store(tmp_path / "dayloom.db")

    assert upgraded.list_tasks() == [task]  # including "30 minutes before"
    Store(tmp_path / "dayloom.db")  # opening it again is fine


def test_changes_at_the_same_time_wait_for_each_other(store):
    task = store.add_task(LAB, NOW)
    problems = []

    def repeat(change):
        try:
            for _ in range(40):
                change()
        except Exception as problem:
            problems.append(problem)

    changes = [
        lambda: store.edit_task(task.id, LAB, NOW),
        lambda: store.claim_due_reminders(NOW, missed_before=NOW),
        lambda: store.edit_task(task.id, LAB, NOW),
    ]
    threads = [Thread(target=repeat, args=[change]) for change in changes]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert problems == []
