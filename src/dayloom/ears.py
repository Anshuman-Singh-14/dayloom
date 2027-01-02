"""Hands-free tasks: say "Hey Nozick" and then the task. Off until the user turns it on.

While the popup about the new task is showing, "Nozick, edit" and then a change corrects it, and
"Nozick, remove it" removes it. "Hey Nozick, remove the last task" works at any time.
"""

import logging
import time
from datetime import UTC, datetime
from queue import Empty, SimpleQueue
from threading import Event, Thread
from typing import NamedTuple
from uuid import UUID

import earshot
import numpy as np
import pingpost
from pydantic import BaseModel

from dayloom.commands import CommandProblem, CommandResult, describe, run_command
from dayloom.edits import after_edit, edit, wants_removal
from dayloom.gemini import Gemini
from dayloom.models import TaskChange
from dayloom.popups import Popups
from dayloom.settings import Settings, SettingsFile
from dayloom.sound import Sound
from dayloom.store import Store
from dayloom.voice import Voice
from dayloom.wake_name import RECORDINGS, NameProblem, WakeName

log = logging.getLogger(__name__)

NO_SOUND_SECONDS = 5  # the microphone was unplugged, or the PC was asleep
TRY_AGAIN_SECONDS = 10
RECORDING_SECONDS = 2.5  # for one time saying the name
NOTE_SECONDS = 8  # long enough to read it
EDIT_SECONDS = 15  # to press Undo, or to say what should change
NO_MICROPHONE = (
    "I can't use the microphone. Check that one is connected, and that Windows"
    " Settings > Privacy & security > Microphone allows desktop apps."
)


class EarsStatus(BaseModel):
    listening: bool  # the microphone is on
    problem: str | None = None
    name: str  # what it listens for
    knows_voice: bool  # it has learned how this user says it
    recorded: int  # recordings made so far, of the ones it needs
    needed: int = RECORDINGS


class Offer(NamedTuple):
    """A task that can be changed by voice, for as long as the popup about it is showing."""

    popup_id: UUID
    task_id: UUID
    asked: bool  # "What should change?", so the answer doesn't need "Nozick, edit" again


