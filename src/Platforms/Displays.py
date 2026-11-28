"""Enumerate display rectangles in capture-device pixels."""
import ctypes
from ctypes import wintypes
import sys


def displays():
    if sys.platform == "win32":
        api = ctypes.WinDLL("user32", use_last_error=True)
        items = []
        proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                  ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
        @proc
        def visit(handle, dc, ptr, data):
            r = ptr.contents
            items.append((f"Display {len(items)+1}", (r.left, r.top, r.right-r.left, r.bottom-r.top)))
            return True
        if not api.EnumDisplayMonitors(None, None, visit, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        return items
    from Xlib import display
    d = display.Display()
    try:
        if d.has_extension("RANDR"):
            monitors = d.screen().root.xrandr_get_monitors(True).monitors
            return [(d.get_atom_name(m.name), (m.x, m.y, m.width_in_pixels, m.height_in_pixels))
                    for m in monitors]
        s = d.screen()
        return [("X11 screen", (0, 0, s.width_in_pixels, s.height_in_pixels))]
    finally:
        d.close()
