"""The buttons in the page's own title bar (TitleBar.tsx), and the folder chooser."""

import ctypes
from ctypes import wintypes

import webview

user32 = ctypes.WinDLL("user32")


class WindowButtons:
    """The page calls these as window.pywebview.api.minimize() and so on."""

    def __init__(self) -> None:
        self._window: webview.Window | None = None  # set once the window exists

    def minimize(self) -> None:
        self._window.minimize()

    def toggle_maximize(self) -> None:
        if user32.IsZoomed(wintypes.HWND(self._window.native.Handle.ToInt64())):
            self._window.restore()
        else:
            self._window.maximize()

    def close(self) -> None:
        self._window.hide()  # to the tray, like closing any other way

    def choose_folder(self) -> str | None:
        """Ask the user for a folder. None if they cancel."""
        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return chosen[0] if chosen else None
