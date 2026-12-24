"""Dayloom's own alarm sound: soft bells, made with maths so there is no file to ship."""

import math
import wave
from array import array
from pathlib import Path

RATE = 22_050  # samples a second
SECONDS = 4
FADE = 0.3  # seconds, so the end doesn't click
# When each bell rings, in seconds, and its pitch in hertz: E, G, B and a high E, twice.
BELLS = [(0, 659), (0.2, 784), (0.4, 988), (0.6, 1319), (1.6, 659), (1.8, 784), (2.0, 988), (2.2, 1319)]  # fmt: skip


def write_jingle(path: Path) -> None:
    sound = [0.0] * (RATE * SECONDS)
    for start, pitch in BELLS:
        first = int(start * RATE)
        for n in range(first, len(sound)):
            t = (n - first) / RATE
            angle = 2 * math.pi * pitch * t
            # A quieter tone an octave higher makes it sound like a bell. Both die away.
            sound[n] += math.exp(-3 * t) * (math.sin(angle) + 0.4 * math.sin(2 * angle))
    for n in range(int(FADE * RATE)):
        sound[-1 - n] *= n / (FADE * RATE)
    loudest = max(map(abs, sound))
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, RATE, 0, "NONE", ""))
        file.writeframes(array("h", (int(s / loudest * 20_000) for s in sound)).tobytes())
