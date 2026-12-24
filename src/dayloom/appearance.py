"""Prepares the window for the page's look: solid, or glass over the desktop.

Windows shows the desktop, blurred or clear. The page adds colour on top (index.css).
"""

import ctypes
import logging
from ctypes import wintypes

import webview

from dayloom.frame import keep_size_when_restored, remove_title_bar
from dayloom.glass import (
    BACKDROP,
    BORDER_COLOR,
    CAPTION_COLOR,
    NO_COLOR,
    SOLID,
    BlurLayer,
    set_attribute,
    set_clear,
)
from dayloom.settings import Settings

log = logging.getLogger(__name__)

# The same as --base and --line in frontend/src/index.css.
LIGHT = {"base": "#f6f2fc", "line": "#ded3ef"}
DARK = {"base": "#140c24", "line": "#3b2b5c"}


def to_colorref(color: str) -> int:
    """Windows stores colours backwards: "#112233" becomes 0x332211."""
    return int.from_bytes(bytes.fromhex(color[1:]), "little")


class Appearance:
    def __init__(self, window: webview.Window, settings: Settings) -> None:
        self._window = window
        self._look = (settings.translucent, settings.blur)
        self._blur_layer: BlurLayer | None = None  # made the first time it's needed
        window.events.before_show += self._start

    def change(self, settings: Settings) -> None:
        look = (settings.translucent, settings.blur)
        if look == self._look:
            return  # the other settings only affect the page
        from System import Func, Type  # .NET, only available once pywebview has started

        self._look = look
        # Only the thread that made a window may change it. Invoke runs this on that thread.
        self._window.native.Invoke(Func[Type](self._paint))

    def _start(self) -> None:
        from Microsoft.Win32 import SystemEvents

        form = self._window.native
        remove_title_bar(form.Handle.ToInt64())
        keep_size_when_restored(form)
        form.webview.CoreWebView2InitializationCompleted += self._allow_dragging
        self._paint()
        # Fires when the user switches between light and dark mode.
        SystemEvents.UserPreferenceChanged += lambda sender, event: self._paint()

    def _allow_dragging(self, sender, event) -> None:
        """Let "app-region: drag" in the page move the window. Applies from the next load."""
        sender.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
        sender.CoreWebView2.Navigate(self._window.real_url)

    def _paint(self) -> None:
        from System.Drawing import Color, ColorTranslator

        form = self._window.native
        translucent, blur = self._look
        colors = DARK if form.is_dark_theme() else LIGHT
        # Windows paints the border colour behind the whole window, so it would block the glass.
        border = NO_COLOR if translucent else to_colorref(colors["line"])
        self._set(BORDER_COLOR, border)
        # With "Show accent colour on title bars" on, Windows would paint a strip behind the glass.
        self._set(CAPTION_COLOR, NO_COLOR)
        self._set(BACKDROP, SOLID)  # none of Windows' own materials
        self._extend_frame(1)  # pywebview's normal value, which gives the shadow
        set_clear(form.Handle.ToInt64(), translucent)
        self._set_blur(blur if translucent else 0)
        if translucent:
            form.BackColor = Color.Black  # Windows treats black here as see-through
            form.webview.DefaultBackgroundColor = Color.Transparent
        else:
            form.BackColor = ColorTranslator.FromHtml(colors["base"])
            form.webview.DefaultBackgroundColor = form.BackColor

    def _set_blur(self, percent: int) -> None:
        try:
            if self._blur_layer is None and percent > 0:
                self._blur_layer = BlurLayer(self._window.native.Handle.ToInt64())
            if self._blur_layer:
                self._blur_layer.set_strength(percent)
        except Exception:  # the glass just stays clear
            log.exception("Could not blur what is behind the window")

    def _handle(self) -> wintypes.HWND:
        return wintypes.HWND(self._window.native.Handle.ToInt64())

    def _set(self, attribute: int, value: int) -> None:
        set_attribute(self._window.native.Handle.ToInt64(), attribute, value)

    def _extend_frame(self, size: int) -> None:
        margins = (ctypes.c_int * 4)(size, size, size, size)
        ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(self._handle(), margins)
