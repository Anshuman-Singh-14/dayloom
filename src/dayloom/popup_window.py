"""The small window in the bottom right corner that shows reminders (Popup.tsx).

The window itself is a see-through rectangle. The page draws the rounded shape, and the blur
behind it is cut to the same shape.
"""

import ctypes
import logging
from ctypes import wintypes
from threading import Event, Lock

import webview

from dayloom import glass
from dayloom.settings import Settings, SettingsFile

log = logging.getLogger(__name__)

# For one popup, before screen scaling. The same as in ".popups" in frontend/src/index.css.
WIDTH, HEIGHT, RADIUS = 480, 204, 40
MOST, MARGIN = 3, 16  # how many are visible at once, and the space beside them
STARTING_SECONDS = 30
LOADING_SECONDS = 5

GWL_EXSTYLE = -20
# Not in the taskbar or Alt+Tab, and never takes the keyboard from the app in use.
WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80, 0x08000000
SPI_GETWORKAREA = 0x30
HWND_TOPMOST, SWP_NOACTIVATE = -1, 0x10

user32 = ctypes.WinDLL("user32")


class PopupWindow:
    def __init__(self, settings: SettingsFile) -> None:
        self._settings = settings
        self._blur_layer: glass.BlurLayer | None = None
        self._main: webview.Window | None = None
        self._window: webview.Window | None = None
        self._url = ""
        self._ready = Event()
        self._lock = Lock()

    def start(self, main: webview.Window, url: str) -> None:
        """The main window has to be made first, so wait for it."""
        main.events.before_show.wait()
        self._main, self._url = main, f"{url}/?popup"
        self._ready.set()

    def show(self, popups: int) -> None:
        # A missed reminder can be found while Dayloom is still starting.
        if not self._ready.wait(STARTING_SECONDS):
            raise RuntimeError("Dayloom's window did not open")
        with self._lock:
            in_use = user32.GetForegroundWindow()
            is_new = self._window is None
            if is_new:
                self._window = self._create()
            self._place(min(popups, MOST))
            if is_new:
                self._window.events.loaded.wait(LOADING_SECONDS)  # so it doesn't open empty
                self._reveal()
            if in_use and user32.GetForegroundWindow() != in_use:
                user32.SetForegroundWindow(wintypes.HWND(in_use))  # let the user keep typing

    def close(self) -> None:
        with self._lock:
            if self._window:
                self._window.destroy()
                self._window = self._blur_layer = None

    def change(self, settings: Settings) -> None:
        """Follow the blur slider while a popup is open."""
        with self._lock:
            if self._window:
                self._on_its_thread(self._make_glass)

    def _create(self) -> webview.Window:
        window = webview.create_window(
            "Dayloom reminder",
            self._url,
            width=WIDTH,
            height=HEIGHT,
            hidden=True,  # until it is in its place
            frameless=True,
            easy_drag=False,
            resizable=False,
            focus=False,
            on_top=True,
            shadow=False,  # Windows would draw it around the rectangle
        )
        window.events.before_show.wait(STARTING_SECONDS)
        hwnd = window.native.Handle.ToInt64()
        style = user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
        user32.SetWindowLongW(
            wintypes.HWND(hwnd), GWL_EXSTYLE, style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        )
        glass.set_attribute(hwnd, glass.CORNERS, glass.SQUARE)  # Windows' own rounding is too small
        # Windows would paint these behind the whole window, so they would fill the corners.
        glass.set_attribute(hwnd, glass.BORDER_COLOR, glass.NO_COLOR)
        glass.set_attribute(hwnd, glass.CAPTION_COLOR, glass.NO_COLOR)
        glass.set_attribute(hwnd, glass.BACKDROP, glass.SOLID)  # none of Windows' own materials
        return window

    def _on_its_thread(self, action) -> None:
        """Only the thread that made a window may change it."""
        from System import Action  # .NET, only available once pywebview has started

        self._window.native.Invoke(Action(action))

    def _reveal(self) -> None:
        # pywebview's own show() would also take the keyboard from the app in use.
        self._on_its_thread(self._window.native.Show)

    def _make_glass(self) -> None:
        """See-through, with the same blur as the main window."""
        from System.Drawing import Color

        form, chosen = self._window.native, self._settings.current
        hwnd = form.Handle.ToInt64()
        glass.set_clear(hwnd, True)
        form.BackColor = Color.Black  # Windows treats black here as see-through
        form.webview.DefaultBackgroundColor = Color.Transparent
        try:
            blur = chosen.blur if chosen.translucent else 0
            if self._blur_layer is None and blur > 0:
                self._blur_layer = glass.BlurLayer(hwnd)
            if self._blur_layer:
                self._blur_layer.set_strength(blur)
                size, radius = form.ClientSize, round(RADIUS * self._scale())
                self._blur_layer.round_corners(radius, size.Width, size.Height)
        except Exception:  # the glass just stays clear
            log.exception("Could not blur what is behind the popup")

    def _scale(self) -> float:
        return user32.GetDpiForWindow(wintypes.HWND(self._window.native.Handle.ToInt64())) / 96

    def _place(self, popups: int) -> None:
        """Bottom right, above the taskbar."""
        hwnd = wintypes.HWND(self._window.native.Handle.ToInt64())
        area = wintypes.RECT()
        user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(area), 0)
        scale = self._scale()
        width, height, margin = (int(n * scale) for n in (WIDTH, HEIGHT * popups, MARGIN))
        left, top = area.right - width - margin, area.bottom - height - margin
        user32.SetWindowPos(
            hwnd, wintypes.HWND(HWND_TOPMOST), left, top, width, height, SWP_NOACTIVATE
        )
        self._on_its_thread(self._make_glass)  # the blur has to match the new size
