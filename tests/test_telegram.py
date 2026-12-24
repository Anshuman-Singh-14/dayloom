"""Telegram, with a pretend one on this computer. No real bot is needed."""

import io
import json
import time
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from queue import Empty, Queue
from threading import Thread

import numpy as np
import pytest
import soundfile
from earshot import Utterance

from dayloom import telegram
from dayloom.gemini import Gemini
from dayloom.models import DueReminder, NewTask
from dayloom.secret_file import SecretFile
from dayloom.settings import SettingsFile
from dayloom.store import Store
from dayloom.telegram import Telegram, TelegramProblem, read_sound
from dayloom.voice import Voice

KEY = "123:pretend-key"
ME, STRANGER = 7, 8


def beep(rate=48_000, seconds=1.0):
    wave = 0.3 * np.sin(440 * 2 * np.pi * np.arange(int(rate * seconds)) / rate)
    file = io.BytesIO()
    soundfile.write(file, wave.astype("float32"), rate, format="OGG", subtype="OPUS")
    return file.getvalue()


class PretendTelegram:
    """Hands out updates, and remembers what the bot sent."""

    def __init__(self):
        self.updates, self.sent, self.clicks = [], Queue(), Queue()
        self.edits = Queue()
        self.failures = {}  # method: the error it answers with
        self.file = beep()

        class Handler(BaseHTTPRequestHandler):
            def do_POST(handler):
                body = json.loads(handler.rfile.read(int(handler.headers["Content-Length"])))
                _, bot, method = handler.path.split("/")
                status = self.failures.get(method, 200) if bot == f"bot{KEY}" else 401
                result = self.answer(method, body) if status == 200 else None
                handler.send_response(status)
                handler.end_headers()
                handler.wfile.write(json.dumps({"result": result}).encode())

            def do_GET(handler):
                assert handler.path == f"/file/bot{KEY}/voice/1.oga"
                handler.send_response(200)
                handler.end_headers()
                handler.wfile.write(self.file)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        Thread(target=self.server.serve_forever, args=[0.01], daemon=True).start()

    def answer(self, method, body):
        if method == "getMe":
            return {"username": "my_bot"}
        if method == "getUpdates":
            for _ in range(20):  # long polling, but shorter
                if new := [u for u in self.updates if u["update_id"] >= body["offset"]]:
                    return new
                time.sleep(0.01)
            return []
        if method == "getFile":
            return {"file_path": "voice/1.oga"}
        {
            "sendMessage": self.sent,
            "answerCallbackQuery": self.clicks,
            "editMessageText": self.edits,
        }[method].put(body)

    def write(self, chat=ME, kind="private", at=None, **message):
        date = int((at or datetime.now(UTC)).timestamp())
        message |= {"message_id": 1, "date": date, "chat": {"id": chat, "type": kind}}
        self.updates.append({"update_id": len(self.updates) + 1, "message": message})

    def click(self, button, chat=ME):
        message = {"message_id": 5, "text": "Before"}
        query = {"id": "q", "from": {"id": chat}, "data": button, "message": message}
        self.updates.append({"update_id": len(self.updates) + 1, "callback_query": query})

    def reply(self):
        return self.sent.get(timeout=5)

    def is_quiet(self):
        with pytest.raises(Empty):
            self.sent.get(timeout=0.3)
        return True


@pytest.fixture
def server():
    server = PretendTelegram()
    yield server
    server.server.shutdown()
    server.server.server_close()


class Transcriber:
    said = "Set a reminder for DBMS lab in 30 minutes."

    def __init__(self, folder):
        pass

    def transcribe(self, sound):
        assert len(sound) == 16_000  # a second
        return Utterance(text=self.said, source="voice", timestamp=datetime.now(UTC))


