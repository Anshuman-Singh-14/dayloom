"""Prepares the window for the page's look: solid, or glass over a blurred desktop.

Windows blurs the desktop. The page adds colour and transparency on top (index.css).
Needs Windows 11 22H2 or newer.
"""

import ctypes
from ctypes import wintypes

import webview

from dayloom.frame import keep_size_when_restored, remove_title_bar
from dayloom.settings import Settings

# The same as --base and --line in frontend/src/index.css.
LIGHT = {"base": "#f6f2fc", "line": "#ded3ef"}
DARK = {"base": "#140c24", "line": "#3b2b5c"}

# Microsoft's docs list these numbers under DWMWINDOWATTRIBUTE...
BORDER_COLOR, BACKDROP = 34, 38
# ...and these under DWM_SYSTEMBACKDROP_TYPE.
SOLID, MICA, ACRYLIC = 1, 2, 3


def to_colorref(color: str) -> int:
    """Windows stores colours backwards: "#112233" becomes 0x332211."""
    return int.from_bytes(bytes.fromhex(color[1:]), "little")


class Appearance:
    def __init__(self, window: webview.Window, settings: Settings) -> None:
        self._window = window
        self._translucent = settings.translucent
        self._focused = False  # Windows tells us as soon as we get focus
        window.events.before_show += self._start

    def change(self, settings: Settings) -> None:
        if settings.translucent == self._translucent:
            return  # the sliders only affect the page
        from System import Func, Type  # .NET, only available once pywebview has started

        self._translucent = settings.translucent
        # Only the thread that made a window may change it. Invoke runs this on that thread.
        self._window.native.Invoke(Func[Type](self._paint))

    def _start(self) -> None:
        from Microsoft.Win32 import SystemEvents

        form = self._window.native
        remove_title_bar(form.Handle.ToInt64())
        keep_size_when_restored(form)
        form.webview.CoreWebView2InitializationCompleted += self._allow_dragging
        self._paint()
        form.Activated += lambda sender, event: self._set_focused(True)
        form.Deactivate += lambda sender, event: self._set_focused(False)
        # Fires when the user switches between light and dark mode.
        SystemEvents.UserPreferenceChanged += lambda sender, event: self._paint()

    def _allow_dragging(self, sender, event) -> None:
        """Let "app-region: drag" in the page move the window. Applies from the next load."""
        sender.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
        sender.CoreWebView2.Navigate(self._window.real_url)

    def _set_focused(self, focused: bool) -> None:
        self._focused = focused
        self._paint()

    def _paint(self) -> None:
        from System.Drawing import Color, ColorTranslator

        form = self._window.native
        colors = DARK if form.is_dark_theme() else LIGHT
        self._set(BORDER_COLOR, to_colorref(colors["line"]))
        if self._translucent:
            # Acrylic blurs what is behind the window, but turns flat grey without
            # focus. Mica, tinted by the wallpaper, looks better then.
            self._set(BACKDROP, ACRYLIC if self._focused else MICA)
            self._extend_frame(-1)  # let the backdrop cover the whole window
            form.BackColor = Color.Black  # Windows treats black here as see-through
            form.webview.DefaultBackgroundColor = Color.Transparent
        else:
            self._set(BACKDROP, SOLID)
            self._extend_frame(1)  # pywebview's normal value, which gives the shadow
            form.BackColor = ColorTranslator.FromHtml(colors["base"])
            form.webview.DefaultBackgroundColor = form.BackColor

    def _handle(self) -> wintypes.HWND:
        return wintypes.HWND(self._window.native.Handle.ToInt64())

    def _set(self, attribute: int, value: int) -> None:
        number = wintypes.DWORD(value)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            self._handle(), attribute, ctypes.byref(number), ctypes.sizeof(number)
        )

    def _extend_frame(self, size: int) -> None:
        margins = (ctypes.c_int * 4)(size, size, size, size)
        ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(self._handle(), margins)
