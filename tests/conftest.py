"""Stand-ins that several tests share."""

import pytest

from dayloom.popups import Popups
from dayloom.settings import SettingsFile


class Alarm:
    """Rings without a sound until it is stopped or told to end."""

    ringing = False
    rung = 0

    def ring(self, priority):
        self.priority = priority
        self.ringing = True
        self.rung += 1

    def is_ringing(self):
        return self.ringing

    def stop_ringing(self):
        self.ringing = False


class Window:
    size = 0  # how many popups it has room for; 0 is closed

    def show(self, popups):
        self.size = popups

    def close(self):
        self.size = 0


@pytest.fixture
def reminders(tmp_path):
    """Popups that are never really shown."""
    clicked = []
    settings = SettingsFile(tmp_path / "popup-settings.json")
    popups = Popups(Alarm(), Window(), settings, clicked.append)
    popups.clicked = clicked
    return popups
