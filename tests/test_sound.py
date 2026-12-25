"""Choosing devices, with a pretend audio library. Nothing is recorded or played."""

import wave
from types import SimpleNamespace

import pytest
import sounddevice

from dayloom import sound
from dayloom.jingle import write_jingle
from dayloom.settings import Settings, SettingsFile
from dayloom.sound import Sound


def device(name, inputs, system=1):
    channels = {"max_input_channels": inputs, "max_output_channels": 2 - inputs}
    return {"name": name, "hostapi": system} | channels


class Library:
    WasapiSettings = SimpleNamespace

    def __init__(self):
        self.restarts = 0
        self.found = [
            device("Old copy", 2, system=0), device("Laptop mic", 2), device("Laptop speaker", 0),
            device("Headset mic", 2), device("Headset", 0),
        ]  # fmt: skip

    def _terminate(self):
        self.restarts += 1

    def _initialize(self):
        pass

    def query_hostapis(self):
        modern = {"name": sound.SYSTEM, "default_input_device": 1, "default_output_device": 2}
        return [{"name": "MME"}, modern]

    def query_devices(self, number=None):
        return self.found if number is None else self.found[number]


class Microphone:
    used = None

    def start(self, device):
        self.used = device

    def stop(self):
        return "a recording"


@pytest.fixture
def library(monkeypatch):
    library = Library()
    monkeypatch.setattr(sound, "sounddevice", library)
    return library


@pytest.fixture
def settings(tmp_path):
    return SettingsFile(tmp_path / "settings.json")


def test_lists_each_device_once(library, settings, tmp_path):
    found = Sound(settings, tmp_path).devices()

    assert found.microphones == ["Laptop mic", "Headset mic"]
    assert found.speakers == ["Laptop speaker", "Headset"]


def test_records_from_the_chosen_microphone_if_it_is_connected(library, settings, tmp_path):
    mic = Microphone()
    chosen = Sound(settings, tmp_path, mic)
    chosen.start()
    assert mic.used == "Laptop mic, Windows WASAPI"  # the one Windows uses
    chosen.stop()

    settings.save(Settings(microphone="Headset mic"))
    chosen.start()
    assert mic.used == "Headset mic, Windows WASAPI"
    assert chosen.stop() == "a recording"

    del library.found[3]
    chosen.start()
    assert mic.used == "Laptop mic, Windows WASAPI"


def test_looking_for_devices_does_not_cut_off_a_recording(library, settings, tmp_path):
    chosen = Sound(settings, tmp_path, Microphone())
    chosen.start()
    before = library.restarts

    chosen.devices()
    assert library.restarts == before
    chosen.stop()
    chosen.devices()
    assert library.restarts == before + 1


class Player:
    def __init__(self):
        self.played = []

    def play(self, path, speaker):
        self.played.append((path.name, speaker))


def test_rings_with_the_chosen_sound_and_speaker(settings, tmp_path):
    folder, player = tmp_path / "sounds", Player()
    chosen = Sound(settings, folder, player=player)
    chosen.ring()
    assert player.played.pop() == ("jingle.wav", "")

    folder.mkdir()
    (folder / "song.mp3").write_bytes(b"")
    settings.save(Settings(alarm="song.mp3", speaker="Headset"))
    chosen.ring()
    assert player.played.pop() == ("song.mp3", "Headset")

    (folder / "song.mp3").unlink()
    chosen.ring()
    assert player.played.pop() == ("jingle.wav", "Headset")


def test_a_priority_can_have_its_own_sound(settings, tmp_path):
    folder, player = tmp_path / "sounds", Player()
    folder.mkdir()
    for name in ("usual.mp3", "siren.mp3"):
        (folder / name).write_bytes(b"")
    low, medium, high = (level.model_copy() for level in Settings().priorities)
    medium.alarm, high.alarm = "", "siren.mp3"
    levels = [low, medium, high]
    chosen = Sound(settings, folder, player=player)

    def heard(**changes):
        settings.save(Settings(alarm="usual.mp3", priorities=levels, **changes))
        player.played.clear()
        for priority in (None, "low", "medium", "high", "removed"):
            chosen.ring(priority)
        return [name for name, _ in player.played]

    assert heard() == ["usual.mp3", "usual.mp3", "jingle.wav", "siren.mp3", "usual.mp3"]
    assert heard(priorities_on=False) == ["usual.mp3"] * 5


def test_the_jingle_lasts_3_to_5_seconds(tmp_path):
    write_jingle(tmp_path / "jingle.wav")
    with wave.open(str(tmp_path / "jingle.wav")) as file:
        assert 3 <= file.getnframes() / file.getframerate() <= 5


def test_adds_a_sound_only_if_windows_can_play_it(monkeypatch, settings, tmp_path):
    sounds = Sound(settings, tmp_path / "sounds")
    monkeypatch.setattr(sound.Player, "can_play", lambda self, path: path.read_bytes() == b"music")

    assert sounds.add_alarm("../My Song.MP3", b"music") == "My Song.mp3"
    with pytest.raises(sound.SoundProblem, match="can't play"):
        sounds.add_alarm("My Song.mp3", b"broken")
    with pytest.raises(sound.SoundProblem, match="Choose a sound file"):
        sounds.add_alarm("virus.exe", b"music")

    assert sounds.alarms() == ["My Song.mp3"]
    assert (tmp_path / "sounds/My Song.mp3").read_bytes() == b"music"


def test_windows_can_tell_a_sound_from_other_files(tmp_path):
    """Uses the real media player, muted."""
    if not any(device["max_output_channels"] for device in sounddevice.query_devices()):
        pytest.skip("Windows' media player needs a speaker, and GitHub's computers have none")
    write_jingle(tmp_path / "jingle.wav")
    (tmp_path / "fake.mp3").write_text("not a sound")

    assert sound.Player().can_play(tmp_path / "jingle.wav")
    assert not sound.Player().can_play(tmp_path / "fake.mp3")


class Stream:
    def __init__(self, device):
        self.device, self.on = device, True

    def close(self):
        self.on = False


def test_listening_pauses_for_a_recording_and_follows_the_settings(
    library, settings, tmp_path, monkeypatch
):
    streams = []

    def open_microphone(on_sound, device, block):
        streams.append(Stream(device))
        return streams[-1]

    monkeypatch.setattr(sound, "open_microphone", open_microphone)
    chosen = Sound(settings, tmp_path, Microphone())

    def on():
        assert sum(stream.on for stream in streams) <= 1
        return streams[-1].device if streams and streams[-1].on else None

    assert on() is None
    chosen.listen(print)
    assert on() == "Laptop mic, Windows WASAPI"
    chosen.start()
    assert on() is None
    chosen.listen(print)  # still recording
    assert on() is None
    chosen.stop()
    assert on() == "Laptop mic, Windows WASAPI"

    settings.save(Settings(microphone="Headset mic"))
    assert on() == "Headset mic, Windows WASAPI"
    chosen.devices()
    assert on() == "Headset mic, Windows WASAPI"

    chosen.listen(None)
    chosen.devices()
    settings.save(Settings())
    assert on() is None
