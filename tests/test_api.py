import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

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

US = "http://127.0.0.1:8765"
LAB = {
    "title": "dbms lab",
    "due_at": "2099-01-08T16:00:00+05:30",
    "has_time": True,
    "reminder_offsets_min": [30],
}


@pytest.fixture
def shown():
    return []


@pytest.fixture
def client(tmp_path, shown, reminders):
    store = Store(tmp_path / "dayloom.db")
    checker = ReminderChecker(store, shown.append, every_seconds=0.02)
    settings = SettingsFile(tmp_path / "settings.json")
    gemini = Gemini(SecretFile(tmp_path / "gemini.key"))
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
    with TestClient(app, base_url=US) as client:
        yield client


def test_added_task_is_listed_with_times_in_utc(client):
    added = client.post("/api/tasks", json=LAB)

    assert added.status_code == 201
    assert client.get("/api/tasks").json() == [added.json()]
    assert added.json()["due_at"] == "2099-01-08T10:30:00Z"
    assert added.json()["reminders"][0]["fire_at"] == "2099-01-08T10:00:00Z"


def test_tasks_are_listed_soonest_first(client):
    client.post("/api/tasks", json={"title": "buy milk"})
    client.post("/api/tasks", json=LAB)
    client.post("/api/tasks", json=LAB | {"title": "sooner", "due_at": "2099-01-08T15:00:00+05:30"})

    assert [t["title"] for t in client.get("/api/tasks").json()] == ["sooner", "dbms lab", "buy milk"]


@pytest.mark.parametrize(
    "change",
    [
        {"title": "  "},
        {"due_at": "2099-01-08T16:00:00"},  # which timezone?
        {"due_at": "9999-12-31T23:00:00+00:00"},  # it couldn't be shown in Indian time
        {"due_at": "0001-01-01T00:00:00+05:30"},
        {"has_time": False},  # nothing to count the reminder back from
        {"due_at": None},
    ],
)
def test_bad_tasks_are_rejected(client, change):
    assert client.post("/api/tasks", json=LAB | change).status_code == 422
    assert client.get("/api/tasks").json() == []


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({}, 200),
        ({"Origin": US}, 200),
        ({"Origin": "https://evil.example"}, 403),
        ({"Origin": "http://127.0.0.1:9999"}, 403),
        ({"Origin": "null"}, 403),
        ({"Host": "evil.example:8765"}, 403),
    ],
)
def test_other_origins_are_rejected(client, headers, status):
    assert client.get("/api/tasks", headers=headers).status_code == status


def test_running_app_fires_a_due_reminder(client, shown):
    soon = datetime.now(UTC) + timedelta(seconds=0.2)
    client.post("/api/tasks", json=LAB | {"due_at": soon.isoformat(), "reminder_offsets_min": [0]})

    deadline = time.monotonic() + 5
    while not shown and time.monotonic() < deadline:
        time.sleep(0.02)

    assert [(r.title, r.missed) for r in shown] == [("dbms lab", False)]


def test_serves_the_page_without_hiding_the_api(tmp_path, reminders):
    (tmp_path / "index.html").write_text("the page")
    (tmp_path / "app.js").write_text("")
    store = Store(tmp_path / "dayloom.db")
    settings = SettingsFile(tmp_path / "settings.json")
    checker, voice = ReminderChecker(store, print), Voice(tmp_path)
    gemini = Gemini(SecretFile(tmp_path / "gemini.key"))
    sound = Sound(settings, tmp_path / "sounds")
    backups = Backups(store, settings, tmp_path)
    telegram_key = SecretFile(tmp_path / "telegram.key")
    telegram = Telegram(telegram_key, store, settings, voice, gemini, print)
    name = WakeName(tmp_path / "wake_word.json")
    ears = Ears(store, settings, voice, gemini, sound, reminders, name)
    app = create_app(
        store, checker, settings, voice, gemini, sound, reminders, backups, telegram, ears, tmp_path
    )

    with TestClient(app, base_url=US) as client:
        assert client.get("/").text == "the page"
        assert client.get("/app.js").headers["content-type"].startswith("text/javascript")
        assert client.get("/api/tasks").json() == []


