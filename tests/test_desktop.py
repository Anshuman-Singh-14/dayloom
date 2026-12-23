import subprocess
import sys
from types import SimpleNamespace

import pytest

from dayloom import desktop, single_copy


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
