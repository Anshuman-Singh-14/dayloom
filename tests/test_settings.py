import pytest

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


@pytest.mark.parametrize("damaged", [b"", b"not json", b'{"translucent": "maybe"}', b"\xff\xfe"])
def test_damaged_file_does_not_stop_the_app(tmp_path, damaged):
    path = tmp_path / "settings.json"
    path.write_bytes(damaged)

    assert SettingsFile(path).current == Settings()
