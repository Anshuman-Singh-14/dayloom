import pytest

from dayloom import safe_file
from dayloom.settings import Settings, SettingsFile


def test_choice_survives_a_restart_and_is_announced(tmp_path):
    path = tmp_path / "settings.json"
    file = SettingsFile(path)
    assert file.current == Settings(translucent=False)
    announced = []
    file.listeners.append(announced.append)

    file.save(Settings(translucent=True))

    assert announced == [Settings(translucent=True)]
    assert SettingsFile(path).current == Settings(translucent=True)


@pytest.mark.parametrize("damaged", [b"", b"not json", b'{"translucent": "maybe"}', b'{"suggest_from_hour": 22}', b"\xff\xfe"])
def test_damaged_file_does_not_stop_the_app(tmp_path, damaged):
    path = tmp_path / "settings.json"
    path.write_bytes(damaged)

    assert SettingsFile(path).current == Settings()


def test_older_files_keep_their_choices_and_still_get_the_first_questions(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"translucent": true, "tint": 35}')

    current = SettingsFile(path).current

    assert (current.translucent, current.tint, current.setup_done) == (True, 35, False)
    assert (current.suggest_from_hour, current.suggest_until_hour) == (9, 21)


def test_a_crash_while_saving_keeps_the_old_choices(tmp_path, monkeypatch):
    settings = SettingsFile(tmp_path / "settings.json")
    settings.save(Settings(tint=33))

    def crash(file):
        raise OSError("the power went out")

    monkeypatch.setattr(safe_file.os, "fsync", crash)
    with pytest.raises(OSError):
        settings.save(Settings(tint=44))

    assert SettingsFile(tmp_path / "settings.json").current.tint == 33
    assert [file.name for file in tmp_path.iterdir()] == ["settings.json"]
