"""Hands-free tasks, with a pretend microphone, wake word and speech model."""

import time
from datetime import UTC, datetime
from types import SimpleNamespace

import earshot
import pytest
from earshot import Utterance

from dayloom import ears as ears_module
from dayloom.ears import Ears
from dayloom.gemini import Gemini
from dayloom.popups import handle_click
from dayloom.secret_file import SecretFile
from dayloom.settings import Settings, SettingsFile
from dayloom.store import Store
from dayloom.voice import Voice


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


class PretendHandsFree:
    """Gets words instead of sound."""

    def __init__(self, wake_word, on_wake, on_command):
        self.on_wake, self.on_command = on_wake, on_command

    def hear(self, words):
        if words == "hey nozick":
            self.on_wake()
        else:
            self.on_command(words)


class Transcriber:
    def __init__(self, folder):
        pass

    def transcribe(self, sound):
        if sound == "crash":
            raise RuntimeError
        return Utterance(text=sound, source="voice", timestamp=datetime.now(UTC))


def until(ready):
    deadline = time.monotonic() + 5
    while not ready():
        assert time.monotonic() < deadline, "took too long"
        time.sleep(0.01)


@pytest.fixture
def pc(tmp_path, reminders, monkeypatch):
    monkeypatch.setattr(earshot, "WakeWord", lambda spellings: None)
    monkeypatch.setattr(earshot, "HandsFree", PretendHandsFree)
    monkeypatch.setattr(ears_module, "TRY_AGAIN_SECONDS", 0.05)
    pc = SimpleNamespace(ready=True, popups=reminders, sound=PretendSound())
    pc.store = Store(tmp_path / "dayloom.db")
    pc.settings = SettingsFile(tmp_path / "settings.json")
    voice = Voice(tmp_path, load=Transcriber, is_ready=lambda _: pc.ready)
    gemini = Gemini(SecretFile(tmp_path / "gemini.key"))
    pc.ears = Ears(pc.store, pc.settings, voice, gemini, pc.sound, reminders)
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

    pc.sound.on_sound("Remind me about DBMS lab in thirty minutes.")
    until(lambda: pc.note().title == "Added: DBMS lab")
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
    pc.sound.on_sound("")
    until(lambda: pc.note() and "didn't catch" in pc.note().title)
    pc.sound.on_sound("remind me tomorrow")
    until(lambda: pc.note() and pc.note().title == "“remind me tomorrow”")
    assert pc.store.list_tasks() == []


def test_goes_on_after_an_error(listening):
    pc = listening
    pc.sound.on_sound("crash")
    until(lambda: pc.note() and "didn't work" in pc.note().title)
    pc.sound.on_sound("Buy milk tomorrow")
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
