"""Changing the wake word and learning a voice. Nothing is recorded or played."""

import earshot
import numpy as np
import pytest

from dayloom import computer_voice, wake_name
from dayloom.wake_name import NAME, SPELLINGS, NameProblem, WakeName, _is_like

LOUD = np.full(16_000, 0.3, dtype="float32")


@pytest.fixture
def pc(monkeypatch):
    """Windows' voices "say" the text itself, and learning "hears" the letters."""

    class WakeWord:
        def __init__(self, spellings):
            self.spellings = spellings

        def is_in(self, sound):
            return "▁HE Y X" in self.spellings

    def learn(recordings, words, ordinary):
        first = recordings[0]
        if isinstance(first, np.ndarray):
            return ["▁HE Y X", "▁F ING ERS ▁OF"]
        return ["▁" + first.replace("Hey", "HE Y").replace(" M", " ▁M")] * (len(first.split()) > 1)

    monkeypatch.setattr(computer_voice, "say", lambda text, speeds=(0,): [text])
    monkeypatch.setattr(earshot, "learn", learn)
    monkeypatch.setattr(earshot, "WakeWord", WakeWord)


@pytest.fixture
def name(tmp_path, pc):
    return WakeName(tmp_path / "wake_word.json")


def record(name, times=wake_name.RECORDINGS):
    for _ in range(times):
        name.add_recording(LOUD)


def test_starts_with_hey_nozick(name):
    assert name.known.name == NAME
    assert name.spellings() == SPELLINGS


def test_typing_a_name_is_remembered(name, tmp_path):
    name.type("  Hey   Max. ")
    again = WakeName(tmp_path / "wake_word.json")
    assert (again.known.name, again.spellings()) == ("Hey Max", ["▁HE Y ▁Max"])

    name.type("hey nozick")
    assert name.spellings() == SPELLINGS


@pytest.mark.parametrize("text", ["", "7", "हे मैक्स", "x" * 41, "Max"])
def test_an_unusable_name_changes_nothing(name, text):
    with pytest.raises(NameProblem):
        name.type(text)
    assert name.known.name == NAME


def test_learning_a_voice_keeps_the_usual_spellings(name, tmp_path):
    record(name)
    assert name.learn_voice(NAME, write_down=None) == 5
    assert name.spellings() == [*SPELLINGS, "▁HE Y X"]
    assert name.recorded == 0  # the recordings are gone

    saved = (tmp_path / "wake_word.json").read_text(encoding="utf-8")
    assert len(saved) < 500  # so they aren't in the file either


def test_a_recorded_name_is_written_down(name):
    record(name)
    heard = iter(["Hey Max.", "Hey Mac.", "Hey Max!", "Hey Max", ""])
    name.learn_voice("", write_down=lambda sound: next(heard))
    assert name.known.name == "Hey Max"
    assert name.spellings() == ["▁HE Y ▁Max", "▁HE Y X"]


def test_recordings_are_enough_for_a_short_name(name):
    record(name)
    name.learn_voice("Max", write_down=None)
    assert (name.known.name, name.spellings()) == ("Max", ["▁HE Y X", "▁F ING ERS ▁OF"])


def test_silence_is_not_a_recording(name):
    with pytest.raises(NameProblem, match="didn't hear"):
        name.add_recording(np.zeros(16_000, dtype="float32"))
    assert name.recorded == 0


def test_starts_over_when_nothing_was_learned(name, monkeypatch):
    monkeypatch.setattr(earshot, "learn", lambda recordings, words, ordinary: ["other"])
    record(name)
    with pytest.raises(NameProblem, match="couldn't make out"):
        name.learn_voice("Hey Max", write_down=None)
    assert (name.recorded, name.known.name) == (0, NAME)


def test_a_damaged_file_means_the_usual_name(tmp_path):
    (tmp_path / "wake_word.json").write_text("{")
    assert WakeName(tmp_path / "wake_word.json").known.name == NAME


def test_a_voice_that_adds_nothing_is_fine(name, monkeypatch):
    monkeypatch.setattr(earshot, "learn", lambda recordings, words, ordinary: ["▁F ING ERS ▁OF"])
    monkeypatch.setattr(earshot.WakeWord, "is_in", lambda self, sound: True)
    record(name)
    assert name.learn_voice(NAME, write_down=None) == 5
    assert name.known.personal == []


def test_what_sounds_nothing_like_the_name_is_left_out():
    assert _is_like("▁PA Y ▁NO S IC", SPELLINGS)
    assert _is_like("▁PA Y ▁NO SE X", SPELLINGS)
    assert not _is_like("▁F ING ERS ▁OF", SPELLINGS)
