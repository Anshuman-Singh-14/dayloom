import socket
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
from fastapi import FastAPI

from dayloom import desktop, server, single_copy


class FakeEvent:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def fire(self):
        return [handler() for handler in self.handlers]


class FakeWindow:
    """Behaves like a pywebview window: closing is cancelled if a handler returns False."""

    def __init__(self):
        names = ("closing", "minimized", "restored", "maximized")
        self.events = SimpleNamespace(**{name: FakeEvent() for name in names})
        self.visible = self.open = True
        self.restore_calls = 0

    def hide(self):
        self.visible = False

    def show(self):
        self.visible = True

    def restore(self):
        self.restore_calls += 1

    def destroy(self):
        if False not in self.events.closing.fire():
            self.open = self.visible = False

    click_x = destroy


@pytest.fixture
def window():
    return FakeWindow()


def test_closing_hides_the_window_and_open_brings_it_back(window):
    tray = desktop.TrayWindow(window)

    window.click_x()
    assert (window.open, window.visible) == (True, False)

    tray.show()
    assert window.visible


def test_quit_really_closes(window):
    desktop.TrayWindow(window).quit()

    assert not window.open


def test_does_not_hold_up_a_windows_shutdown(window, monkeypatch):
    monkeypatch.setattr(desktop, "windows_is_shutting_down", lambda: True)
    desktop.TrayWindow(window)

    window.click_x()

    assert not window.open


def test_open_restores_only_a_minimized_window(window):
    tray = desktop.TrayWindow(window)
    tray.show()
    assert window.restore_calls == 0

    window.events.minimized.fire()
    tray.show()
    assert window.restore_calls == 1


def test_only_one_copy_can_hold_the_lock(tmp_path):
    path = tmp_path / "dayloom.lock"
    try_to_lock = f"from pathlib import Path; from dayloom import single_copy; single_copy.lock(Path({str(path)!r}))"

    def second_copy():
        return subprocess.run([sys.executable, "-c", try_to_lock], capture_output=True, text=True)

    with single_copy.lock(path):
        assert "AlreadyRunning" in second_copy().stderr
    assert second_copy().returncode == 0


def test_starting_it_again_opens_the_window(window, monkeypatch):
    monkeypatch.setattr(single_copy, "OPEN", "Dayloom.Test.Open")  # not the user's own copy
    assert not single_copy.ask_to_open(wait_seconds=0)  # nobody listens

    window.hide()
    single_copy.when_asked_to_open(window.show)
    for _ in range(2):  # more than once
        window.hide()
        assert single_copy.ask_to_open(wait_seconds=0)
        deadline = time.monotonic() + 3
        while not window.visible and time.monotonic() < deadline:
            time.sleep(0.01)
        assert window.visible


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")  # uvicorn's own
def test_says_when_another_program_has_the_port(monkeypatch):
    with socket.create_server((server.HOST, 0)) as other:
        monkeypatch.setattr(server, "PORT", other.getsockname()[1])
        with pytest.raises(server.CannotStart, match="another program"):
            with server.running(FastAPI()):
                pass
