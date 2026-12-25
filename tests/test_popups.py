"""How long popups stay. No window opens and nothing is played."""

import time

import pytest
from pingpost import Button, Message

from dayloom import popups
from dayloom.settings import Settings


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(popups, "SHORTEST_SECONDS", 0.3)


def message(title="os lab"):
    return Message(channel="popup", title=title, buttons=[Button(label="Done", value="done:1")])


def wait_until_closed(reminders):
    deadline = time.monotonic() + 3
    while reminders.showing() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert (reminders.showing(), reminders.window.size) == ([], 0)


def test_stays_until_the_sound_ends(reminders):
    reminders(message())
    time.sleep(0.6)  # much longer than the shortest time
    assert reminders.window.size == 1

    reminders._alarm.ringing = False
    wait_until_closed(reminders)


def test_stays_a_little_when_the_sound_is_very_short(reminders):
    reminders(message())
    reminders._alarm.ringing = False
    time.sleep(0.1)
    assert reminders.window.size == 1

    wait_until_closed(reminders)


def test_can_stay_until_it_is_dismissed(reminders):
    reminders._settings.save(Settings(keep_popups=True))
    reminders(message())
    reminders._alarm.ringing = False
    time.sleep(0.6)
    assert reminders.window.size == 1

    reminders.answer(reminders.showing()[0].id, None)
    wait_until_closed(reminders)


def test_dismissing_stops_the_sound(reminders):
    reminders(message())
    reminders.answer(reminders.showing()[0].id, None)

    assert (reminders.window.size, reminders._alarm.ringing) == (0, False)
    assert reminders.clicked == []


def test_a_button_is_passed_on_once(reminders):
    reminders(message())
    popup = reminders.showing()[0]
    reminders.answer(popup.id, "done:1")
    reminders.answer(popup.id, "done:1")

    assert reminders.clicked == ["done:1"]


def test_only_its_own_buttons_count(reminders):
    reminders(message())
    reminders.answer(reminders.showing()[0].id, "done:2")

    assert reminders.clicked == []


def test_reminders_together_share_a_window_and_the_newest_sound(reminders):
    reminders(message("first"))
    time.sleep(0.2)
    reminders(message("second"))
    assert (reminders.window.size, reminders._alarm.rung) == (2, 2)

    reminders.answer(reminders.showing()[0].id, None)
    assert [popup.title for popup in reminders.showing()] == ["second"]
    assert (reminders.window.size, reminders._alarm.ringing) == (1, True)

    reminders._alarm.ringing = False
    wait_until_closed(reminders)


def test_a_broken_sound_still_shows_the_popup(reminders, monkeypatch):
    def fail(priority):
        raise OSError("no speaker")

    monkeypatch.setattr(reminders._alarm, "ring", fail)
    reminders(message())

    assert reminders.window.size == 1
    wait_until_closed(reminders)


def test_a_note_is_silent_and_goes_away(reminders):
    reminders.note("Listening…", "", [], seconds=60)
    reminders.note("Added: lab", "", [Button(label="Undo", value="undo:1")], seconds=0.2)
    assert [popup.title for popup in reminders.showing()] == ["Added: lab"]
    assert (reminders.window.size, reminders._alarm.rung) == (1, 0)
    wait_until_closed(reminders)


def test_a_note_and_a_reminder_share_the_window(reminders):
    reminders.note("Added: lab", "", [Button(label="Undo", value="undo:1")], seconds=60)
    reminders(message())
    assert reminders.window.size == 2

    reminders.answer(reminders.showing()[0].id, "undo:1")
    assert reminders.clicked == ["undo:1"]
    assert (reminders.window.size, reminders._alarm.ringing) == (1, True)  # it still rings

    reminders.note("Added: gym", "", [], seconds=60)
    reminders._alarm.ringing = False
    time.sleep(0.6)
    assert [popup.title for popup in reminders.showing()] == ["Added: gym"]
    reminders.clear_note()
    wait_until_closed(reminders)


def test_a_button_pressed_on_the_phone_closes_its_popup(reminders):
    reminders(message("first"))
    other = Button(label="Done", value="done:2")
    reminders(Message(channel="popup", title="second", buttons=[other]))
    reminders.answered_elsewhere("done:1")

    assert [popup.title for popup in reminders.showing()] == ["second"]
    assert reminders.clicked == []  # it has been done already


def test_still_rings_when_the_window_does_not_open(reminders, monkeypatch):
    def fail(popups):
        raise RuntimeError

    monkeypatch.setattr(reminders.window, "show", fail)
    reminders(message())
    assert reminders._alarm.ringing
