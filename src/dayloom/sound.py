"""The microphone, speaker and alarm chosen in Settings. Until one is chosen, Windows decides."""

import logging
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import numpy as np
import sounddevice
from earshot import Microphone, open_microphone
from earshot.microphone import RATE
from pydantic import BaseModel

from dayloom.jingle import write_jingle
from dayloom.player import Player
from dayloom.settings import Settings, SettingsFile

# Windows offers every device through several systems. This is the modern one.
SYSTEM = "Windows WASAPI"
log = logging.getLogger(__name__)
FILE_TYPES = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".wma"}


class SoundProblem(Exception):
    """That sound can't be used. The message is shown to the user."""


class Devices(BaseModel):
    microphones: list[str]
    speakers: list[str]


class Sound:
    def __init__(
        self,
        settings: SettingsFile,
        folder: Path,
        microphone: Microphone | None = None,
        player: Player | None = None,
    ) -> None:
        self._settings = settings
        self._folder = folder  # the user's own alarm sounds
        self._player = player or Player()
        self._microphone = microphone or Microphone()
        self._recording = False
        self._lock = Lock()  # looking for new devices would cut off a recording
        self._on_sound: Callable[[np.ndarray], None] | None = None
        self._stream = None  # the microphone, while it listens for the wake word
        self._stream_device = ""
        settings.listeners.append(self._follow)

    def devices(self) -> Devices:
        with self._lock:
            self._look_again()
            try:
                return Devices(
                    microphones=self._names("max_input_channels"),
                    speakers=self._names("max_output_channels"),
                )
            finally:
                self._keep_listening()

    def listen(self, on_sound: Callable[[np.ndarray], None] | None) -> None:
        """Send every tenth of a second to on_sound, until this is called with None.

        It pauses while the user records with the microphone button.
        """
        with self._lock:
            self._on_sound = on_sound
            self._stop_listening()
            if on_sound and not self._recording:
                self._look_again()
                self._start_listening()

    def _start_listening(self) -> None:
        self._stream_device = self._settings.current.microphone
        device = self._connected(self._stream_device)
        self._stream = open_microphone(self._on_sound, device, block=RATE // 10)

    def _stop_listening(self) -> None:
        if self._stream:
            self._stream.close()
            self._stream = None

    def _keep_listening(self) -> None:
        """Turn the microphone on again after a pause."""
        if self._on_sound and not self._recording:
            try:
                self._start_listening()
            except Exception:  # Ears notices the silence, and tries again
                log.exception("Could not go on listening")

    def _follow(self, settings: Settings) -> None:
        """Change to another microphone when the user picks one."""
        with self._lock:
            if self._stream and settings.microphone != self._stream_device:
                self._look_again()
                self._keep_listening()

    # start() and stop() let Voice use this as its microphone.
    def start(self) -> None:
        with self._lock:
            self._look_again()
            try:
                chosen = self._connected(self._settings.current.microphone)
                self._microphone.start(chosen)
                self._recording = True
            except Exception:
                self._keep_listening()
                raise

    def stop(self):
        with self._lock:
            self._recording = False
            try:
                return self._microphone.stop()
            finally:
                self._keep_listening()

    def ring(self, priority: str | None = None) -> None:
        """Start the alarm on the chosen speaker. A priority can have its own sound."""
        chosen = self._settings.current
        level = chosen.find_priority(priority)
        alarm = chosen.alarm if level is None or level.alarm is None else level.alarm
        path = self._folder / alarm if alarm in self.alarms() else self._jingle()
        self._player.play(path, chosen.speaker)

    def is_ringing(self) -> bool:
        return self._player.is_playing()

    def stop_ringing(self) -> None:
        self._player.stop()

    def alarms(self) -> list[str]:
        """The sound files the user has added."""
        return sorted(file.name for file in self._folder.glob("*") if file.suffix in FILE_TYPES)

    def add_alarm(self, name: str, sound: bytes) -> str:
        """Keep a copy of a sound file, so the original may be moved or deleted."""
        chosen = Path(name)
        name = chosen.stem + chosen.suffix.lower()  # without any folder
        if chosen.suffix.lower() not in FILE_TYPES:
            raise SoundProblem("Choose a sound file, such as an MP3 or WAV.")
        self._folder.mkdir(exist_ok=True)
        # Check it somewhere else, so a bad file never replaces a good one.
        with TemporaryDirectory(dir=self._folder) as folder:
            copy = Path(folder) / name
            copy.write_bytes(sound)
            if not Player().can_play(copy):
                raise SoundProblem("Windows can't play that file. Try another one.")
            try:
                copy.replace(self._folder / name)
            except PermissionError:  # an older one with this name is ringing right now
                raise SoundProblem("That sound is in use. Try again in a moment.") from None
        return name

    def _jingle(self) -> Path:
        path = self._folder.with_name("jingle.wav")
        if not path.exists():
            write_jingle(path)
        return path

    def _look_again(self) -> None:
        """The audio library only notices plugged and unplugged devices when it restarts."""
        if not self._recording:
            self._stop_listening()
            sounddevice._terminate()
            sounddevice._initialize()

    def _names(self, channels: str) -> list[str]:
        systems = [system["name"] for system in sounddevice.query_hostapis()]
        return [
            device["name"]
            for device in sounddevice.query_devices()
            if systems[device["hostapi"]] == SYSTEM and device[channels] > 0
        ]

    def _connected(self, name: str) -> str:
        """The full name of a microphone, or of the one Windows uses if it isn't connected."""
        if name not in self._names("max_input_channels"):
            system = next(s for s in sounddevice.query_hostapis() if s["name"] == SYSTEM)
            name = sounddevice.query_devices(system["default_input_device"])["name"]
        return f"{name}, {SYSTEM}"
