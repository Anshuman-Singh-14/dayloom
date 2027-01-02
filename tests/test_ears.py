"""Hands-free tasks, with a pretend microphone, wake word and speech model."""

import time
from datetime import UTC, datetime
from types import SimpleNamespace

import earshot
import numpy as np
import pytest
from earshot import Utterance

from dayloom import ears as ears_module
from dayloom.ears import Ears
from dayloom.gemini import Gemini
from dayloom.popups import handle_click
from dayloom.secret_file import SecretFile
from dayloom.settings import Settings, SettingsFile
from dayloom.store import Store
from dayloom.timezone import LOCAL
from dayloom.voice import Voice
from dayloom.wake_name import Known, NameProblem, WakeName


class PretendSound:
    """The microphone. Tests say what it hears."""

    on_sound = None
    broken = False
    opened = 0

    def listen(self, on_sound):
        if on_sound and self.broken:
            raise OSError("no microphone")
        self.opened += on_sound is not None
        self.on_sound = on_sound


listened_for = []


class PretendHandsFree:
    """Gets words instead of sound."""

    background = 0.0

    def __init__(self, wake_word, on_wake, on_command):
        self.on_wake, self.on_command = on_wake, on_command
        self.awake = False

    def hear(self, words):
        if words == "hey nozick":
            self.awake = True
            self.on_wake()
        elif self.awake:
            self.awake = False
            self.on_command(words)


class PretendSentence:
    """Finished as soon as something is said."""

    begun, sound = False, None

    def __init__(self, background):
        pass

    def hear(self, words):
        self.sound = words
        return words not in (None, "hey nozick")


class Transcriber:
    def __init__(self, folder):
        pass

    def transcribe(self, sound):
        if sound == "crash":
            raise RuntimeError
        return Utterance(text=sound, source="voice", timestamp=datetime.now(UTC))


def say(pc, words):
    pc.sound.on_sound("hey nozick")
    pc.sound.on_sound(words)


def until(ready):
    deadline = time.monotonic() + 5
    while not ready():
        assert time.monotonic() < deadline, "took too long"
        time.sleep(0.01)


@pytest.fixture
def pc(tmp_path, reminders, monkeypatch):
    monkeypatch.setattr(earshot, "WakeWord", lambda spellings: listened_for.append(spellings))
    monkeypatch.setattr(earshot, "HandsFree", PretendHandsFree)
    monkeypatch.setattr(earshot, "Sentence", PretendSentence)
    monkeypatch.setattr(ears_module, "TRY_AGAIN_SECONDS", 0.05)
    pc = SimpleNamespace(ready=True, popups=reminders, sound=PretendSound())
    pc.store = Store(tmp_path / "dayloom.db")
    pc.settings = SettingsFile(tmp_path / "settings.json")
    voice = Voice(tmp_path, load=Transcriber, is_ready=lambda _: pc.ready)
    gemini = Gemini(SecretFile(tmp_path / "gemini.key"))
    pc.name = WakeName(tmp_path / "wake_word.json")
    pc.ears = Ears(pc.store, pc.settings, voice, gemini, pc.sound, reminders, pc.name)
    pc.ears.start()
    pc.turn = lambda on: pc.settings.save(Settings(hands_free=on))
    pc.note = lambda: reminders.showing()[0] if reminders.showing() else None
    yield pc
    pc.ears.stop()


@pytest.fixture
def listening(pc):
    pc.turn(True)
    until(lambda: pc.ears.status().listening)
    return pc


def test_the_microphone_is_off_until_the_user_turns_it_on(pc):
    time.sleep(0.1)
    assert pc.sound.opened == 0 and not pc.ears.status().listening

    pc.turn(True)
    until(lambda: pc.ears.status().listening and pc.sound.on_sound)
    pc.sound.on_sound("hey nozick")  # so it isn't waiting for sound when it's turned off
    pc.turn(False)
    pc.sound.on_sound("hey nozick")
    until(lambda: pc.sound.on_sound is None and not pc.ears.status().listening)


def test_waits_for_the_speech_model(pc):
    pc.ready = False
    pc.turn(True)
    time.sleep(0.1)
    assert pc.sound.opened == 0


def test_adds_a_task_that_can_be_undone(listening):
    pc = listening
    pc.sound.on_sound("hey nozick")
    until(lambda: pc.note() and pc.note().title == "Listening…")
    assert pc.note().nozick == "listening"

    pc.sound.on_sound("Remind me about DBMS lab in thirty minutes.")
    until(lambda: pc.note().title == "Added: DBMS lab")
    assert pc.note().nozick == "speaking"
    [task] = pc.store.list_tasks()
    assert len(task.reminders) == 1
    assert pc.popups._alarm.rung == 0  # no alarm for this

    [undo] = pc.note().buttons
    assert handle_click(undo.value, pc.store, datetime.now(UTC))
    assert pc.store.list_tasks() == []


def test_nothing_is_added_without_a_command(listening):
    pc = listening
    pc.sound.on_sound("hey nozick")
    until(pc.note)
    pc.sound.on_sound(None)
    until(lambda: pc.note() is None)
    say(pc, "")
    until(lambda: pc.note() and "didn't catch" in pc.note().title)
    say(pc, "remind me tomorrow")
    until(lambda: pc.note() and pc.note().title == "“remind me tomorrow”")
    assert pc.store.list_tasks() == []


def test_goes_on_after_an_error(listening):
    pc = listening
    say(pc, "crash")
    until(lambda: pc.note() and "didn't work" in pc.note().title)
    say(pc, "Buy milk tomorrow")
    until(lambda: pc.note().title == "Added: Buy milk")


