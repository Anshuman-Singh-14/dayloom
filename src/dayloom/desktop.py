"""The window and its tray icon."""

import ctypes
from pathlib import Path

import pystray
import webview
from PIL import Image, ImageDraw

from dayloom import single_copy
from dayloom.appearance import Appearance
from dayloom.frame import WindowButtons
from dayloom.popups import Popups
from dayloom.settings import SettingsFile

SM_SHUTTINGDOWN = 0x2000


def windows_is_shutting_down() -> bool:
    return bool(ctypes.windll.user32.GetSystemMetrics(SM_SHUTTINGDOWN))


class TrayWindow:
    """A window that hides when closed. Only quit() really closes it."""

    def __init__(self, window: webview.Window) -> None:
        self._window = window
        self._quitting = False
        self._minimized = False
        window.events.closing += self._on_closing
        window.events.minimized += lambda: self._set_minimized(True)
        window.events.restored += lambda: self._set_minimized(False)
        window.events.maximized += lambda: self._set_minimized(False)

    def show(self) -> None:
        self._window.show()
        if self._minimized:
            self._window.restore()

    def quit(self) -> None:
        self._quitting = True
        self._window.destroy()

    def _on_closing(self) -> bool:
        """pywebview keeps the window open when this returns False."""
        # Refusing to close while Windows shuts down would hold up the shutdown.
        if self._quitting or windows_is_shutting_down():
            return True
        self._window.hide()
        return False

    def _set_minimized(self, value: bool) -> None:
        self._minimized = value


def draw_icon() -> Image.Image:
    """A sun over a horizon, drawn here so there is no image file to ship."""
    image = Image.new("RGBA", (64, 64))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, 63, 63), radius=14, fill="#2a1248")
    draw.pieslice((14, 18, 50, 54), 180, 360, fill="#ff5fa8")
    draw.rectangle((10, 40, 54, 44), fill="#b26bff")
    return image


def run_window(
    url: str,
    icon_file: Path,
    settings: SettingsFile,
    reminders: Popups,
    hidden: bool = False,
) -> None:
    """Show the tray icon, and the window unless hidden. Returns when the user picks Quit."""
    buttons = WindowButtons()
    page = webview.create_window(
        "Dayloom",
        url,
        js_api=buttons,
        width=720,
        height=560,
        min_size=(420, 320),
        text_select=True,
        hidden=hidden,
    )
    buttons._window = page
    settings.listeners.append(Appearance(page, settings.current).change)
    window = TrayWindow(page)

    def quit() -> None:
        reminders.close()  # Dayloom only ends when its last window does
        window.quit()

    def started() -> None:
        reminders.window.start(page, url)
        single_copy.when_asked_to_open(window.show)

    icon = pystray.Icon(
        "dayloom",
        draw_icon(),
        "Dayloom",
        menu=pystray.Menu(
            pystray.MenuItem("Open", lambda: window.show(), default=True),  # also a left click
            pystray.MenuItem("Quit", lambda: quit()),
        ),
    )
    icon.run_detached()
    try:
        # Blocks until the window is really closed.
        webview.start(started, icon=str(icon_file))
    finally:
        icon.stop()
