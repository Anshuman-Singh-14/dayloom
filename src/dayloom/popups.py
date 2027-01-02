"""Dayloom's own reminder popups: what they say, how long they stay, and their buttons."""

import logging
import time
import webbrowser
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from threading import Lock, Thread, Timer
from typing import Literal, Protocol
from uuid import UUID, uuid4

import pingpost
from pydantic import BaseModel

from dayloom.models import DueReminder, TaskChange
from dayloom.settings import SettingsFile
from dayloom.store import Store, TaskNotFound
from dayloom.timezone import LOCAL

SNOOZE_MIN = 10
DOWNLOAD = "download"  # the button about a new version
RELEASES = "https://github.com/Anshuman-Singh-14/dayloom/releases/latest"
SHORTEST_SECONDS = 3  # a popup stays this long even if its sound is shorter
log = logging.getLogger(__name__)


class ReminderMessage(pingpost.Message):
    """A pingpost message that also says how important it is."""

    priority: str | None = None


class Popup(BaseModel):
    id: UUID
    title: str
    body: str
    buttons: list[pingpost.Button]
    priority: str | None = None
    nozick: Literal["listening", "speaking"] | None = None  # set when it's from the assistant


class Alarm(Protocol):
    def ring(self, priority: str | None) -> None: ...
    def is_ringing(self) -> bool: ...
    def stop_ringing(self) -> None: ...


class PopupWindow(Protocol):
    def show(self, popups: int) -> None: ...
    def close(self) -> None: ...


class Popups:
    """Reminders that come together share one window and one sound.

    They stay until the sound ends, or until the user answers each of them. With "keep_popups"
    on in the settings, only the user closes them.
    """

    def __init__(
        self,
        alarm: Alarm,
        window: PopupWindow,
        settings: SettingsFile,
        on_click: Callable[[str], None],
    ) -> None:
        self._alarm, self.window, self._on_click = alarm, window, on_click
        self._settings = settings
        self._showing: list[Popup] = []
        self._note: Popup | None = None  # a silent message below the reminders
        self._lock = Lock()
        self._round = 0  # goes up with every new popup

    def __call__(self, message: pingpost.Message) -> None:
        """Show a message. This makes Popups a pingpost channel."""
        with self._lock:
            popup = Popup(id=uuid4(), **message.model_dump(exclude={"channel"}))
            self._showing.append(popup)
            self._round += 1
            try:
                self._fit_window()
            except Exception:  # better only a sound than nothing
                log.exception("Could not show the popup")
            try:
                self._alarm.ring(popup.priority)
            except Exception:  # better a silent popup than none
                log.exception("Could not play the alarm")
        Thread(target=self._wait, args=(self._round,), name="popup", daemon=True).start()

    def showing(self) -> list[Popup]:
        return ([self._note] if self._note else []) + self._showing

    def note(
        self,
        title: str,
        body: str,
        buttons: list[pingpost.Button],
        seconds: float,
        listening: bool = False,
    ) -> UUID:
        """Show a silent message from Nozick for a while, instead of any earlier one. Returns its id."""
        nozick = "listening" if listening else "speaking"
        note = Popup(id=uuid4(), title=title, body=body, buttons=buttons, nozick=nozick)
        with self._lock:
            self._note = note
            self._fit_window()

        def end() -> None:
            with self._lock:
                if self._note is note:
                    self._note = None
                    self._fit_window()

        timer = Timer(seconds, end)
        timer.daemon = True
        timer.start()
        return note.id

    def clear_note(self) -> None:
        with self._lock:
            self._note = None
            self._fit_window()

    def answer(self, popup_id: UUID, value: str | None) -> None:
        """Close one popup. value is the button's, or None if it was only dismissed."""
        with self._lock:
            popup = next((p for p in self.showing() if p.id == popup_id), None)
            if popup is None:
                return  # it closed by itself just before the click
            if popup is self._note:
                self._note = None
                self._fit_window()
            else:
                self._showing = [p for p in self._showing if p is not popup]
                if self._showing:
                    self._fit_window()
                else:
                    self._close()
        if value in [button.value for button in popup.buttons]:
            self._on_click(value)

    def answered_elsewhere(self, value: str) -> None:
        """Close the popups with this button, because it was pressed on the phone."""
        for popup in self.showing():
            if value in [button.value for button in popup.buttons]:
                self.answer(popup.id, None)

    def close(self) -> None:
        """Close every popup, because Dayloom is quitting."""
        with self._lock:
            self._note = None
            self._close()

    def _wait(self, this_round: int) -> None:
        """Close the window once the sound has ended, unless a newer popup has taken over."""
        time.sleep(SHORTEST_SECONDS)
        while self._round == this_round and self._showing:
            with self._lock:
                if self._round == this_round and not self._alarm.is_ringing():
                    if not self._settings.current.keep_popups:
                        self._close()
                    return
            time.sleep(0.1)

    def _close(self) -> None:
        self._showing = []
        self._alarm.stop_ringing()
        self._fit_window()

    def _fit_window(self) -> None:
        if showing := self.showing():
            self.window.show(len(showing))
        else:
            self.window.close()


def reminder_buttons(reminder_id: UUID, task_id: UUID) -> list[pingpost.Button]:
    return [
        pingpost.Button(label=f"Snooze {SNOOZE_MIN} min", value=f"snooze:{reminder_id}"),
        pingpost.Button(label="Done", value=f"done:{task_id}"),
    ]


def reminder_message(reminder: DueReminder) -> ReminderMessage:
    title = f"Missed: {reminder.title}" if reminder.missed else reminder.title
    due = f"{reminder.due_at.astimezone(LOCAL):%a %d %b, %I:%M %p}"
    return ReminderMessage(
        channel="popup",
        title=title,
        body=f"Due {due}",
        buttons=reminder_buttons(reminder.id, reminder.task_id),
        priority=reminder.priority,
    )


def show_reminder(reminder: DueReminder) -> None:
    pingpost.send(reminder_message(reminder))


def show_test(priority: str | None = None) -> None:
    pingpost.send(
        ReminderMessage(
            channel="popup",
            title="This is a test reminder",
            body="Its buttons only close it",
            buttons=[
                pingpost.Button(label=f"Snooze {SNOOZE_MIN} min", value="test:snooze"),
                pingpost.Button(label="Done", value="test:done"),
            ],
            priority=priority,
        )
    )


def handle_click(value: str, store: Store, now: datetime) -> bool:
    """Do what a button says. False if the task has changed too much for that."""
    action, _, id = value.partition(":")
    if action == "snooze":
        return store.snooze(UUID(id), now + timedelta(minutes=SNOOZE_MIN), now)
    changes = {
        "done": TaskChange(done=True),
        "undo": TaskChange(deleted=True),  # takes back a task that was just added
        "restore": TaskChange(deleted=False),
    }
    if action in changes:
        try:
            store.change_task(UUID(id), changes[action], now)
            return True
        except TaskNotFound:
            pass
    return False


def set_up(store: Store, alarm: Alarm, window: PopupWindow, settings: SettingsFile) -> Popups:
    def on_click(value: str) -> None:
        if value == DOWNLOAD:
            webbrowser.open(RELEASES)
        handle_click(value, store, datetime.now(UTC))

    popups = Popups(alarm, window, settings, on_click)
    pingpost.register("popup", popups)
    return popups
