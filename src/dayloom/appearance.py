"""Gives the main window the look from the settings: solid, or glass over the desktop.

frostpane does the work. The page adds colour on top (index.css).
"""

import webview
from frostpane.pywebview import Glass

from dayloom.settings import Settings

# The same as --base and --line in frontend/src/index.css.
LIGHT = {"base": "#f6f2fc", "line": "#ded3ef"}
DARK = {"base": "#140c24", "line": "#3b2b5c"}


class Appearance:
    def __init__(self, window: webview.Window, settings: Settings) -> None:
        self._look = (settings.translucent, settings.blur)
        self._glass = Glass(
            window,
            blur=settings.blur,
            on=settings.translucent,
            title_bar=False,  # the page draws its own (TitleBar.tsx)
            light=LIGHT["base"],
            dark=DARK["base"],
            light_border=LIGHT["line"],
            dark_border=DARK["line"],
        )

    def change(self, settings: Settings) -> None:
        look = (settings.translucent, settings.blur)
        if look == self._look:
            return  # the other settings only affect the page
        self._look = look
        if settings.translucent:
            self._glass.change(settings.blur)
        else:
            self._glass.off()
