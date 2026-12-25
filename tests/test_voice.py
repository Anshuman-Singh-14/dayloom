"""Voice, with a pretend microphone and speech model."""

from datetime import UTC, datetime
from threading import Event

import pytest
from earshot import Utterance
from fastapi.testclient import TestClient

from dayloom import voice
from dayloom.api import create_app
from dayloom.backup import Backups
from dayloom.ears import Ears
from dayloom.gemini import Gemini
from dayloom.reminders import ReminderChecker
from dayloom.secret_file import SecretFile
from dayloom.settings import SettingsFile
from dayloom.sound import Sound
from dayloom.store import Store
from dayloom.telegram import Telegram
from dayloom.voice import Voice
from dayloom.wake_name import WakeName


class Microphone:
    on = False

    def start(self):
        self.on = True

    def stop(self):
        self.on = False
        return "a recording"


class BrokenMicrophone(Microphone):
    def start(self):
        raise OSError("no microphone")


class Transcriber:
    def __init__(self, folder):
        pass

    def transcribe(self, sound):
        assert sound == "a recording"
        return Utterance(text="Buy milk tomorrow.", source="voice", timestamp=datetime.now(UTC))


@pytest.fixture
def open_page(tmp_path, reminders):
    def with_voice(**parts):
        parts = {"microphone": Microphone(), "load": Transcriber, "is_ready": lambda _: True} | parts
        store = Store(tmp_path / "dayloom.db")
        settings = SettingsFile(tmp_path / "settings.json")
        gemini = Gemini(SecretFile(tmp_path / "gemini.key"))
        voice = Voice(tmp_path, **parts)
        checker = ReminderChecker(store, print)
        sound = Sound(settings, tmp_path / "sounds")
        backups = Backups(store, settings, tmp_path)
        telegram_key = SecretFile(tmp_path / "telegram.key")
        telegram = Telegram(telegram_key, store, settings, voice, gemini, print)
        name = WakeName(tmp_path / "wake_word.json")
        ears = Ears(store, settings, voice, gemini, sound, reminders, name)
        app = create_app(
            store, checker, settings, voice, gemini, sound, reminders, backups, telegram, ears
        )
        return TestClient(app, base_url="http://127.0.0.1:8765")

    return with_voice


def wait_for(condition):
    for _ in range(200):
        if condition():
            return
        Event().wait(0.01)
    raise AssertionError("took too long")


def test_speech_comes_back_as_text_but_adds_nothing(open_page):
    mic = Microphone()
    page = open_page(microphone=mic)

    assert page.post("/api/voice/start").status_code == 204
    assert mic.on
    assert page.post("/api/voice/stop").json() == {"text": "Buy milk tomorrow."}
    assert not mic.on
    assert page.get("/api/tasks").json() == []


def test_the_model_is_loaded_again_after_a_break(open_page, monkeypatch):
    monkeypatch.setattr(voice, "KEEP_SECONDS", 0.5)
    loaded = []

    def load(folder):
        loaded.append(folder)
        return Transcriber(folder)

    page = open_page(load=load)
    for _ in range(2):
        page.post("/api/voice/start")
        assert page.post("/api/voice/stop").json()["text"]
        Event().wait(0.8)
    assert len(loaded) == 2


def test_the_microphone_stays_off_without_the_model(open_page):
    mic = Microphone()
    page = open_page(microphone=mic, is_ready=lambda _: False)

    assert page.post("/api/voice/start").status_code == 409
    assert not mic.on


def test_a_missing_microphone_is_explained(open_page):
    problem = open_page(microphone=BrokenMicrophone()).post("/api/voice/start")

    assert (problem.status_code, "microphone" in problem.json()["detail"]) == (409, True)


def test_downloads_once_and_shows_progress(open_page):
    halfway, go_on, started, done = Event(), Event(), [], []

    def download(folder, on_progress):
        started.append(folder)
        on_progress(0.5)
        halfway.set()
        go_on.wait(5)
        done.append(folder)

    page = open_page(is_ready=lambda _: bool(done), download=download)
    page.post("/api/voice/download")
    page.post("/api/voice/download")
    halfway.wait(5)
    assert page.get("/api/voice").json() == {"ready": False, "downloading": 50, "error": None}

    go_on.set()
    wait_for(lambda: page.get("/api/voice").json()["ready"])
    assert len(started) == 1


def test_a_failed_download_can_be_tried_again(open_page):
    tries = []

    def download(folder, on_progress):
        tries.append(folder)
        if len(tries) == 1:
            raise OSError("no internet")

    page = open_page(is_ready=lambda _: len(tries) > 1, download=download)
    page.post("/api/voice/download")
    wait_for(lambda: page.get("/api/voice").json()["error"])

    page.post("/api/voice/download")
    wait_for(lambda: page.get("/api/voice").json()["ready"])
    assert page.get("/api/voice").json()["error"] is None
