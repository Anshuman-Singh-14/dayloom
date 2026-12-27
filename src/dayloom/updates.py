"""Tells the user about a new version of Dayloom. Looks once a week, when Dayloom starts.

It only asks GitHub for the newest version number. Nothing is downloaded or installed.
"""

import json
import logging
import re
from datetime import UTC, datetime, timedelta
from http.client import HTTPException
from importlib.metadata import version
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen

import pingpost

from dayloom.popups import DOWNLOAD, Popups
from dayloom.safe_file import write_safely
from dayloom.settings import SettingsFile

log = logging.getLogger(__name__)

SERVICE = "https://api.github.com/repos/Anshuman-Singh-14/dayloom/releases/latest"
EVERY = timedelta(days=7)
WAIT_SECONDS = 10
POPUP_SECONDS = 60 * 60


def start(file: Path, settings: SettingsFile, popups: Popups) -> None:
    """Look in the background, so Dayloom never waits for the internet."""

    def look() -> None:
        try:
            check(file, settings, popups, datetime.now(UTC))
        except (OSError, HTTPException, ValueError, LookupError, TypeError) as problem:
            log.warning("Couldn't look for a new version: %s", type(problem).__name__)
        except Exception:
            log.exception("Couldn't tell about a new version")

    Thread(target=look, name="updates", daemon=True).start()


def check(
    file: Path, settings: SettingsFile, popups: Popups, now: datetime, service: str = SERVICE
) -> None:
    """The file remembers when it last got an answer. Offline, it tries again at the next start."""
    chosen = settings.current
    if not chosen.check_updates or not chosen.setup_done or not _is_time(file, now):
        return
    newest, ours = _newest(service), version("dayloom")
    write_safely(file, now.isoformat().encode())
    if _numbers(newest) > _numbers(ours):
        popups.note(
            f"Dayloom {newest} is out",
            f"You have {ours}. Updating keeps your tasks and settings.",
            [pingpost.Button(label="Download", value=DOWNLOAD), pingpost.Button(label="Later", value="later")],
            POPUP_SECONDS,
        )


def _is_time(file: Path, now: datetime) -> bool:
    try:
        last = datetime.fromisoformat(file.read_text())
        return not timedelta(0) <= now - last < EVERY  # also if the PC's clock was wrong
    except (OSError, ValueError, TypeError):  # never looked, or a damaged file
        return True


def _newest(service: str) -> str:
    # GitHub wants every program to say its name.
    with urlopen(Request(service, headers={"User-Agent": "Dayloom"}), timeout=WAIT_SECONDS) as reply:
        tag = json.load(reply)["tag_name"]
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("not a version")
    return tag[1:]


def _numbers(version: str) -> list[int]:
    """So that 1.10.0 is newer than 1.9.0."""
    return [int(part) for part in version.split(".")]
