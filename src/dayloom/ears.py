"""Hands-free tasks: say "Hey Nozick" and then the task. Off until the user turns it on."""

import logging
from datetime import UTC, datetime
from queue import Empty, SimpleQueue
from threading import Event, Thread

import earshot
import numpy as np
import pingpost
from pydantic import BaseModel

from dayloom.commands import CommandProblem, describe, run_command
from dayloom.gemini import Gemini
from dayloom.popups import Popups
from dayloom.settings import Settings, SettingsFile
from dayloom.sound import Sound
from dayloom.store import Store
from dayloom.voice import Voice

log = logging.getLogger(__name__)

# How "Hey Nozick" can sound to the wake word model, in the pieces it knows.
SPELLINGS = [
    "▁HE Y ▁NO Z I CK",
    "▁HE Y ▁NO Z IC",
    "▁HE Y ▁NO S I CK",
    "▁HE Y ▁NO S IC",
    "▁HE Y ▁KNOW Z I CK",
]
NO_SOUND_SECONDS = 5  # the microphone was unplugged, or the PC was asleep
TRY_AGAIN_SECONDS = 10
NOTE_SECONDS = 8  # long enough to read it and press Undo
NO_MICROPHONE = (
    "I can't use the microphone. Check that one is connected, and that Windows"
    " Settings > Privacy & security > Microphone allows desktop apps."
)


class EarsStatus(BaseModel):
    listening: bool  # the microphone is on
    problem: str | None = None


class Ears:
    def __init__(
        self,
        store: Store,
        settings: SettingsFile,
        voice: Voice,
        gemini: Gemini,
        sound: Sound,
        popups: Popups,
    ) -> None:
        self._store, self._settings, self._voice = store, settings, voice
        self._gemini, self._sound, self._popups = gemini, sound, popups
        self._status = EarsStatus(listening=False)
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
        return self._status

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
                self._status = EarsStatus(listening=False)
            except Exception:
                log.exception("Could not listen for the wake word")
                self._status = EarsStatus(listening=False, problem=NO_MICROPHONE)
                self._changed.wait(TRY_AGAIN_SECONDS)
            finally:
                self._sound.listen(None)

    def _listen(self) -> None:
        """Listen until it is turned off. Everything happens in this thread."""
        wake_word = earshot.WakeWord(SPELLINGS)
        while self._wanted():
            ears = earshot.HandsFree(wake_word, self._on_wake, self._on_command)
            pieces: SimpleQueue[np.ndarray] = SimpleQueue()
            self._sound.listen(pieces.put)
            self._status = EarsStatus(listening=True)
            try:
                while self._wanted():
                    ears.hear(pieces.get(timeout=NO_SOUND_SECONDS))
            except Empty:
                self._popups.clear_note()  # and turn the microphone on again

    def _on_wake(self) -> None:
        self._voice.prepare()
        self._note("Listening…", "Say your task", seconds=60)  # it's replaced before that

    def _on_command(self, sound: np.ndarray | None) -> None:
        if sound is None:
            self._popups.clear_note()
            return
        self._note("Writing it down…", "", seconds=60)
        try:
            self._add(sound)
        except Exception:
            log.exception("Could not add a spoken task")
            self._note("That didn't work", "Something went wrong. Try again?")

    def _add(self, sound: np.ndarray) -> None:
        text = self._voice.transcribe(sound)
        if not text:
            self._note("I didn't catch that", "Try again a little closer to the microphone.")
            return
        spoken = earshot.Utterance(text=text, source="voice", timestamp=datetime.now(UTC))
        try:
            result = run_command(spoken, self._store, self._settings.current, self._gemini)
        except CommandProblem as problem:
            self._note(f"“{text}”", str(problem))
            return
        title, *details = describe(result)
        undo = pingpost.Button(label="Undo", value=f"undo:{result.task.id}")
        self._note(title, " · ".join(details) or "No date", [undo])

    def _note(
        self,
        title: str,
        body: str,
        buttons: list[pingpost.Button] | None = None,
        seconds: float = NOTE_SECONDS,
    ) -> None:
        self._popups.note(title, body, buttons or [], seconds)
