"""Speaking a task instead of typing it. Recordings stay in memory and on this PC."""

import logging
from collections.abc import Callable
from pathlib import Path
from threading import Lock, Thread, Timer

import earshot
import numpy as np
from pydantic import BaseModel

from dayloom.spoken import with_digits

KEEP_SECONDS = 5 * 60  # the model takes about 850 MB of memory, so don't keep it for ever
log = logging.getLogger(__name__)


class VoiceProblem(Exception):
    """Voice can't be used right now. The message is shown to the user."""


class VoiceStatus(BaseModel):
    ready: bool  # the speech model is on this PC
    downloading: int | None = None  # percent
    error: str | None = None


class Heard(BaseModel):
    text: str


class Voice:
    def __init__(
        self,
        folder: Path,
        microphone: earshot.Microphone | None = None,
        load: Callable[[Path], earshot.Transcriber] = earshot.Transcriber,
        is_ready: Callable[[Path], bool] = earshot.is_ready,
        download: Callable[[Path, Callable[[float], None]], None] = earshot.download,
    ) -> None:
        self._folder = folder
        self._microphone = microphone or earshot.Microphone()
        self._load, self._is_ready, self._download = load, is_ready, download
        self._transcriber: earshot.Transcriber | None = None
        self._loading = Lock()
        self._forgetting: Timer | None = None
        self._status = VoiceStatus(ready=False)

    def status(self) -> VoiceStatus:
        if self._status.downloading is None:
            self._status.ready = self._is_ready(self._folder)
        return self._status

    def start_download(self) -> None:
        with self._loading:  # two clicks must not start two downloads
            if self.status().ready or self._status.downloading is not None:
                return
            self._status = VoiceStatus(ready=False, downloading=0)
        Thread(target=self._fetch, name="voice download", daemon=True).start()

    def _fetch(self) -> None:
        def on_progress(part: float) -> None:
            self._status.downloading = int(part * 100)

        try:
            self._download(self._folder, on_progress)
            self._status = VoiceStatus(ready=True)
        except Exception:
            log.exception("Could not download the speech model")
            problem = "The download stopped. Try again, and it will continue where it left off."
            self._status = VoiceStatus(ready=False, error=problem)

    def start(self) -> None:
        """Turn the microphone on."""
        if not self.status().ready:
            raise VoiceProblem("Voice needs its speech model first.")
        try:
            self._microphone.start()
        except Exception:
            log.exception("Could not start the microphone")
            raise VoiceProblem(
                "I can't use the microphone. Check that one is connected, and that Windows"
                " Settings > Privacy & security > Microphone allows desktop apps."
            ) from None
        self.prepare()

    def prepare(self) -> None:
        """Get the model ready while the user is still speaking."""
        self._forget_later()
        Thread(target=self._get_transcriber, name="voice model", daemon=True).start()

    def stop(self) -> Heard:
        """Turn the microphone off and return what was said."""
        return Heard(text=self.transcribe(self._microphone.stop()))

    def transcribe(self, sound: np.ndarray) -> str:
        """Turn a recording into text."""
        self._forget_later()
        return with_digits(self._get_transcriber().transcribe(sound).text)

    def _forget_later(self) -> None:
        """Keep the model for a while after its last use."""
        if self._forgetting:
            self._forgetting.cancel()
        self._forgetting = Timer(KEEP_SECONDS, self._forget)
        self._forgetting.daemon = True
        self._forgetting.start()

    def _forget(self) -> None:
        with self._loading:
            self._transcriber = None

    def _get_transcriber(self) -> earshot.Transcriber:
        with self._loading:
            if self._transcriber is None:
                self._transcriber = self._load(self._folder)
            return self._transcriber
