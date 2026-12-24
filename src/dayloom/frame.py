"""Removes the Windows title bar but keeps a normal window: borders, shadow, snapping.

The page draws its own title bar instead (TitleBar.tsx), so that the glass, its tint and
its transparency cover the whole window.
"""

import ctypes
from ctypes import wintypes

import webview

user32 = ctypes.WinDLL("user32")
comctl32 = ctypes.WinDLL("comctl32")

WM_NCCALCSIZE = 0x0083
GWL_STYLE = -16
WS_SYSMENU = 0x00080000
SM_CYSIZEFRAME, SM_CXPADDEDBORDER = 33, 92
SWP_NOSIZE_NOMOVE_NOZORDER_NOACTIVATE_FRAMECHANGED = 0x0037
SWP_NOMOVE_NOZORDER_NOACTIVATE = 0x0016

MessageHandler = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    ctypes.c_size_t, ctypes.c_size_t,
)  # fmt: skip
comctl32.DefSubclassProc.argtypes = MessageHandler._argtypes_[:4]
comctl32.DefSubclassProc.restype = ctypes.c_ssize_t
comctl32.SetWindowSubclass.argtypes = [
    wintypes.HWND, MessageHandler, ctypes.c_size_t, ctypes.c_size_t,
]  # fmt: skip
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]


@MessageHandler
def _on_message(hwnd, message, wparam, lparam, _id, _data):
    """Windows asks how much of the window is border. We answer: none at the top."""
    if message != WM_NCCALCSIZE or not wparam:
        return comctl32.DefSubclassProc(hwnd, message, wparam, lparam)
    area = wintypes.RECT.from_address(lparam)
    top = area.top
    result = comctl32.DefSubclassProc(hwnd, message, wparam, lparam)
    area.top = top
    if user32.IsZoomed(hwnd):
        # A maximized window hangs over the screen edge by the width of its border.
        dpi = user32.GetDpiForWindow(hwnd)
        for part in (SM_CYSIZEFRAME, SM_CXPADDEDBORDER):
            area.top += user32.GetSystemMetricsForDpi(part, dpi)
    return result


def remove_title_bar(hwnd: int) -> None:
    comctl32.SetWindowSubclass(hwnd, _on_message, 1, 0)
    # Without this, Windows' own buttons would show through the glass.
    style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_STYLE, style & ~WS_SYSMENU)
    user32.SetWindowPos(
        wintypes.HWND(hwnd), None, 0, 0, 0, 0, SWP_NOSIZE_NOMOVE_NOZORDER_NOACTIVATE_FRAMECHANGED
    )


def keep_size_when_restored(form) -> None:
    """.NET still makes room for a title bar when a window is restored, so it would grow
    a little every time. Put back the size it had before."""
    from System import Action  # .NET, only available once pywebview has started
    from System.Windows.Forms import FormWindowState

    hwnd = wintypes.HWND(form.Handle.ToInt64())
    normal_size = (form.Width, form.Height)
    was_normal, restoring = True, False

    def finish_restore() -> None:
        nonlocal restoring
        # Snapped to half the screen? Then Windows has already chosen the size.
        if form.WindowState == FormWindowState.Normal and not user32.IsWindowArranged(hwnd):
            user32.SetWindowPos(hwnd, None, 0, 0, *normal_size, SWP_NOMOVE_NOZORDER_NOACTIVATE)
        restoring = False

    def on_resize(sender, event) -> None:
        nonlocal normal_size, was_normal, restoring
        is_normal = form.WindowState == FormWindowState.Normal
        if is_normal and not was_normal:
            restoring = True
            form.BeginInvoke(Action(finish_restore))  # after .NET has set its own size
        elif is_normal and not restoring and not user32.IsWindowArranged(hwnd):
            normal_size = (form.Width, form.Height)
        was_normal = is_normal

    form.Resize += on_resize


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
