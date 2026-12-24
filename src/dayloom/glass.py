"""Clear glass, and a layer of blur on top of it that can be faded in and out.

Windows can only blur by a fixed amount. So a blur of 30 is the fully blurred picture, drawn
30% solid over the sharp one.
"""

import ctypes
import threading
from ctypes import wintypes

# Microsoft's docs list these numbers under DWMWINDOWATTRIBUTE...
CORNERS, BORDER_COLOR, CAPTION_COLOR, BACKDROP = 33, 34, 35, 38
# ...these under DWM_WINDOW_CORNER_PREFERENCE and DWM_SYSTEMBACKDROP_TYPE.
SQUARE = 1
SOLID = 1
NO_COLOR = 0xFFFFFFFE  # DWMWA_COLOR_NONE

# For DwmEnableBlurBehindWindow.
ENABLE, REGION = 1, 2
USE_HOST_BACKDROP = 17  # lets a window use the blurred picture of what is behind it
DESKTOP_INTEROP = "29E691FA-4567-4DCA-B319-D0F207EB6807"  # ICompositorDesktopInterop


this_thread = threading.local()  # remembers the queue that each thread needs only once


class BlurBehind(ctypes.Structure):
    _fields_ = [("flags", wintypes.DWORD), ("enable", wintypes.BOOL),
                ("region", wintypes.HRGN), ("maximized", wintypes.BOOL)]  # fmt: skip


class QueueOptions(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("thread", ctypes.c_int), ("apartment", ctypes.c_int)]


def set_attribute(hwnd: int, attribute: int, value: int) -> None:
    number = wintypes.DWORD(value)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        wintypes.HWND(hwnd), attribute, ctypes.byref(number), ctypes.sizeof(number)
    )


def set_clear(hwnd: int, on: bool) -> bool:
    """Let the see-through parts of a window show what is behind it. False if Windows can't.

    The Windows function has "blur" in its name, but since Windows 8 it doesn't blur. The
    region is empty because there is nothing to blur.
    """
    region = ctypes.windll.gdi32.CreateRectRgn(0, 0, -1, -1) if on else None
    change = BlurBehind(ENABLE | REGION if on else ENABLE, on, region, False)
    result = ctypes.windll.dwmapi.DwmEnableBlurBehindWindow(
        wintypes.HWND(hwnd), ctypes.byref(change)
    )
    if region:
        ctypes.windll.gdi32.DeleteObject(region)
    return result == 0


class BlurLayer:
    """The blurred picture, between the desktop and the page. Create it on the window's thread."""

    def __init__(self, hwnd: int) -> None:
        import clr  # .NET, only available once pywebview has started

        clr.AddReference("System.Numerics")
        from System import Activator, Guid, IntPtr, Type
        from System.Numerics import Vector2
        from System.Runtime.InteropServices import Marshal

        allow = wintypes.BOOL(True)
        ctypes.oledll.dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), USE_HOST_BACKDROP, ctypes.byref(allow), ctypes.sizeof(allow)
        )
        # Windows' drawing engine needs a queue on this thread for its own messages.
        if not hasattr(this_thread, "queue"):
            queue = ctypes.c_void_p()
            options = QueueOptions(ctypes.sizeof(QueueOptions), 2, 0)  # 2: use the current thread
            ctypes.oledll.CoreMessaging.CreateDispatcherQueueController(
                options, ctypes.byref(queue)
            )
            this_thread.queue = queue
        name = "Windows.UI.Composition.Compositor, Windows.UI, ContentType=WindowsRuntime"
        compositor = Activator.CreateInstance(Type.GetType(name))

        # Attach a drawing to our window. .NET has no wrapper for this one call.
        unknown = Marshal.GetIUnknownForObject(compositor)
        _, _, interop = Marshal.QueryInterface(unknown, Guid(DESKTOP_INTEROP), IntPtr.Zero)
        create_target = ctypes.WINFUNCTYPE(
            ctypes.HRESULT, wintypes.HWND, wintypes.BOOL, ctypes.POINTER(ctypes.c_void_p)
        )(3, "CreateDesktopWindowTarget")
        pointer = ctypes.c_void_p()
        on_top = False  # the page must stay in front
        create_target(ctypes.c_void_p(interop.ToInt64()), hwnd, on_top, ctypes.byref(pointer))
        self._target = Marshal.GetObjectForIUnknown(IntPtr(pointer.value))

        self._picture = compositor.CreateSpriteVisual()
        self._picture.Brush = compositor.CreateHostBackdropBrush()
        self._picture.RelativeSizeAdjustment = Vector2(1.0, 1.0)  # always fill the window
        self._target.Root = self._picture
        self._compositor = compositor

    def set_strength(self, percent: int) -> None:
        self._picture.Opacity = percent / 100

    def round_corners(self, radius: int, width: int, height: int) -> None:
        """Cut the picture to a rounded shape. All sizes are in real pixels."""
        from System.Numerics import Vector2

        shape = self._compositor.CreateRoundedRectangleGeometry()
        shape.CornerRadius = Vector2(float(radius), float(radius))
        shape.Size = Vector2(float(width), float(height))
        self._picture.Clip = self._compositor.CreateGeometricClip(shape)
