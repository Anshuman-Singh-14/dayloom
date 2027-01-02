"""What "Nozick, edit" changes, and what stays the same."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from earshot import Utterance

from dayloom.commands import CommandProblem, describe, run_command
from dayloom.edits import after_edit, edit, wants_removal
from dayloom.models import TaskChange
from dayloom.settings import Settings
from dayloom.store import Store

NOW = datetime(2026, 12, 25, 19, 30, tzinfo=ZoneInfo("Asia/Kolkata"))  # a Friday
LAB = "dbms lab tomorrow 4 pm, remind me 30 min before"
GYM = "gym every monday at 6 am"


def say(text):
    return Utterance(text=text, source="voice", timestamp=NOW)


@pytest.fixture
def change(tmp_path):
    store = Store(tmp_path / "dayloom.db")

    def change(first, text):
        task = run_command(say(first), store, Settings()).task
        after = edit(task.id, say(text), store, Settings(), None).task
        assert after.id == task.id
        due = after.due_at and f"{after.due_at.astimezone(NOW.tzinfo):%a %d %H:%M}"
        return after.title, due, [r.offset_min for r in after.reminders], after.repeat_days

    return change


@pytest.mark.parametrize(
    ("first", "text", "expected"),
    [
        (LAB, "at 6 p.m.", ("dbms lab", "Sat 26 18:00", [30], [])),
        (LAB, "no, make it 7.30 pm.", ("dbms lab", "Sat 26 19:30", [30], [])),
        (LAB, "Sunday.", ("dbms lab", "Sun 27 16:00", [30], [])),
        (LAB, "move it to monday at 9 am", ("dbms lab", "Mon 28 09:00", [30], [])),
        (LAB, "it to 5 pm", ("dbms lab", "Sat 26 17:00", [30], [])),
        ("set a timer", "10 minutes.", ("set a timer", "Fri 25 19:40", [0], [])),
        (LAB, "in 1 hour", ("dbms lab", "Fri 25 20:30", [30], [])),
        (LAB, "Call it OS lab.", ("OS lab", "Sat 26 16:00", [30], [])),
        (LAB, "rename it to viva at 3 pm", ("viva", "Sat 26 15:00", [30], [])),
        (LAB, "Call mom on Monday at 5 pm.", ("Call mom", "Mon 28 17:00", [30], [])),
        (LAB, "remind me 1 hour before", ("dbms lab", "Sat 26 16:00", [60], [])),
        (LAB, "no reminder", ("dbms lab", "Sat 26 16:00", [], [])),
        (LAB, "every monday", ("dbms lab", "Mon 28 16:00", [30], [0])),
        (GYM, "at 7 am", ("gym", "Mon 28 07:00", [0], [0])),
        (GYM, "tomorrow", ("gym", "Sat 26 06:00", [0], [0])),  # only this one moves
        (GYM, "every friday", ("gym", "Fri 01 06:00", [0], [4])),  # today's has gone by
        ("buy milk", "tomorrow", ("buy milk", "Sat 26 00:00", [], [])),
        ("buy milk", "at 9 pm", ("buy milk", "Fri 25 21:00", [0], [])),
    ],
)
def test_only_what_is_mentioned_changes(change, first, text, expected):
    assert change(first, text) == expected


@pytest.mark.parametrize(
    ("first", "text", "problem"),
    [
        (LAB, "", "couldn't find a change"),
        (LAB, "at 4 pm", "couldn't find a change"),
        ("buy milk", "remind me 10 min before", "What time"),
        ("gym every day at 6 am", "remind me 9 hours before", "too early"),
    ],
)
def test_what_cannot_be_changed_is_explained(change, first, text, problem):
    with pytest.raises(CommandProblem, match=problem):
        change(first, text)


def test_priority_can_be_changed(tmp_path):
    store = Store(tmp_path / "dayloom.db")
    task = run_command(say(LAB), store, Settings()).task
    after = edit(task.id, say("high priority"), store, Settings(), None).task
    assert (after.priority, after.title, after.due_at) == ("high", task.title, task.due_at)


def test_a_deleted_task_cannot_be_changed(tmp_path):
    store = Store(tmp_path / "dayloom.db")
    task = run_command(say(LAB), store, Settings()).task
    store.change_task(task.id, TaskChange(deleted=True), NOW)
    with pytest.raises(CommandProblem, match="isn't on your list"):
        edit(task.id, say("at 6 pm"), store, Settings(), None)


@pytest.mark.parametrize(
    ("text", "name", "rest"),
    [
        ("Nozick, edit at 6 p.m.", "Hey Nozick", "at 6 p.m."),
        ("Hey no sick, edit. Tomorrow", "Hey Nozick", "Tomorrow"),
        ("Edit.", "Hey Nozick", ""),
        ("Javis, edit at 6", "Hey Jarvis", "at 6"),
        ("I need to edit the video tomorrow.", "Hey Nozick", None),
        ("Jarvis, edit at 6", "Hey Nozick", None),
        ("Nozick, at 6", "Hey Nozick", None),
        ("Okay, let me try that again. Nozick, edit at 6", "Hey Nozick", "at 6"),
        ("Mosic, edit at 6", "Hey Nozick", "at 6"),  # how it is written in a noisy room
        ("Nozick, at it in 10 minutes.", "Hey Nozick", "in 10 minutes."),
        ("Knows it, edited tomorrow", "Hey Nozick", "tomorrow"),
        ("Can you look at it tomorrow?", "Hey Nozick", None),
        ("Then add it to the list", "Hey Nozick", None),
        ("The video edit is done", "Hey Nozick", None),
        ("I will edit it now", "Hey Nozick", None),
        ("Let's edit the notice", "Hey Nozick", None),
    ],
)
def test_the_name_comes_before_edit(text, name, rest):
    assert after_edit(text, name) == rest


def test_edit_can_be_cut_short_after_the_wake_word():
    assert after_edit("It at 6 pm", "Hey Max", awake=True) == "at 6 pm"
    assert after_edit("It at 6 pm", "Hey Max") is None
    assert after_edit("It's mom's birthday tomorrow", "Hey Max", awake=True) is None


@pytest.mark.parametrize(
    "text",
    [
        "Remove the last task.",
        "it delete the last task",
        "Edit, remove the last task.",
        "Edit. Please delete it.",
        "Heymax, edit, remove the last task",
        "Remove",
        "Delete that task please",
        "Cancel the last reminder.",
        "Remove the task I just added",
    ],
)
def test_wants_removal_after_the_wake_word(text):
    assert wants_removal(text, "heymax", awake=True)


@pytest.mark.parametrize(
    "text",
    [
        "Remove the old files tomorrow",
        "Cancel the gym membership",
        "Delete the photos",
        "Cancel my dentist appointment at 5 pm",
        "Ask dad to remove it",
        "Buy milk",
        "",
    ],
)
def test_other_sentences_are_still_tasks(text):
    assert not wants_removal(text, "heymax", awake=True)


def test_without_the_wake_word_the_name_is_needed():
    assert wants_removal("Nozic, remove it.", "Hey Nozick", awake=False)
    assert wants_removal("Nozick, edit, delete it.", "Hey Nozick", awake=False)
    assert not wants_removal("Remove it.", "Hey Nozick", awake=False)
    assert not wants_removal("You should delete that", "Hey Nozick", awake=False)


def test_an_edit_with_only_small_words_is_refused(change):
    with pytest.raises(CommandProblem):
        change(LAB, "to the")


@pytest.mark.parametrize("text", ["3 to 5 pm", "make it 3 to 5 pm", "change it to 3-5 pm", "from 3 pm to 5 pm"])
def test_a_new_start_and_end(tmp_path, text):
    store = Store(tmp_path / "dayloom.db")
    task = run_command(say(LAB), store, Settings()).task
    result = edit(task.id, say(text), store, Settings(), None)

    assert (result.task.title, result.task.duration_min) == ("dbms lab", 120)
    assert describe(result)[1] == "Due Sat 26 Dec, 03:00 PM to 05:00 PM"
