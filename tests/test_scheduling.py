"""Suggesting a free time, and never booking the same time twice."""

import random
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from dayloom.api import create_app
from dayloom.backup import Backups
from dayloom.ears import Ears
from dayloom.gemini import Gemini
from dayloom.models import NewTask, TaskChange
from dayloom.reminders import ReminderChecker
from dayloom.secret_file import SecretFile
from dayloom.settings import Settings, SettingsFile
from dayloom.sound import Sound
from dayloom.store import Store, TimeTaken
from dayloom.timezone import LOCAL
from dayloom.telegram import Telegram
from dayloom.voice import Voice
from dayloom.wake_name import WakeName


def at(day, hour, minute=0):
    return datetime(2026, 1, day, hour, minute, tzinfo=LOCAL)  # 7 January is a Wednesday


NOW = at(7, 10, 5)
USUAL = Settings()  # 9 am to 9 pm, 1 hour


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "dayloom.db")


def add(store, title="essay", due=None, minutes=None, timed=True, days=()):
    new = NewTask(
        title=title,
        due_at=due,
        has_time=due is not None and timed,
        duration_min=minutes,
        repeat_days=days,
    )
    return store.add_task(new, NOW)


def suggested(store, task, after=None, now=NOW, settings=USUAL):
    return store.suggest_time(task.id, settings, now, after).start


def test_the_first_free_time_is_suggested_but_not_saved(store):
    task = add(store)

    assert suggested(store, task) == at(7, 10, 15)
    assert store.list_tasks() == [task]


def test_busy_times_are_skipped(store):
    add(store, "lab", at(7, 10), minutes=120)
    add(store, "call", at(7, 12, 30))  # no length, so it counts as an hour
    task = add(store)

    assert suggested(store, task) == at(7, 13, 30)
    assert suggested(store, add(store, "quick", minutes=30)) == at(7, 12)


def test_finished_tasks_leave_their_time_free(store):
    lab = add(store, "lab", at(7, 10), minutes=120)
    store.change_task(lab.id, TaskChange(done=True), NOW)

    assert suggested(store, add(store)) == at(7, 10, 15)


def test_stays_between_9_am_and_9_pm(store):
    task = add(store, minutes=120)

    assert suggested(store, task, now=at(7, 6)) == at(7, 9)
    assert suggested(store, task, now=at(7, 19)) == at(7, 19)
    assert suggested(store, task, now=at(7, 19, 1)) == at(8, 9)
    assert suggested(store, add(store, minutes=13 * 60)) is None


def test_the_chosen_hours_and_length_are_used(store):
    add(store, "call", at(7, 22))  # no length either, so it also takes the chosen one
    late = Settings(suggest_from_hour=22, suggest_until_hour=24, usual_length_min=30)
    task = add(store)

    assert suggested(store, task, settings=late) == at(7, 22, 30)
    assert suggested(store, task, after=at(7, 23, 30), settings=late) == at(8, 22)
    booked = store.schedule_task(task.id, at(7, 23, 30), late, NOW)
    assert booked.duration_min == 30


def test_habits_keep_their_later_days_busy(store):
    add(store, "class", at(7, 9), minutes=12 * 60, days=[2, 3])  # Wednesday and Thursday

    assert suggested(store, add(store)) == at(9, 9)


def test_a_chosen_date_is_kept(store):
    essay = add(store, due=at(9, 0), timed=False)
    assert suggested(store, essay) == at(9, 9)

    add(store, "trip", at(9, 9), minutes=12 * 60)
    assert suggested(store, essay) is None  # that day is full

    assert suggested(store, essay, now=at(10, 8)) == at(10, 9)  # overdue, so any day will do


def test_another_time_comes_later(store):
    assert suggested(store, add(store), after=at(7, 10, 15)) == at(7, 10, 30)


def test_approving_books_the_time_once(store):
    first, second = add(store), add(store)
    slot = suggested(store, first)

    booked = store.schedule_task(first.id, slot, USUAL, NOW)
    assert (booked.due_at, booked.has_time, booked.duration_min) == (slot, True, 60)

    with pytest.raises(TimeTaken):
        store.schedule_task(second.id, slot, USUAL, NOW)
    assert suggested(store, second) == at(7, 11, 15)


def test_a_time_that_has_passed_cannot_be_approved(store):
    task = add(store)

    with pytest.raises(TimeTaken):
        store.schedule_task(task.id, at(7, 10, 15), USUAL, at(7, 10, 20))


def test_timed_tasks_and_habits_get_no_suggestion(store):
    assert suggested(store, add(store, due=at(8, 9))) is None
    assert suggested(store, add(store, due=at(8, 0), timed=False, days=[3])) is None


@pytest.mark.parametrize("seed", range(3))
def test_never_double_books(store, seed):
    dice = random.Random(seed)
    busy = []
    for _ in range(8):
        due = at(7 + dice.randrange(4), dice.randrange(8, 21), dice.choice([0, 10, 45]))
        busy.append(add(store, "busy", due, dice.choice([None, 20, 90, 200])))
    booked = []
    for _ in range(12):
        task = add(store, minutes=dice.choice([None, 25, 60, 150]))
        booked.append(store.schedule_task(task.id, suggested(store, task), USUAL, NOW))

    def span(task):
        return task.due_at, task.due_at + timedelta(minutes=task.duration_min or 60)

    for n, one in enumerate(booked):
        start, end = span(one)
        for other in booked[:n] + busy:
            begins, ends = span(other)
            assert end <= begins or ends <= start


def test_the_api_suggests_and_books(store, tmp_path, reminders):
    settings = SettingsFile(tmp_path / "s.json")
    gemini = Gemini(SecretFile(tmp_path / "gemini.key"))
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
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    urls = [f"/api/tasks/{add(store).id}" for _ in range(2)]

    slot = {"start": client.get(f"{urls[0]}/suggestion").json()["start"]}
    later = client.get(f"{urls[0]}/suggestion", params={"after": slot["start"]}).json()

    assert later["start"] > slot["start"]
    assert client.post(f"{urls[0]}/schedule", json=slot).json()["has_time"] is True
    refused = client.post(f"{urls[1]}/schedule", json=slot)
    assert (refused.status_code, "isn't free" in refused.json()["detail"]) == (409, True)


def test_booking_a_time_keeps_the_priority_and_adds_the_usual_reminder(tmp_path):
    store, now = Store(tmp_path / "dayloom.db"), datetime(2026, 1, 7, 10, 7, tzinfo=LOCAL)
    settings = Settings(usual_reminder_min=10)
    task = store.add_task(NewTask(title="read", priority="high"), now)

    start = store.suggest_time(task.id, settings, now, None).start
    booked = store.schedule_task(task.id, start, settings, now)

    assert booked.priority == "high"
    assert len(booked.reminders) == 1
