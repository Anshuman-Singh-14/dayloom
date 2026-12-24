"""Making backups, going back to one, and what is kept."""

import csv
import sqlite3
from datetime import datetime, timedelta
from zipfile import ZipFile

import pytest

from dayloom.backup import BackupProblem, Backups
from dayloom.models import NewTask, TaskChange
from dayloom.settings import Settings, SettingsFile
from dayloom.store import Store
from dayloom.timezone import LOCAL

NOW = datetime(2026, 1, 7, 10, 0, tzinfo=LOCAL)
MINUTE, DAY = timedelta(minutes=1), timedelta(days=1)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "dayloom.db")


@pytest.fixture
def settings(tmp_path):
    return SettingsFile(tmp_path / "settings.json")


@pytest.fixture
def backups(store, settings, tmp_path):
    return Backups(store, settings, tmp_path)


def names(backups):
    return [backup.name for backup in backups.status().backups]


def titles(store):
    return sorted(task.title for task in store.list_tasks())


def test_one_a_day_and_only_the_last_seven_days(store, backups):
    store.add_task(NewTask(title="lab"), NOW)
    for day in range(9):
        backups.check(NOW + day * DAY)
        backups.check(NOW + day * DAY + MINUTE)

    assert names(backups) == [f"Dayloom 2026-01-{day:02} 10.00.00.zip" for day in range(15, 8, -1)]


def test_a_second_backup_replaces_the_one_from_that_day(store, backups):
    store.add_task(NewTask(title="lab"), NOW)
    backups.make(NOW - DAY)
    backups.make(NOW)
    backups.make(NOW + MINUTE)

    assert names(backups) == ["Dayloom 2026-01-07 10.01.00.zip", "Dayloom 2026-01-06 10.00.00.zip"]


def test_nothing_happens_when_off_or_empty(store, settings, backups):
    backups.check(NOW)
    assert names(backups) == []

    store.add_task(NewTask(title="lab"), NOW)
    settings.save(Settings(backups_on=False))
    backups.check(NOW)
    assert names(backups) == []


def test_restore_brings_everything_back_and_keeps_the_history(store, settings, backups, tmp_path):
    (tmp_path / "sounds").mkdir()
    (tmp_path / "sounds" / "song.mp3").write_bytes(b"la la")
    settings.save(Settings(alarm="song.mp3", tint=70))
    lab = store.add_task(NewTask(title="lab"), NOW)
    backups.make(NOW)
    store.change_task(lab.id, TaskChange(deleted=True), NOW + MINUTE)
    store.add_task(NewTask(title="later"), NOW + MINUTE)
    (tmp_path / "sounds" / "song.mp3").unlink()
    settings.save(Settings(tint=5, speaker="Headset", start_with_windows=True))

    backups.restore(names(backups)[0], NOW + 2 * MINUTE)

    assert titles(store) == ["lab"]
    assert (tmp_path / "sounds" / "song.mp3").read_bytes() == b"la la"
    now = settings.current
    assert (now.alarm, now.tint) == ("song.mp3", 70)
    assert (now.speaker, now.start_with_windows) == ("Headset", True)  # about this PC
    history = store.read_history([]).entries
    assert [(entry.action, entry.title) for entry in history] == [
        ("Went back to the backup from", "Wed 7 Jan 2026, 10:00 am"),
        ("Added", "later"),
        ("Deleted", "lab"),
        ("Added", "lab"),
    ]


def test_a_restore_can_be_undone(store, backups):
    store.add_task(NewTask(title="lab"), NOW)
    backups.make(NOW)
    store.add_task(NewTask(title="later"), NOW)
    backups.restore(names(backups)[0], NOW + MINUTE)

    safety = backups.status().backups[0]
    assert safety.before_restore
    backups.restore(safety.name, NOW + 2 * MINUTE)
    assert titles(store) == ["lab", "later"]


def test_a_reminder_does_not_fire_again_after_a_restore(store, backups):
    due = {"due_at": NOW + 60 * MINUTE, "has_time": True, "reminder_offsets_min": [30, 0]}
    store.add_task(NewTask(title="lab", **due), NOW)
    backups.make(NOW)
    assert len(store.claim_due_reminders(NOW + 30 * MINUTE, NOW)) == 1

    backups.restore(names(backups)[0], NOW + 31 * MINUTE)

    assert store.claim_due_reminders(NOW + 32 * MINUTE, NOW) == []
    assert len(store.claim_due_reminders(NOW + 60 * MINUTE, NOW)) == 1