@pytest.fixture
def make(tmp_path, server, monkeypatch):
    monkeypatch.setattr(telegram, "RETRY_SECONDS", (0.05, 0.05))
    store = Store(tmp_path / "dayloom.db")
    made = []

    def make(voice_ready=True):
        voice = Voice(tmp_path, load=Transcriber, is_ready=lambda _: voice_ready)
        gemini = Gemini(SecretFile(tmp_path / "gemini.key"))
        settings = SettingsFile(tmp_path / "settings.json")
        key_file = SecretFile(tmp_path / "telegram.key")
        bot = Telegram(key_file, store, settings, voice, gemini, server.url)
        bot.store, bot.settings = store, settings
        made.append(bot)
        return bot

    yield make
    for bot in made:
        bot.stop()


def pair(bot, server):
    bot.connect(f" {KEY}\n")
    server.write(text=f"/start {bot.status().code}")
    assert server.reply()["text"].startswith("Connected to Dayloom")
    return bot


@pytest.fixture
def bot(make, server):
    return pair(make(), server)


def test_only_a_working_key_is_kept(make, server, tmp_path):
    bot = make()
    for wrong in ("", "hello", "123:not-this-one", "123:a/../b"):
        with pytest.raises(TelegramProblem, match="didn't accept"):
            bot.connect(wrong)
    server.failures["getMe"] = 500
    with pytest.raises(TelegramProblem, match="couldn't reach"):
        bot.connect(KEY)
    assert bot.status().bot is None
    assert not (tmp_path / "telegram.key").exists()


def test_nobody_is_listened_to_without_the_code(make, server):
    bot = make()
    bot.connect(KEY)
    assert bot.status().bot == "my_bot"
    server.write(text="buy milk")
    server.write(text="00000000", chat=STRANGER)
    server.write(text=bot.status().code, kind="group")
    assert server.is_quiet()
    assert bot.status().code
    assert bot.store.list_tasks() == []


def test_a_stranger_is_ignored_after_pairing(bot, server):
    task = bot.store.add_task(NewTask(title="mine"), datetime.now(UTC))
    assert bot.status().code is None
    server.write(text="buy milk", chat=STRANGER)
    server.write(voice={"file_id": "f", "duration": 1}, chat=STRANGER)
    server.click(f"undo:{task.id}", chat=STRANGER)
    assert server.is_quiet()
    assert [t.title for t in bot.store.list_tasks()] == ["mine"]


def test_text_adds_a_task_that_can_be_undone(bot, server):
    server.write(text="dbms lab tomorrow 4 pm, remind me 30 min before")
    reply = server.reply()
    assert reply["chat_id"] == ME
    first, due, reminder = reply["text"].split("\n")
    assert first == "Added: dbms lab"
    assert due.endswith("04:00 PM") and reminder.endswith("03:30 PM")
    [[undo]] = reply["reply_markup"]["inline_keyboard"]
    assert len(undo["callback_data"]) <= 64  # Telegram's limit

    server.click(undo["callback_data"])
    assert server.edits.get(timeout=5)["text"] == "Before\n\nRemoved"
    assert server.clicks.get(timeout=5) == {"callback_query_id": "q"}
    assert bot.store.list_tasks() == []


def test_a_voice_note_counts_from_when_it_was_sent(bot, server):
    sent_at = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=10)
    server.write(voice={"file_id": "f", "duration": 1}, at=sent_at)
    text = server.reply()["text"]
    assert text.startswith("I heard: “Set a reminder for DBMS lab in 30 minutes.”\n\nAdded: DBMS lab")
    [task] = bot.store.list_tasks()
    due_in = task.due_at - sent_at
    assert timedelta(minutes=29) < due_in <= timedelta(minutes=31)
    assert len(task.reminders) == 1


def test_voice_notes_that_cannot_be_used(make, server, monkeypatch):
    pair(make(voice_ready=False), server)
    server.write(voice={"file_id": "f", "duration": 61})
    assert "too long" in server.reply()["text"]
    server.write(voice={"file_id": "f", "duration": 1})
    assert "speech model" in server.reply()["text"]


def test_a_silent_or_damaged_voice_note(bot, server, monkeypatch):
    monkeypatch.setattr(Transcriber, "said", "")
    server.write(voice={"file_id": "f", "duration": 1})
    assert "couldn't hear" in server.reply()["text"]
    server.file = b"not a sound"
    server.write(voice={"file_id": "f", "duration": 1})
    assert "couldn't open" in server.reply()["text"]


