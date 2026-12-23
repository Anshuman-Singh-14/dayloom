"""Paints the Windows title bar in the page's colours, so the two look like one surface.

Needs Windows 11. Windows 10 ignores these requests and keeps its normal title bar.
"""

import ctypes
from ctypes import wintypes

import webview

# The same as --page, --text and --line in frontend/src/index.css.
LIGHT = {"caption": "#f6f5f1", "text": "#22282b", "border": "#dcdad2"}
DARK = {"caption": "#1b1d1f", "text": "#eceae4", "border": "#3a3e42"}

# Names for these numbers in Microsoft's docs: DWMWA_BORDER_COLOR and so on.
ATTRIBUTES = {"border": 34, "caption": 35, "text": 36}


def to_colorref(color: str) -> int:
    """Windows stores colours backwards: "#112233" becomes 0x332211."""
    return int.from_bytes(bytes.fromhex(color[1:]), "little")


def paint(window: webview.Window) -> None:
    colors = DARK if window.native.is_dark_theme() else LIGHT
    handle = wintypes.HWND(window.native.Handle.ToInt64())
    for part, attribute in ATTRIBUTES.items():
        value = wintypes.DWORD(to_colorref(colors[part]))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            handle, attribute, ctypes.byref(value), ctypes.sizeof(value)
        )


def match_page(window: webview.Window) -> None:
    """Paint now, and again whenever the user switches between light and dark mode."""
    from Microsoft.Win32 import SystemEvents  # .NET, only available once pywebview has started

    paint(window)
    SystemEvents.UserPreferenceChanged += lambda sender, event: paint(window)