def test_a_new_pc_gets_the_tasks_and_the_history(store, backups, tmp_path):
    store.add_task(NewTask(title="lab"), NOW)
    backups.make(NOW)
    new_pc = tmp_path / "new"
    other = Store(new_pc / "dayloom.db")
    settings = SettingsFile(new_pc / "settings.json")
    (tmp_path / "backups").rename(tmp_path / "Dayloom backups")
    settings.save(Settings(backup_folder=str(tmp_path)))

    there = Backups(other, settings, new_pc)
    there.restore(names(there)[0], NOW + DAY)

    assert titles(other) == ["lab"]
    assert [entry.action for entry in other.read_history([]).entries][-1] == "Added"
    assert settings.current.backup_folder == str(tmp_path)


@pytest.mark.parametrize("damage", ["not a zip", "no database", "bad database"])
def test_a_damaged_backup_changes_nothing(store, backups, tmp_path, damage):
    store.add_task(NewTask(title="lab"), NOW)
    backups.make(NOW)
    file = tmp_path / "backups" / names(backups)[0]
    if damage == "not a zip":
        file.write_bytes(b"oops")
    else:
        with ZipFile(file, "w") as broken:
            broken.writestr("settings.json", "{}")
            if damage == "bad database":
                broken.writestr("dayloom.db", b"oops" * 1000)

    with pytest.raises(BackupProblem, match="can't be read"):
        backups.restore(file.name, NOW)
    assert titles(store) == ["lab"]
    assert len(store.read_history([]).entries) == 1


def test_a_restore_that_fails_halfway_changes_nothing(store, backups, monkeypatch):
    store.add_task(NewTask(title="lab"), NOW)
    backups.make(NOW)
    store.add_task(NewTask(title="later"), NOW)
    monkeypatch.setattr("dayloom.history.record_restore", lambda *a: 1 / 0)

    with pytest.raises(ZeroDivisionError):
        backups.restore(names(backups)[0], NOW + MINUTE)
    assert titles(store) == ["lab", "later"]


def test_only_listed_backups_can_be_restored(backups):
    for name in ("../dayloom.db", "Dayloom 2026-01-07 10.00.00.zip"):
        with pytest.raises(BackupProblem, match="isn't there"):
            backups.restore(name, NOW)


def test_a_missing_folder_is_reported_until_it_is_back(store, settings, backups, tmp_path):
    usb = tmp_path / "usb"
    settings.save(Settings(backup_folder=str(usb)))
    store.add_task(NewTask(title="lab"), NOW)
    backups.check(NOW)
    assert "Couldn't save" in backups.status().problem
    assert not usb.exists()

    usb.mkdir()
    (usb / "Dayloom backups").mkdir()
    (usb / "Dayloom backups" / "my own notes.zip").write_bytes(b"mine")
    for day in range(9):
        backups.check(NOW + day * DAY)
    assert backups.status().problem is None
    assert (usb / "Dayloom backups" / "my own notes.zip").exists()


def test_the_history_file_opens_in_excel(store, backups, tmp_path):
    store.add_task(NewTask(title="=1+1"), NOW)
    store.add_task(NewTask(title="परीक्षा, room 2", due_at=NOW, has_time=True), NOW)
    backups.make(NOW)

    path = tmp_path / "backups" / "history.csv"
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(path.open(encoding="utf-8-sig", newline="")))
    assert rows[0] == ["Date", "Time", "What happened", "Task", "Details", "Task ID"]
    assert rows[1][:4] == ["2026-01-07", "10:00:00", "Added", "'=1+1"]
    assert rows[2][3:5] == ["परीक्षा, room 2", "Due: Wed 7 Jan 2026, 10:00 am"]


def test_an_open_history_file_does_not_stop_the_backup(store, backups, monkeypatch):
    def locked(*_):
        raise PermissionError

    monkeypatch.setattr(store, "write_history", locked)
    store.add_task(NewTask(title="lab"), NOW)
    backups.make(NOW)

    assert len(names(backups)) == 1


def test_the_gemini_key_is_left_out(store, backups, tmp_path):
    (tmp_path / "gemini.key").write_bytes(b"secret")
    backups.make(NOW)

    with ZipFile(tmp_path / "backups" / names(backups)[0]) as backup:
        assert backup.namelist() == ["dayloom.db", "settings.json"]


def test_check_accepts_only_healthy_databases(store, tmp_path):
    Store.check(tmp_path / "dayloom.db")
    (tmp_path / "other.db").write_bytes(b"")
    with pytest.raises(sqlite3.DatabaseError):
        Store.check(tmp_path / "other.db")
