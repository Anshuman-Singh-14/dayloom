"""Repeating tasks: coming back, ticking off and reminding again."""

import sqlite3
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
from dayloom.settings import SettingsFile
from dayloom.sound import Sound
from dayloom.store import ReminderTooEarly, Store
from dayloom.timezone import LOCAL
from dayloom.telegram import Telegram
from dayloom.voice import Voice
from dayloom.wake_name import WakeName

EVERY_DAY = [0, 1, 2, 3, 4, 5, 6]


def at(day, hour, minute=0):
    return datetime(2026, 1, day, hour, minute, tzinfo=LOCAL)  # 7 January is a Wednesday


def habit(due=at(7, 7), days=EVERY_DAY, reminders=(30,)):
    return NewTask(
        title="gym", due_at=due, has_time=True, repeat_days=days, reminder_offsets_min=reminders
    )


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "dayloom.db")


def listed(store):
    return [(t.due_at, t.done_at is not None, bool(t.repeat_days)) for t in store.list_tasks()]


def test_a_ticked_habit_comes_back_the_next_day_and_can_be_ticked_again(store):
    task = store.add_task(habit(), at(6, 12))
    store.change_task(task.id, TaskChange(done=True), at(7, 8))

    store.bring_back_habits(at(7, 23, 59))
    assert listed(store) == [(at(7, 7), True, True)]

    store.bring_back_habits(at(8, 0))
    store.bring_back_habits(at(8, 0, 1))  # and only once
    assert listed(store) == [(at(7, 7), True, False), (at(8, 7), False, True)]

    store.change_task(store.list_tasks()[1].id, TaskChange(done=True), at(8, 8))
    store.bring_back_habits(at(9, 9))
    assert [due for due, *_ in listed(store)] == [at(7, 7), at(8, 7), at(9, 7)]


def test_missed_days_do_not_pile_up(store):
    store.add_task(habit(), at(6, 12))

    store.bring_back_habits(at(12, 9))

    assert listed(store) == [(at(12, 7), False, True)]


def test_a_weekly_habit_waits_for_its_day(store):
    store.add_task(habit(days=[0, 2]), at(6, 12))  # Monday and Wednesday

    store.bring_back_habits(at(8, 0))

    assert listed(store) == [(at(12, 7), False, True)]


def test_unticking_yesterday_does_not_make_a_second_habit(store):
    task = store.add_task(habit(), at(6, 12))
    store.change_task(task.id, TaskChange(done=True), at(7, 8))
    store.bring_back_habits(at(8, 1))
    store.change_task(task.id, TaskChange(done=False), at(8, 2))

    store.bring_back_habits(at(9, 1))

    assert sum(repeats for *_, repeats in listed(store)) == 1


def test_a_deleted_habit_stays_away(store):
    task = store.add_task(habit(), at(6, 12))
    store.change_task(task.id, TaskChange(deleted=True), at(7, 8))

    store.bring_back_habits(at(8, 1))

    assert store.list_tasks() == []


def test_reminds_once_each_day(store):
    store.add_task(habit(), at(6, 12))
    shown = []
    checker = ReminderChecker(store, shown.append)
    checker._opened_at = at(6, 12)

    moment = at(6, 12)
    while moment < at(9, 12):
        checker.check(moment)
        moment += timedelta(minutes=10)

    assert [(r.due_at, r.missed) for r in shown] == [(at(d, 7), False) for d in (7, 8, 9)]


def test_after_days_away_the_missed_reminder_is_shown_and_todays_is_kept(store):
    store.add_task(habit(due=at(7, 18)), at(6, 12))
    shown = []
    checker = ReminderChecker(store, shown.append)
    checker._opened_at = at(10, 9)

    checker.check(at(10, 9))
    assert [(r.due_at, r.missed) for r in shown] == [(at(7, 18), True)]

    checker.check(at(10, 17, 30))
    assert [(r.due_at, r.missed) for r in shown[1:]] == [(at(10, 18), False)]


def test_a_reminder_must_fit_between_two_days(store):
    with pytest.raises(ReminderTooEarly):
        store.add_task(habit(reminders=[1440]), at(6, 12))

    store.add_task(habit(reminders=[7 * 60]), at(6, 12))  # midnight is the earliest
    store.add_task(habit(days=[2], reminders=[1440]), at(6, 12))


def test_a_sentence_makes_a_habit_and_problems_are_explained(store, tmp_path, reminders):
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

    made = client.post("/api/commands", json={"text": "gym every monday 7 am"}).json()
    early = {"text": "vitamins every day at 9 am, remind me 1 day before"}

    assert (made["task"]["repeat_days"], made["sure"]) == ([0], True)
    problem = client.post("/api/commands", json=early)
    assert problem.status_code == 422
    assert "too often" in problem.json()["detail"]


def test_databases_from_0_4_0_still_open(tmp_path):
    path = tmp_path / "dayloom.db"
    Store(path).add_task(NewTask(title="old"), at(6, 12))
    with sqlite3.connect(path) as db:
        db.execute("ALTER TABLE tasks DROP COLUMN repeat_days")
        db.execute("ALTER TABLE tasks DROP COLUMN priority")
    db.close()

    [task] = Store(path).list_tasks()
    assert (task.repeat_days, task.priority) == ([], None)


@pytest.mark.parametrize("reminders", [(60, 30), (30,)])
def test_a_habit_added_late_keeps_its_reminders_for_later_days(store, reminders):
    store.add_task(habit(reminders=reminders), at(7, 6, 45))  # both times have gone by

    assert len(store.claim_due_reminders(at(7, 6, 46), at(7, 6))) == 1  # they don't ring together

    store.bring_back_habits(at(8, 0, 1))
    comes_back = next(task for task in store.list_tasks() if task.repeat_days)
    assert {r.offset_min for r in comes_back.reminders} == set(reminders)
    assert all(r.fired_at is None for r in comes_back.reminders)