class Ears:
    def __init__(
        self,
        store: Store,
        settings: SettingsFile,
        voice: Voice,
        gemini: Gemini,
        sound: Sound,
        popups: Popups,
        name: WakeName,
    ) -> None:
        self._store, self._settings, self._voice = store, settings, voice
        self._gemini, self._sound, self._popups = gemini, sound, popups
        self._name = name
        self._offer: Offer | None = None
        self._sentence: earshot.Sentence | None = None  # said without the wake word
        self._editing: Offer | None = None  # what the words being heard may change
        self._listening = False
        self._problem: str | None = None
        self._changed = Event()
        self._stopping = False
        settings.listeners.append(self._look_at)

    def start(self) -> None:
        Thread(target=self._run, name="ears", daemon=True).start()

    def stop(self) -> None:
        self._stopping = True
        self._changed.set()
        self._sound.listen(None)

    def status(self) -> EarsStatus:
        return EarsStatus(
            listening=self._listening,
            problem=self._problem,
            name=self._name.known.name,
            knows_voice=bool(self._name.known.personal),
            recorded=self._name.recorded,
        )

    def change_name(self, name: str) -> None:
        self._name.type(name)

    def record_name(self) -> None:
        """Record the user saying the name once. This is the only time it takes."""
        try:
            self._sound.start()
        except Exception:
            log.exception("Could not record the name")
            raise NameProblem(NO_MICROPHONE) from None
        time.sleep(RECORDING_SECONDS)
        self._name.add_recording(self._sound.stop())

    def forget_recordings(self) -> None:
        self._name.forget_recordings()

    def learn_voice(self, name: str) -> int:
        return self._name.learn_voice(name, self._voice.transcribe)

    def _look_at(self, settings: Settings) -> None:
        self._changed.set()

    def _wanted(self) -> bool:
        return self._settings.current.hands_free and not self._stopping

    def _run(self) -> None:
        while not self._stopping:
            self._changed.clear()
            if not self._wanted() or not self._voice.status().ready:
                # Looks again after a while, because the speech model may be downloading.
                self._changed.wait(2 if self._wanted() else None)
                continue
            try:
                self._listen()
            except Exception:
                log.exception("Could not listen for the wake word")
                self._listening, self._problem = False, NO_MICROPHONE
                self._changed.wait(TRY_AGAIN_SECONDS)
            finally:
                self._listening = False
                self._sound.listen(None)

    def _listen(self) -> None:
        """Listen until it is turned off, or the name changes. All of it is in this thread."""
        known = self._name.known
        wake_word = earshot.WakeWord(self._name.spellings())
        while self._wanted() and self._name.known is known:
            ears = earshot.HandsFree(wake_word, self._on_wake, self._on_command)
            pieces: SimpleQueue[np.ndarray] = SimpleQueue()
            self._sound.listen(pieces.put)
            self._listening, self._problem = True, None
            try:
                while self._wanted() and self._name.known is known:
                    sound = pieces.get(timeout=NO_SOUND_SECONDS)
                    ears.hear(sound)
                    self._hear_edit(sound, ears.background)
            except Empty:
                self._popups.clear_note()  # and turn the microphone on again

    def _open_offer(self) -> Offer | None:
        showing = [popup.id for popup in self._popups.showing()]
        return self._offer if self._offer and self._offer.popup_id in showing else None

    def _on_wake(self) -> None:
        self._sentence, self._editing = None, self._open_offer()
        self._voice.prepare()
        # It's replaced long before the minute is over.
        self._note("Listening…", "Say your task", seconds=60, listening=True)

    def _on_command(self, sound: np.ndarray | None) -> None:
        if sound is None:
            self._popups.clear_note()
            return
        self._note("Writing it down…", "", seconds=60)
        try:
            text = self._voice.transcribe(sound)
            name = self._name.known.name
            change = after_edit(text, name, awake=True) if self._editing else None
            if not text:
                self._note("I didn't catch that", "Try again a little closer to the microphone.")
            elif wants_removal(text, name, awake=True):
                self._remove(self._editing)
            elif change is None:
                self._add(text)
            else:
                self._edit(self._editing.task_id, change)
        except Exception:
            log.exception("Could not add a spoken task")
            self._note("That didn't work", "Something went wrong. Try again?")

    def _hear_edit(self, sound: np.ndarray, background: float) -> None:
        """Listen for "Nozick, edit" while there is something to change. Ignore anything else."""
        offer = self._open_offer()
        if self._sentence is None:
            if offer is None:
                return
            self._sentence, self._editing = earshot.Sentence(background), offer
        if not self._sentence.hear(sound):
            if not self._sentence.begun and offer is not self._editing:
                self._sentence = None  # the popup has gone
            return
        sentence, self._sentence = self._sentence.sound, None
        try:
            text = self._voice.transcribe(sentence)
            name, asked = self._name.known.name, self._editing.asked
            change = after_edit(text, name)
            if change is None and asked:
                change = text
            if wants_removal(text, name, awake=asked):
                self._remove(self._editing)
            elif text and change is not None:
                self._edit(self._editing.task_id, change)
        except Exception:
            log.exception("Could not change a task")
            self._note("That didn't work", "Something went wrong. Try again?")

    def _spoken(self, text: str) -> earshot.Utterance:
        return earshot.Utterance(text=text, source="voice", timestamp=datetime.now(UTC))

    def _add(self, text: str) -> None:
        try:
            result = run_command(
                self._spoken(text), self._store, self._settings.current, self._gemini
            )
        except CommandProblem as problem:
            self._note(f"“{text}”", str(problem))
            return
        self._show(result, "Added", "Undo")

    def _edit(self, task_id: UUID, change: str) -> None:
        if not change:
            example = "Like “at 6 pm”, “tomorrow” or “call it os lab”"
            self._ask("What should change?", example, task_id)
            return
        try:
            result = edit(
                task_id, self._spoken(change), self._store, self._settings.current, self._gemini
            )
        except CommandProblem as problem:
            self._ask(f"“{change}”", str(problem), task_id)
            return
        self._show(result, "Changed", "Delete")

    def _remove(self, offer: Offer | None) -> None:
        """Remove the task in the popup. Without one, the task that was added last."""
        tasks = self._store.list_tasks()
        task = next((t for t in tasks if offer and t.id == offer.task_id), None)
        if offer is None:
            task = self._store.last_added()
        if task is None:
            self._note("Nothing was removed", "That task isn't on your list any more.")
            return
        self._store.change_task(task.id, TaskChange(deleted=True), datetime.now(UTC))
        undo = pingpost.Button(label="Undo", value=f"restore:{task.id}")
        self._note(f"Removed: {task.title}", "It's off your list.", [undo], EDIT_SECONDS)

    def _show(self, result: CommandResult, what: str, button: str) -> None:
        title, *details = describe(result, what)
        name = self._name.known.name.split()[-1]
        body = " · ".join([*(details or ["No date"]), f"Say “{name}, edit” or “{name}, remove it”"])
        undo = pingpost.Button(label=button, value=f"undo:{result.task.id}")
        popup_id = self._note(title, body, [undo], EDIT_SECONDS)
        self._offer = Offer(popup_id, result.task.id, asked=False)

    def _ask(self, title: str, body: str, task_id: UUID) -> None:
        self._offer = Offer(self._note(title, body, seconds=EDIT_SECONDS), task_id, asked=True)

    def _note(
        self,
        title: str,
        body: str,
        buttons: list[pingpost.Button] | None = None,
        seconds: float = NOTE_SECONDS,
        listening: bool = False,
    ) -> UUID:
        return self._popups.note(title, body, buttons or [], seconds, listening)
