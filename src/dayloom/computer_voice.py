"""Lets Windows' own voices say something into memory. Nothing is played."""

import numpy as np
from earshot.microphone import RATE

# Part of Windows. It is only found by its full name.
LIBRARY = "System.Speech, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35"
SPEEDS = (-3, 0, 3)  # Windows' scale goes from -10 to 10


def say(text: str, speeds: tuple[int, ...] = SPEEDS) -> list[np.ndarray]:
    """One recording for each English voice and speed. Empty if Windows has no such voice."""
    import clr

    clr.AddReference(LIBRARY)
    from System.IO import MemoryStream
    from System.Speech.AudioFormat import AudioBitsPerSample, AudioChannel, SpeechAudioFormatInfo
    from System.Speech.Synthesis import SpeechSynthesizer

    speaker = SpeechSynthesizer()
    try:
        voices = [voice.VoiceInfo for voice in speaker.GetInstalledVoices() if voice.Enabled]
        recordings = []
        for voice in voices:
            if not str(voice.Culture).startswith("en"):
                continue
            speaker.SelectVoice(voice.Name)
            for speed in speeds:
                sound = MemoryStream()
                form = SpeechAudioFormatInfo(RATE, AudioBitsPerSample.Sixteen, AudioChannel.Mono)
                speaker.SetOutputToAudioStream(sound, form)
                speaker.Rate = speed
                speaker.Speak(text)
                samples = np.frombuffer(bytes(sound.ToArray()), "<i2")
                recordings.append(samples.astype("float32") / 2**15)
        return recordings
    finally:
        speaker.Dispose()
