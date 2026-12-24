"""Plays a sound file with the media player that is part of Windows.

It knows MP3, WAV, M4A, FLAC and more. Python reaches it through .NET.
"""

import time
from pathlib import Path

OPENING_SECONDS = 5  # longer than Windows ever needs for a file on this PC


def _windows(name: str, part: str):
    from System import Type

    return Type.GetType(f"{name}, {part}, ContentType=WindowsRuntime")


def _call(kind, name: str, argument, argument_kind=None):
    """Call a static method of a Windows class."""
    from System import Array, Object, Type

    method = kind.GetMethod(name, Array[Type]([argument_kind or argument.GetType()]))
    return method.Invoke(None, Array[Object]([argument]))


def _find_speaker(name: str):
    """The connected speaker with this name, or None."""
    import clr

    clr.AddReference("System.Runtime.WindowsRuntime")
    from System import Array, Enum, Type, WindowsRuntimeSystemExtensions

    part = "Windows.Devices"
    devices = _windows("Windows.Devices.Enumeration.DeviceInformation", part)
    kinds = _windows("Windows.Devices.Enumeration.DeviceClass", part)
    results = _windows("Windows.Devices.Enumeration.DeviceInformationCollection", part)
    search = _call(devices, "FindAllAsync", Enum.Parse(kinds, "AudioRender"), kinds)
    # Windows searches in the background. AsTask gives us something to wait for.
    as_task = next(
        method
        for method in clr.GetClrType(WindowsRuntimeSystemExtensions).GetMethods()
        if method.Name == "AsTask"
        and len(method.GetGenericArguments()) == 1
        and len(method.GetParameters()) == 1
    )
    found = as_task.MakeGenericMethod(Array[Type]([results])).Invoke(None, [search]).Result
    return next((device for device in found if device.Name == name and device.IsEnabled), None)


class Player:
    def __init__(self) -> None:
        self._player = None

    def play(self, path: Path, speaker: str = "", muted: bool = False) -> None:
        """Start a sound, instead of any earlier one. An empty speaker means Windows' own."""
        import clr  # noqa: F401  (makes .NET's "System" importable)
        from System import Activator, Uri

        self.stop()
        player = Activator.CreateInstance(
            _windows("Windows.Media.Playback.MediaPlayer", "Windows.Media")
        )
        player.CommandManager.IsEnabled = False  # keep it out of the volume popup's controls
        player.IsMuted = muted
        device = _find_speaker(speaker) if speaker else None
        if device:
            player.AudioDevice = device
        source = _windows("Windows.Media.Core.MediaSource", "Windows.Media")
        player.Source = _call(source, "CreateFromUri", Uri(str(path)))
        player.Play()
        self._player = player

    def is_playing(self) -> bool:
        if self._player is None:
            return False
        state = str(self._player.PlaybackSession.PlaybackState)
        return state in ("Opening", "Buffering", "Playing")

    def stop(self) -> None:
        if self._player is not None:
            self._player.Dispose()
            self._player = None

    def can_play(self, path: Path) -> bool:
        """Open a file silently to see if Windows understands it."""
        try:
            self.play(path, muted=True)
            opening = False
            for _ in range(OPENING_SECONDS * 100):
                state = str(self._player.PlaybackSession.PlaybackState)
                if state in ("Playing", "Paused"):
                    return True
                if state == "None" and opening:  # it says "None" before opening a file too
                    return False
                opening = opening or state == "Opening"
                time.sleep(0.01)
            return False
        finally:
            self.stop()
