"""The name Dayloom listens for, and how it sounds when this user says it."""

import re
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path

import earshot
import numpy as np
from pydantic import BaseModel, ValidationError

from dayloom import computer_voice
from dayloom.safe_file import write_safely

NAME = "Hey Nozick"
# How it can sound to the wake word model, in the pieces it knows.
SPELLINGS = [
    "▁HE Y ▁NO Z I CK",
    "▁HE Y ▁NO Z IC",
    "▁HE Y ▁NO S I CK",
    "▁HE Y ▁NO S IC",
    "▁HE Y ▁KNOW Z I CK",
]
RECORDINGS = 5
QUIETEST = 0.01  # the loudest moment of a recording must be louder than this
# Speech without a name. What is learned must not be heard in it.
ORDINARY = (
    "He knows it already. They know that we need more time. Hey, how are you today? Say no if you"
    " do not want it. There is nothing on the table, but the music was nice. I think she will be"
    " there tomorrow at seven, and then we can go home. Have you seen the news this morning? Please"
    " close the door and turn off the light. What do you want to eat for dinner?"
)


class NameProblem(Exception):
    """The name can't be learned. The message is shown to the user."""


class Known(BaseModel):
    """What is kept in the file. The recordings themselves never are."""

    name: str = NAME
    spellings: list[str] = SPELLINGS  # for anyone's voice
    personal: list[str] = []  # learned from the user's own recordings


class WakeName:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._recordings: list[np.ndarray] = []
        try:
            self.known = Known.model_validate_json(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, UnicodeDecodeError, ValidationError):
            self.known = Known()

    @property
    def recorded(self) -> int:
        return len(self._recordings)

    def spellings(self) -> list[str]:
        return _without_cut_short(self.known.spellings + self.known.personal)

    def forget_recordings(self) -> None:
        self._recordings = []

    def add_recording(self, sound: np.ndarray) -> None:
        if not len(sound) or np.abs(sound).max() < QUIETEST:
            raise NameProblem("I didn't hear anything. Try again a little closer.")
        self._recordings.append(sound)

    def type(self, name: str) -> None:
        """Change the name. Windows' own voices say it, to learn how it sounds."""
        name = _tidy(name)
        self._save(Known(name=name, spellings=self._general(name)))

    def learn_voice(self, name: str, write_down: Callable[[np.ndarray], str]) -> int:
        """Learn from the recordings. Returns how many of them it now recognises.

        Without a name, it's what write_down hears most often.
        """
        recordings = self._recordings
        self.forget_recordings()  # if it fails, the user starts over
        if not name.strip():
            texts = Counter(write_down(sound).strip(" .,!?") for sound in recordings)
            name = texts.most_common(1)[0][0] if texts else ""
            if len(name.split()) == 1:  # one word is probably misheard, and is said too often
                raise NameProblem(ONE_WORD.format(name))
        name = _tidy(name)
        with ThreadPoolExecutor() as pool:  # both take a while
            learning = pool.submit(earshot.learn, recordings, len(name.split()), _ordinary())
            general = pool.submit(self._general, name)
            personal = learning.result()
            try:
                general = general.result()
            except NameProblem:  # the recordings are enough
                general = []
        if general:
            personal = [spelling for spelling in personal if _is_like(spelling, general)]
        if not personal and not general:
            raise NameProblem(TOO_SHORT)
        known = Known(name=name, spellings=general, personal=personal)
        wake_word = earshot.WakeWord(_without_cut_short(known.spellings + known.personal))
        recognised = sum(wake_word.is_in(sound) for sound in recordings)
        if not recognised:
            raise NameProblem(UNCLEAR)
        self._save(known)
        return recognised

    def _general(self, name: str) -> list[str]:
        if name.lower() == self.known.name.lower():
            return self.known.spellings
        if name.lower() == NAME.lower():
            return SPELLINGS
        spellings = earshot.learn(computer_voice.say(name), len(name.split()), _ordinary())
        if not spellings:
            raise NameProblem(TOO_SHORT)
        return spellings

    def _save(self, known: Known) -> None:
        write_safely(self._path, known.model_dump_json().encode())
        self.known = known


UNCLEAR = "I couldn't make out the name. Record it again, closer to the microphone."
TOO_SHORT = "That name is too short or too common. Try two words, like “Hey Max”."
ONE_WORD = "I only heard “{}”. Choose Change again, type the name, and then record it."


def _without_cut_short(spellings: list[str]) -> list[str]:
    """Leaves out "he music" if there is "hey music". "Can you hear the music" has the short one in
    it, and woke Dayloom up in every voice that was tried. The long one is enough."""
    spellings = list(dict.fromkeys(spellings))
    short = {"▁HE ▁" + s.removeprefix("▁HE Y ▁") for s in spellings if s.startswith("▁HE Y ▁")}
    return [spelling for spelling in spellings if spelling not in short]


def _is_like(spelling: str, others: list[str]) -> bool:
    """Whether it has at least half of its letters in common with one of the others. In a noisy
    recording, the model can hear something else entirely, like "fingers of"."""

    def letters(text: str) -> str:
        return text.replace(" ", "").replace("▁", "")

    return any(
        SequenceMatcher(None, letters(spelling), letters(other)).ratio() >= 0.5 for other in others
    )


def _tidy(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip(" .,!?")
    if not re.search(r"[A-Za-z]{2}", name) or len(name) > 40:
        raise NameProblem("Type a name in English letters, like “Hey Max”.")
    return name


def _ordinary() -> np.ndarray | None:
    readings = computer_voice.say(ORDINARY, speeds=(0,))
    return readings[0] if readings else None