def test_other_messages_get_help(bot, server):
    server.write(text="/help")
    assert server.reply()["text"] == telegram.HELP
    server.write(photo=[])
    assert server.reply()["text"] == telegram.HELP
    server.write(text="remind me tomorrow")
    assert "?" in server.reply()["text"]
    assert bot.store.list_tasks() == []


def due_reminder(bot):
    now = datetime.now(UTC)
    new = NewTask(title="lab", due_at=now, has_time=True, reminder_offsets_min=[0])
    bot.store.add_task(new, now)
    [reminder] = bot.store.claim_due_reminders(datetime.now(UTC), now - timedelta(minutes=1))
    return reminder


def test_reminder_and_its_buttons(bot, server):
    reminder = due_reminder(bot)
    bot.remind(reminder)
    message = server.reply()
    assert message["text"].startswith("⏰ lab\nDue ")
    [[snooze, done]] = message["reply_markup"]["inline_keyboard"]

    server.click(snooze["callback_data"])
    assert "Snoozed" in server.edits.get(timeout=5)["text"]
    [task] = bot.store.list_tasks()
    assert task.reminders[0].fired_at is None
    server.click(done["callback_data"])
    assert "Done" in server.edits.get(timeout=5)["text"]
    assert bot.store.list_tasks()[0].done_at

    bot.store.edit_task(task.id, NewTask(title="lab"), datetime.now(UTC))
    server.click(snooze["callback_data"])  # its reminder is gone
    assert "has changed" in server.edits.get(timeout=5)["text"]


def test_reminder_is_sent_again_after_a_failure(bot, server):
    server.failures["sendMessage"] = 502
    bot.remind(due_reminder(bot))
    time.sleep(0.03)
    del server.failures["sendMessage"]
    assert "lab" in server.reply()["text"]
    assert server.is_quiet()  # only once


def test_reminders_can_be_turned_off(bot, server):
    bot.settings.save(bot.settings.current.model_copy(update={"telegram_reminders": False}))
    bot.remind(due_reminder(bot))
    assert server.is_quiet()


def test_connection_survives_a_restart(bot, make, server, tmp_path):
    bot.stop()
    assert KEY.encode() not in (tmp_path / "telegram.key").read_bytes()
    server.updates.clear()
    again = make()
    again.start()
    assert again.status().bot == "my_bot" and again.status().code is None
    server.write(text="buy milk")
    assert server.reply()["text"].startswith("Added: buy milk")


def test_disconnecting_stops_listening(bot, make, server):
    bot.disconnect()
    server.write(text="buy milk")
    assert server.is_quiet()
    bot.remind(DueReminder(id=ID, task_id=ID, title="x", due_at=datetime.now(UTC), missed=False))
    assert server.is_quiet()
    assert make().status().bot is None


ID = "91422c12-6308-4e5c-bc57-0c9969dce5d6"


def test_a_removed_key_is_reported(bot, server):
    server.failures["getUpdates"] = 401
    deadline = time.time() + 5
    while bot.status().problem is None and time.time() < deadline:
        time.sleep(0.02)
    assert bot.status().problem == telegram.KEY_REMOVED


def test_the_key_never_reaches_the_log(bot, server, caplog):
    server.failures["sendMessage"] = 500
    server.write(text="buy milk")
    deadline = time.time() + 5
    while not caplog.records and time.time() < deadline:
        time.sleep(0.02)
    assert caplog.records
    assert KEY not in caplog.text


@pytest.mark.parametrize("rate", [16_000, 24_000, 48_000])
def test_voice_notes_become_16_khz(rate):
    sound = read_sound(beep(rate))
    assert sound.dtype == "float32" and len(sound) == 16_000
    assert np.argmax(np.abs(np.fft.rfft(sound))) == 440  # still the same tone
    assert 0.2 < np.abs(sound[4000:12000]).max() < 0.4  # and as loud
