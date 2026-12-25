"""Hands-free tasks: say "Hey Nozick" and then the task. Off until the user turns it on."""

import logging
import time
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
from dayloom.wake_name import RECORDINGS, NameProblem, WakeName

log = logging.getLogger(__name__)

NO_SOUND_SECONDS = 5  # the microphone was unplugged, or the PC was asleep
TRY_AGAIN_SECONDS = 10
RECORDING_SECONDS = 2.5  # for one time saying the name
NOTE_SECONDS = 8  # long enough to read it and press Undo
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
