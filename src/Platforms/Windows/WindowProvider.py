"""HWND-bound Windows Graphics Capture and explicitly selected display capture."""
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from threading import Lock

from src.Platforms.Windows.Detection import WindowsDetection, _bind
from src.Recorder.WindowProvider import DisplayInfo, Frame, FrameSource, WindowProvider


@dataclass(frozen=True)
class Monitor:
    display: DisplayInfo
    left: int
    top: int


class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("rect", wintypes.RECT), ("work", wintypes.RECT),
                ("flags", wintypes.DWORD), ("device", wintypes.WCHAR * 32)]


def monitors():
    user = ctypes.WinDLL("user32", use_last_error=True)
    monitorInfo = _bind(user, "GetMonitorInfoW", wintypes.BOOL, wintypes.HANDLE, ctypes.POINTER(MonitorInfo))
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                 ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    enumerateMonitors = _bind(user, "EnumDisplayMonitors", wintypes.BOOL, wintypes.HDC,
                              ctypes.POINTER(wintypes.RECT), callback, wintypes.LPARAM)
    result = []
    @callback
    def visit(handle, _dc, _bounds, _data):
        info = MonitorInfo()
        info.size = ctypes.sizeof(info)
        if monitorInfo(handle, ctypes.byref(info)):
            r = info.rect
            result.append(Monitor(DisplayInfo(info.device, r.right - r.left, r.bottom - r.top), r.left, r.top))
        return True
    if not enumerateMonitors(None, None, visit, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    return result


def processOf(hwnd):
    api = ctypes.WinDLL("user32")
    pid = wintypes.DWORD()
    _bind(api, "GetWindowThreadProcessId", wintypes.DWORD, wintypes.HWND, ctypes.POINTER(wintypes.DWORD))(
        hwnd, ctypes.byref(pid))
    return pid.value


class WindowSource(FrameSource):
    def __init__(self, info):
        self.info = info
        self._lock = Lock()
        self._frame = None
        self._control = None
        self._closed = False

    @property
    def label(self):
        return self.info.title or self.info.executable

    def open(self):
        from windows_capture import WindowsCapture
        if not self.info.id or not self.info.pid or processOf(self.info.id) != self.info.pid:
            raise RuntimeError("The selected window closed before capture started.")
        capture = WindowsCapture(window_hwnd=self.info.id, cursor_capture=False)

        @capture.event
        def on_frame_arrived(frame, _control):
            with self._lock:
                if not self._closed:
                    self._frame = Frame(frame.width, frame.height, frame.frame_buffer.tobytes())

        @capture.event
        def on_closed():
            with self._lock:
                self._closed = True
                self._frame = None

        self._control = capture.start_free_threaded()
        if processOf(self.info.id) != self.info.pid:
            self.close()
            raise RuntimeError("The selected window changed during capture startup.")

    def grab(self):
        with self._lock:
            frame, self._frame = self._frame, None
        return frame

    def close(self):
        with self._lock:
            self._closed = True
            self._frame = None
            control, self._control = self._control, None
        if control is not None:
            control.stop()


class DisplaySource(FrameSource):
    def __init__(self, fixed=None):
        self.fixed = fixed
        self.screen = None

    @property
    def label(self):
        return self.fixed.name if self.fixed else "Display under pointer"

    def open(self):
        import mss
        self.screen = mss.mss()
        self.user = ctypes.WinDLL("user32")
        self.cursor = _bind(self.user, "GetCursorPos", wintypes.BOOL, ctypes.POINTER(wintypes.POINT))

    def grab(self):
        point = wintypes.POINT()
        if self.fixed is None and not self.cursor(ctypes.byref(point)):
            return None
        for monitor in monitors():
            display, x, y = monitor.display, monitor.left, monitor.top
            if self.fixed is not None:
                if self.fixed.name != display.name:
                    continue
            elif not (x <= point.x < x + display.width and y <= point.y < y + display.height):
                continue
            shot = self.screen.grab((x, y, x + display.width, y + display.height))
            return Frame(shot.width, shot.height, shot.bgra)
        return None

    def close(self):
        if self.screen is not None:
            self.screen.close()
            self.screen = None


class WindowsWindowProvider(WindowProvider):
    def __init__(self):
        self.discovery = WindowsDetection()

    def createWindowSource(self, window):
        return WindowSource(window)

    def createDesktopSource(self):
        return DisplaySource()

    def createDisplaySource(self, display):
        return DisplaySource(display)

    def listWindows(self):
        return list(reversed(self.discovery.listWindows()))

    def listDisplays(self):
        return [monitor.display for monitor in monitors()]
