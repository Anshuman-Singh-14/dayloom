from datetime import datetime, timedelta

import pingpost
import pytest
from earshot import FakeListener, Utterance

from dayloom import popups
from dayloom.commands import CommandProblem, run_command
from dayloom.reminders import ReminderChecker
from dayloom.store import Store
from dayloom.timezone import LOCAL

NOW = datetime(2026, 1, 7, 10, 0, tzinfo=LOCAL)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "dayloom.db")


@pytest.fixture
def sent():
    """Collects messages instead of showing real popups."""
    messages = []
    pingpost.register("windows", messages.append)
    return messages


def type_in(text, store):
    return run_command(Utterance(text=text, source="typed", timestamp=NOW), store)


def open_app(store, at):
    checker = ReminderChecker(store, popups.show_reminder)
    checker._opened_at = at
    return checker


def test_goal_sentence_from_typing_to_popup(store, sent):
    result = type_in("dbms lab tomorrow 4 pm, remind me 30 min before", store)
    assert result.sure
    assert store.list_tasks() == [result.task]

    app = open_app(store, NOW)
    fire_at = datetime(2026, 1, 8, 15, 30, tzinfo=LOCAL)
    app.check(fire_at - timedelta(seconds=1))
    assert sent == []

    app.check(fire_at)
    app.check(fire_at + timedelta(seconds=5))
    assert [(m.title, m.body) for m in sent] == [("dbms lab", "Due Thu 08 Jan, 04:00 PM")]


def test_missed_reminder_says_so(store, sent):
    type_in("dbms lab tomorrow 4 pm, remind me 30 min before", store)

    next_day = NOW + timedelta(days=2)
    open_app(store, next_day).check(next_day)

    assert [m.title for m in sent] == ["Missed: dbms lab"]


def test_a_guess_is_saved_but_not_sure(store):
    result = type_in("gym at 4", store)

    assert not result.sure
    assert result.task.due_at.astimezone(LOCAL).hour == 16


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("submit report tomorrow, remind me 30 min before", "Add a time"),
        ("tomorrow 4 pm", "couldn't find a task"),
        ("  ", "couldn't find a task"),
        ("exam tomorrow 4 pm, remind me 9000 days before", "wording it differently"),
    ],
)
def test_problems_are_explained_and_nothing_is_saved(store, text, answer):
    with pytest.raises(CommandProblem, match=answer):
        type_in(text, store)
    assert store.list_tasks() == []


def test_a_listener_can_drive_it_too(store):
    for utterance in FakeListener(["buy milk tomorrow"]).listen():
        run_command(utterance, store)

    assert [task.title for task in store.list_tasks()] == ["buy milk"]