def test_command_box(client):
    good = client.post("/api/commands", json={"text": "dbms lab tomorrow 4 pm"})
    assert (good.status_code, good.json()["sure"]) == (201, True)
    assert client.get("/api/tasks").json() == [good.json()["task"]]

    bad = client.post("/api/commands", json={"text": "report tomorrow, remind me 1 hour before"})
    assert (bad.status_code, "Add a time" in bad.json()["detail"]) == (422, True)


def test_settings_can_be_read_and_changed(client):
    assert client.get("/api/settings").json()["translucent"] is False
    looks = {"translucent": True, "blur": 0, "transparency": 100, "tint": 0}
    hours = {"suggest_from_hour": 7, "suggest_until_hour": 24, "usual_length_min": 30}
    sound = {"microphone": "Headset mic", "speaker": "Headset", "alarm": "", "usual_reminder_min": 5}
    own = {"id": "1", "name": "Urgent", "color": "#ff0000", "alarm": None}
    levels = {"keep_popups": True, "priorities_on": False, "priorities": [own]}
    switches = {"start_with_windows": False, "check_updates": True, "setup_done": True}
    new = looks | levels | sound | hours | switches
    new |= {"backups_on": False, "hands_free": True, "telegram_reminders": False, "backup_folder": "D:\\"}

    assert client.put("/api/settings", json=new).status_code == 200
    assert client.put("/api/settings", json=new | {"tint": 101}).status_code == 422
    assert client.put("/api/settings", json=new | {"suggest_until_hour": 7}).status_code == 422

    bad = {"priorities": [own | {"color": "red"}]}
    assert client.put("/api/settings", json=new | bad).status_code == 422

    assert client.get("/api/settings").json() == new


def test_a_task_can_be_edited_ticked_off_and_deleted(client):
    url = f"/api/tasks/{client.post('/api/tasks', json=LAB).json()['id']}"

    assert client.put(url, json=LAB | {"title": "os lab"}).json()["title"] == "os lab"
    assert client.put(url, json=LAB | {"title": " "}).status_code == 422

    assert client.patch(url, json={"done": True}).status_code == 204
    assert client.get("/api/tasks").json()[0]["done_at"] is not None

    assert client.patch(url, json={"deleted": True}).status_code == 204
    assert client.get("/api/tasks").json() == []
    assert client.put(url, json=LAB).status_code == 404



def test_a_priority_can_be_changed_and_stays_with_the_task(client):
    url = f"/api/tasks/{client.post('/api/tasks', json=LAB | {'priority': 'low'}).json()['id']}"
    assert client.put(url, json=LAB | {"priority": "high"}).json()["priority"] == "high"
    assert client.get("/api/tasks").json()[0]["priority"] == "high"


def test_history_can_be_searched(client):
    client.post("/api/tasks", json=LAB)

    [entry] = client.get("/api/history", params={"search": LAB["title"][:3]}).json()["entries"]
    assert (entry["action"], entry["title"]) == ("Added", LAB["title"])
    assert client.get("/api/history", params={"day": "2020-01-01"}).json()["entries"] == []
    assert client.get("/api/history", params={"day": "soon"}).status_code == 422


def test_backup_and_restore(client):
    client.post("/api/tasks", json=LAB)
    [backup] = client.post("/api/backups").json()["backups"]
    client.post("/api/tasks", json={"title": "later"})

    assert client.post("/api/backups/restore", json={"name": backup["name"]}).status_code == 204
    assert [task["title"] for task in client.get("/api/tasks").json()] == [LAB["title"]]
    assert client.post("/api/backups/restore", json={"name": "x"}).status_code == 422


def test_telegram_needs_a_real_key(client):
    nothing = {"bot": None, "code": None, "problem": None}
    assert client.get("/api/telegram").json() == nothing
    answer = client.put("/api/telegram", json={"key": "my secret"})
    assert answer.status_code == 422
    assert "secret" not in answer.text
    assert client.delete("/api/telegram").json() == nothing


def test_the_wake_word_can_be_changed(client):
    assert client.get("/api/ears").json()["name"] == "Hey Nozick"
    answer = client.put("/api/ears/name", json={"name": "?"})
    assert (answer.status_code, "English" in answer.json()["detail"]) == (422, True)
    assert client.delete("/api/ears/recordings").json()["recorded"] == 0
    assert client.put("/api/ears/name", json={"name": "hey nozick"}).status_code == 200
