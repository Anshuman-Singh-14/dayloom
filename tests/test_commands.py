from datetime import datetime, timedelta

import pingpost
import pytest
from earshot import FakeListener, Utterance

from dayloom import popups
from dayloom.commands import CommandProblem, run_command
from dayloom.reminders import ReminderChecker
from dayloom.settings import Priority, Settings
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
    pingpost.register("popup", messages.append)
    return messages


def type_in(text, store, settings=Settings(usual_reminder_min=None)):
    return run_command(Utterance(text=text, source="typed", timestamp=NOW), store, settings)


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


def test_one_event_can_have_its_own_reminder(store):
    text = "set a reminder for a meeting at 6 30 pm today but remind me 5 mins prior"
    task = type_in(text, store, Settings(usual_reminder_min=0)).task

    assert (task.title, task.due_at) == ("meeting", NOW.replace(hour=18, minute=30))
    assert [reminder.fire_at for reminder in task.reminders] == [NOW.replace(hour=18, minute=25)]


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
        run_command(utterance, store, Settings())

    assert [task.title for task in store.list_tasks()] == ["buy milk"]


@pytest.mark.parametrize(
    ("text", "usual", "reminders"),
    [
        ("lab tomorrow 4 pm", 10, [10]),
        ("lab tomorrow 4 pm", None, []),
        ("lab tomorrow 4 pm, remind me 30 min before", 10, [30]),
        ("lab tomorrow 4 pm, don't remind me", 10, []),
        ("lab tomorrow", 10, []),  # no time to count back from
        ("standup today 9 am", 10, []),  # already over
        ("lab at 10:05 am", 10, [0]),  # too late for 10 minutes before
        ("lab every day at 10:05 am", 10, [10]),  # but not for the days after this one
        ("water plants every day at 12:20 am", 60, [20]),  # a habit comes back at midnight
    ],
)
def test_the_usual_reminder(store, text, usual, reminders):
    task = type_in(text, store, Settings(usual_reminder_min=usual)).task

    assert [r.offset_min for r in task.reminders] == reminders


@pytest.mark.parametrize(
    ("text", "title", "priority"),
    [
        ("submit report tomorrow 5 pm, high priority", "submit report", "high"),
        ("priority: low water the plants tomorrow at 9 am", "water the plants", "low"),
        ("lab tomorrow 4 pm with p1 priority, remind me 30 min before", "lab", "own"),
        ("climb a high wall tomorrow at 9 am", "climb a high wall", None),
    ],
)
def test_a_priority_can_be_typed(store, text, title, priority):
    settings = Settings()
    settings.priorities = [*settings.priorities, Priority(id="own", name="P1", color="#112233")]
    result = type_in(text, store, settings)

    assert (result.task.title, result.task.priority, result.sure) == (title, priority, True)


def test_priorities_that_are_off_are_just_words(store):
    task = type_in("fix high priority bug tomorrow 5 pm", store, Settings(priorities_on=False)).task

    assert (task.title, task.priority) == ("fix high priority bug", None)


def test_the_popup_knows_the_priority(store, sent):
    type_in("lab tomorrow 4 pm, high priority", store, Settings())
    due = datetime(2026, 1, 8, 16, tzinfo=LOCAL)
    open_app(store, NOW).check(due)

    assert [(m.title, m.priority) for m in sent] == [("lab", "high")]


@pytest.mark.parametrize("text", ["Add milk to my list.", "add milk to the to-do list", "add milk"])
def test_adding_to_my_list(store, text):
    assert type_in(text, store).task.title.lower() == "add milk"


def test_a_list_can_be_part_of_a_task(store):
    title = type_in("send the guest list to Ravi tomorrow", store).task.title
    assert title == "send the guest list to Ravi"
