"""Gemini, with a pretend Google on this computer. No real key is needed."""

import json
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
from earshot import Utterance
from fastapi.testclient import TestClient

from dayloom.api import create_app
from dayloom.backup import Backups
from dayloom.commands import CommandProblem, run_command
from dayloom.ears import Ears
from dayloom.gemini import Gemini
from dayloom.reminders import ReminderChecker
from dayloom.secret_file import SecretFile
from dayloom.settings import Settings, SettingsFile
from dayloom.sound import Sound
from dayloom.store import Store
from dayloom.timezone import LOCAL
from dayloom.telegram import Telegram
from dayloom.voice import Voice
from dayloom.wake_name import WakeName

NOW = datetime(2026, 1, 7, 10, 0, tzinfo=LOCAL)  # a Wednesday
KEY = "a-pretend-key"
NOTHING = {"date": None, "time": None, "duration_min": None, "reminders_min": [], "repeat_days": []}
CALL_MOM = NOTHING | {"title": "call mom", "date": "2026-01-07", "time": "18:00"}


class Google:
    def __init__(self):
        self.asked = []
        self.answer = json.dumps(CALL_MOM)
        self.status = 200

        class Handler(BaseHTTPRequestHandler):
            def reply(handler):
                body = handler.rfile.read(int(handler.headers.get("Content-Length") or 0))
                good_key = handler.headers["x-goog-api-key"] == KEY
                self.asked.append(json.loads(body) if body else handler.path)
                handler.send_response(self.status if good_key else 400)
                handler.end_headers()
                content = [{"type": "text", "text": self.answer}]
                steps = [{"type": "thought"}, {"type": "model_output", "content": content}]
                handler.wfile.write(json.dumps({"steps": steps}).encode())

            do_GET = do_POST = reply

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        Thread(target=self.server.serve_forever, args=[0.01], daemon=True).start()


@pytest.fixture
def google():
    google = Google()
    yield google
    google.server.shutdown()
    google.server.server_close()


@pytest.fixture
def key_file(tmp_path):
    return SecretFile(tmp_path / "gemini.key")


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "dayloom.db")


@pytest.fixture
def gemini(google, key_file):
    key_file.save(KEY)
    return Gemini(key_file, google.url)


def type_in(text, store, gemini):
    return run_command(Utterance(text=text, source="typed", timestamp=NOW), store, Settings(), gemini)


def test_helps_with_a_sentence_the_rules_are_unsure_about(google, gemini, store):
    result = type_in("call mom in the evening", store, gemini)

    assert result.task.title == "call mom"
    assert result.task.due_at == datetime(2026, 1, 7, 18, tzinfo=LOCAL)
    assert not result.sure  # so the user is asked to check it
    assert google.asked[0]["input"] == "call mom in the evening"
    assert "Wednesday, 07 January 2026, 10:00" in google.asked[0]["system_instruction"]
    assert google.asked[0]["store"] is False


def test_clear_sentences_never_leave_the_computer(google, gemini, store):
    assert type_in("dbms lab tomorrow 4 pm", store, gemini).sure
    assert google.asked == []


def test_nothing_is_sent_without_a_key(google, key_file, store):
    result = type_in("call mom in the evening", store, Gemini(key_file, google.url))

    assert result.task.title == "call mom in the evening"
    assert google.asked == []


def test_fills_in_every_detail(google, gemini, store):
    google.answer = json.dumps(
        {
            "title": "gym",
            "date": "2026-01-09",
            "time": "08:00",
            "duration_min": 45,
            "reminders_min": [10],
            "repeat_days": [4, 0, 4],
        }
    )
    task = type_in("subah 8 baje gym, hafte mein do baar", store, gemini).task

    assert (task.duration_min, task.repeat_days, task.has_time) == (45, [0, 4], True)
    assert [r.offset_min for r in task.reminders] == [10]


@pytest.mark.parametrize(
    "answer",
    [
        "not json",
        "{}",
        "[]",
        json.dumps(NOTHING | {"title": ""}),
        json.dumps(CALL_MOM | {"title": None}),
        json.dumps(CALL_MOM | {"date": "someday"}),
        json.dumps(CALL_MOM | {"time": "10:00"}),  # this very minute, so already gone
        json.dumps(NOTHING | {"title": "gym", "repeat_days": [1]}),
        json.dumps(CALL_MOM | {"repeat_days": [9]}),
    ],
)
def test_an_unusable_answer_falls_back_to_the_rules(google, gemini, store, answer):
    google.answer = answer
    assert type_in("call mom in the evening", store, gemini).task.title == "call mom in the evening"


@pytest.mark.parametrize("status", [400, 403, 429, 500])
def test_works_as_before_when_google_refuses(google, gemini, store, status):
    google.status = status
    assert type_in("buy milk", store, gemini).task.title == "buy milk"
    with pytest.raises(CommandProblem, match="couldn't find a task"):
        type_in("tomorrow 4 pm", store, gemini)


def test_works_as_before_when_offline(key_file, store):
    key_file.save(KEY)
    offline = Gemini(key_file, "http://127.0.0.1:9")
    assert type_in("buy milk", store, offline).task.title == "buy milk"


def test_key_is_checked_encrypted_and_never_shown(google, key_file, store, tmp_path, reminders):
    settings = SettingsFile(tmp_path / "settings.json")
    gemini = Gemini(key_file, google.url)
    checker = ReminderChecker(store, print)
    sound = Sound(settings, tmp_path / "sounds")
    backups = Backups(store, settings, tmp_path)
    voice = Voice(tmp_path)
    telegram_key = SecretFile(tmp_path / "telegram.key")
    telegram = Telegram(telegram_key, store, settings, voice, gemini, print)
    name = WakeName(tmp_path / "wake_word.json")
    ears = Ears(store, settings, voice, gemini, sound, reminders, name)
    app = create_app(
        store, checker, settings, voice, gemini, sound, reminders, backups, telegram, ears
    )
    page = TestClient(app, base_url="http://127.0.0.1:8765")
    saved = tmp_path / "gemini.key"
    assert page.get("/api/gemini").json() == {"connected": False}

    for wrong in ("a-wrong-key", "", "two words\nand lines", "कुंजी"):
        refused = page.put("/api/gemini", json={"key": wrong})
        assert refused.status_code == 422
        assert not wrong or wrong not in refused.text
    assert not saved.exists()

    assert page.put("/api/gemini", json={"key": f" {KEY}\n"}).json() == {"connected": True}
    assert KEY.encode() not in saved.read_bytes()
    assert Gemini(key_file, google.url).status().connected  # after a restart

    assert page.delete("/api/gemini").json() == {"connected": False}
    assert not saved.exists()


def test_a_damaged_key_file_counts_as_no_key(tmp_path):
    (tmp_path / "gemini.key").write_bytes(b"damaged")
    assert SecretFile(tmp_path / "gemini.key").read() is None
