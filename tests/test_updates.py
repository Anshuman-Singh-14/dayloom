"""Looking for a new version, with a pretend GitHub on this computer."""

import json
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.metadata import version
from threading import Thread
from urllib.error import HTTPError

import pytest

from dayloom import popups, updates
from dayloom.settings import Settings, SettingsFile
from dayloom.store import Store

NOW = datetime(2026, 1, 7, 10, 0, tzinfo=UTC)


class GitHub:
    def __init__(self):
        self.tag, self.status, self.asked = "v99.0.0", 200, []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(handler):
                self.asked.append(dict(handler.headers))
                handler.send_response(self.status)
                handler.end_headers()
                handler.wfile.write(json.dumps({"tag_name": self.tag}).encode())

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        Thread(target=self.server.serve_forever, args=[0.01], daemon=True).start()


class Notes:
    def __init__(self):
        self.shown = []

    def note(self, title, body, buttons, seconds):
        self.shown.append((title, [button.label for button in buttons]))


class Window:
    def show(self, popups):
        pass

    def close(self):
        pass


@pytest.fixture
def github():
    github = GitHub()
    yield github
    github.server.shutdown()
    github.server.server_close()


@pytest.fixture
def look(tmp_path, github):
    settings, notes = SettingsFile(tmp_path / "settings.json"), Notes()
    settings.save(Settings(setup_done=True))

    def look(now=NOW, **changes):
        settings.save(settings.current.model_copy(update=changes))
        updates.check(tmp_path / "update_check.txt", settings, notes, now, github.url)
        return notes.shown

    return look


def test_tells_about_a_newer_version_once_a_week(look, github):
    news = ("Dayloom 99.0.0 is out", ["Download", "Later"])

    assert look() == [news]
    assert look(NOW + timedelta(days=6)) == [news]
    assert len(github.asked) == 1
    assert look(NOW + timedelta(days=7)) == [news, news]


@pytest.mark.parametrize("tag", [f"v{version('dayloom')}", "v0.9.0"])
def test_says_nothing_without_a_newer_version(look, github, tag):
    github.tag = tag

    assert look() == []


def test_can_be_turned_off_and_waits_for_the_setup(look, github):
    assert look(check_updates=False) == []
    assert look(check_updates=True, setup_done=False) == []
    assert github.asked == []


def test_tries_again_at_the_next_start_after_a_problem(look, github):
    github.status = 500
    with pytest.raises(HTTPError):
        look()
    github.status, github.tag = 200, "nonsense"
    with pytest.raises(ValueError):
        look()

    github.tag = "v99.0.0"
    assert len(look()) == 1


def test_sends_nothing_about_the_user(look, github):
    look()

    [headers] = github.asked
    assert headers.keys() <= {"Accept-Encoding", "Host", "User-Agent", "Connection"}
    assert headers["User-Agent"] == "Dayloom"


def test_ten_is_newer_than_nine():
    assert updates._numbers("1.10.0") > updates._numbers("1.9.0")


def test_download_opens_the_release_page(tmp_path, monkeypatch, github):
    opened = []
    monkeypatch.setattr(popups.webbrowser, "open", opened.append)

    settings = SettingsFile(tmp_path / "settings.json")
    settings.save(Settings(setup_done=True))
    shown = popups.set_up(Store(tmp_path / "dayloom.db"), None, Window(), settings)
    updates.check(tmp_path / "update_check.txt", settings, shown, NOW, github.url)
    shown.answer(shown.showing()[0].id, popups.DOWNLOAD)

    assert opened == ["https://github.com/Anshuman-Singh-14/dayloom/releases/latest"]
