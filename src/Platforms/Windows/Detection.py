import ctypes
import ntpath
from ctypes import wintypes

from PySide6.QtCore import QTimer

from src.BackgroundDetection.Detection import Detection, WindowInfo


def _bind(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype = result
    function.argtypes = arguments
    return function


class WindowsDetection(Detection):
    """Sample the foreground window on the Qt thread."""

    def __init__(self, windows=None, parent=None):
        super().__init__(windows, parent)
        user = ctypes.WinDLL("user32")
        kernel = ctypes.WinDLL("kernel32")
        self._foreground = _bind(user, "GetForegroundWindow", wintypes.HWND)
        text_args = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
        self._title = _bind(user, "GetWindowTextW", ctypes.c_int, *text_args)
        self._class = _bind(user, "GetClassNameW", ctypes.c_int, *text_args)
        self._pid = _bind(user, "GetWindowThreadProcessId", wintypes.DWORD,
                          wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        self._openProcess = _bind(kernel, "OpenProcess", wintypes.HANDLE, wintypes.DWORD,
                           wintypes.BOOL, wintypes.DWORD)
        self._image = _bind(kernel, "QueryFullProcessImageNameW", wintypes.BOOL,
                            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                            ctypes.POINTER(wintypes.DWORD))
        self._close = _bind(kernel, "CloseHandle", wintypes.BOOL, wintypes.HANDLE)
        self._focusTimer = QTimer(self)
        self._focusTimer.setInterval(250)
        self._focusTimer.timeout.connect(self.checkFocus)

    def hook(self):
        self._focusTimer.start()

    def unhook(self):
        self._focusTimer.stop()

    def _executable(self, pid):
        process_query_limited_information = 0x1000
        handle = self._openProcess(process_query_limited_information, False, pid)
        if not handle:
            return ""
        try:
            path = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(path))
            if self._image(handle, 0, path, ctypes.byref(size)):
                return ntpath.basename(path.value)
            return ""
        finally:
            self._close(handle)

    def queryFocusedWindow(self):
        return self.windowInfo(self._foreground())

    def listWindows(self):
        """Return visible top-level windows, bottom first as required by Detection."""
        api = ctypes.WinDLL("user32", use_last_error=True)
        visible = _bind(api, "IsWindowVisible", wintypes.BOOL, wintypes.HWND)
        callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        enum = _bind(api, "EnumWindows", wintypes.BOOL, callback, wintypes.LPARAM)
        handles = []
        @callback
        def visit(hwnd, unused):
            if visible(hwnd):
                handles.append(hwnd)
            return True
        if not enum(visit, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        return [info for hwnd in reversed(handles) if (info := self.windowInfo(hwnd)) and info.title]

    def windowInfo(self, hwnd):
        if not hwnd:
            return None
        title = ctypes.create_unicode_buffer(32768)
        class_name = ctypes.create_unicode_buffer(256)
        self._title(hwnd, title, len(title))
        self._class(hwnd, class_name, len(class_name))
        pid = wintypes.DWORD()
        self._pid(hwnd, ctypes.byref(pid))
        if not pid.value:
            return None
        return WindowInfo(hwnd, title.value, class_name.value,
                          self._executable(pid.value) if pid.value else "", pid.value)