def test_a_missing_microphone_is_reported_and_tried_again(pc):
    pc.sound.broken = True
    pc.turn(True)
    until(lambda: pc.ears.status().problem)
    assert not pc.ears.status().listening
    pc.sound.broken = False
    until(lambda: pc.ears.status().listening)
    assert pc.ears.status().problem is None


def test_opens_the_microphone_again_when_it_goes_silent(pc, monkeypatch):
    monkeypatch.setattr(ears_module, "NO_SOUND_SECONDS", 0.05)
    pc.turn(True)
    until(lambda: pc.sound.opened >= 3)


def test_a_new_name_is_used_at_once(listening):
    pc = listening
    pc.name.known = Known(name="Hey Max", spellings=["max"], personal=["mine"])
    pc.sound.on_sound("Buy milk tomorrow")  # wakes the thread, as real sound does all the time
    until(lambda: listened_for[-1] == ["max", "mine"] and pc.ears.status().listening)
    assert pc.ears.status().name == "Hey Max" and pc.ears.status().knows_voice


def test_records_the_name(pc, monkeypatch):
    monkeypatch.setattr(ears_module, "RECORDING_SECONDS", 0.01)
    pc.sound.start = lambda: None
    pc.sound.stop = lambda: np.full(100, 0.5, dtype="float32")
    pc.ears.record_name()
    assert pc.ears.status().recorded == 1
    pc.ears.forget_recordings()
    assert pc.ears.status().recorded == 0


def test_recording_without_a_microphone_is_explained(pc):
    def fail():
        raise OSError("no microphone")

    pc.sound.start = fail
    with pytest.raises(NameProblem, match="can't use the microphone"):
        pc.ears.record_name()


@pytest.fixture
def added(listening):
    pc = listening
    say(pc, "DBMS lab tomorrow at 4 pm")
    until(lambda: pc.note() and pc.note().title == "Added: DBMS lab")
    [lab] = pc.store.list_tasks()
    pc.due = lambda: f"{pc.store._get(lab.id).due_at.astimezone(LOCAL):%H:%M}"
    return pc


def test_edit_changes_the_task_while_its_popup_shows(added):
    pc = added
    assert pc.note().body.endswith("Say “Nozick, edit” or “Nozick, remove it”")
    pc.sound.on_sound("Nozic, edit at 6 p.m.")
    until(lambda: pc.note().title == "Changed: DBMS lab")
    assert pc.due() == "18:00"

    pc.sound.on_sound("Nozick, edit. Call it OS lab.")  # and again
    until(lambda: pc.note().title == "Changed: OS lab")
    say(pc, "edit at 7 pm")  # after "Hey Nozick" too
    until(lambda: pc.due() == "19:00")
    assert len(pc.store.list_tasks()) == 1


def titles(pc):
    return [task.title for task in pc.store.list_tasks()]


def test_removes_the_task_in_the_popup_and_can_undo_that(added):
    pc = added
    pc.sound.on_sound("You can remove it.")  # other talk
    pc.sound.on_sound("Nozick, remove it.")
    until(lambda: pc.note().title == "Removed: DBMS lab")
    assert titles(pc) == []

    [undo] = pc.note().buttons
    assert handle_click(undo.value, pc.store, datetime.now(UTC))
    assert titles(pc) == ["DBMS lab"]


def test_removes_the_last_task_without_a_popup(added):
    pc = added
    say(pc, "Buy milk tomorrow")
    until(lambda: pc.note().title == "Added: Buy milk")
    pc.popups.clear_note()

    say(pc, "it delete the last task")  # how "edit, delete the last task" was once heard
    until(lambda: pc.note() and pc.note().title == "Removed: Buy milk")
    say(pc, "Remove the last task")
    until(lambda: pc.note().title == "Removed: DBMS lab")
    say(pc, "Remove the last task")
    until(lambda: pc.note().title == "Nothing was removed")


def test_edit_on_its_own_asks_what_should_change(added):
    pc = added
    pc.sound.on_sound("Nozick, edit.")
    until(lambda: pc.note().title == "What should change?")
    pc.sound.on_sound("At 4 pm")  # it already is
    until(lambda: pc.note().title == "“At 4 pm”")
    pc.sound.on_sound("At 6 pm")
    until(lambda: pc.note().title == "Changed: DBMS lab")
    assert pc.due() == "18:00"

    pc.sound.on_sound("Nozick, edit.")
    until(lambda: pc.note().title == "What should change?")
    pc.sound.on_sound("Delete it")  # as an answer, it doesn't need the name
    until(lambda: pc.note().title == "Removed: DBMS lab")


def test_other_talk_is_ignored(added):
    pc = added
    pc.sound.on_sound("I need to edit the video at 9 pm.")
    pc.sound.on_sound("At 9 pm")
    pc.sound.on_sound("")
    time.sleep(0.2)
    assert pc.note().title == "Added: DBMS lab" and pc.due() == "16:00"


def test_edit_only_works_while_the_popup_shows(added):
    pc = added
    pc.popups.clear_note()
    pc.sound.on_sound("Nozick, edit at 9 pm")
    say(pc, "Edit the video tomorrow")  # so this is a task
    until(lambda: pc.note() and pc.note().title == "Added: Edit the video")
    assert pc.due() == "16:00"


def test_a_task_that_was_undone_cannot_be_edited(added):
    pc = added
    [undo] = pc.note().buttons
    handle_click(undo.value, pc.store, datetime.now(UTC))
    pc.sound.on_sound("Nozick, edit at 6 pm")
    until(lambda: "isn't on your list" in pc.note().body)
