"""Single-user recording lock and workstation lock notifications."""
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QLockFile, QObject, Slot

from src.Configuration.Config.Profile import state_dir


def instance_lock():
    root = state_dir()
    root.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(root / "recording.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        raise RuntimeError("Another MasterCut instance controls recording. Open it from the tray or quit it first.")
    return lock


class SessionLock(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.filter = None
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            from PySide6.QtWidgets import QApplication
            self.hwnd = wintypes.HWND(int(window.winId()))
            self.api = ctypes.WinDLL("wtsapi32")
            if not self.api.WTSRegisterSessionNotification(self.hwnd, 0):
                window.notice("Windows lock notifications are unavailable.")
                return
            owner = self
            class Filter(QAbstractNativeEventFilter):
                def nativeEventFilter(self, event_type, message):
                    msg = wintypes.MSG.from_address(int(message))
                    if msg.message == 0x02B1 and msg.wParam == 0x7:
                        owner.locked(True)
                    return False, 0
            self.filter = Filter()
            QApplication.instance().installNativeEventFilter(self.filter)
        elif sys.platform.startswith("linux"):
            from PySide6.QtDBus import QDBusConnection
            bus = QDBusConnection.sessionBus()
            for service, path in (("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver"),
                                  ("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver"),
                                  ("org.mate.ScreenSaver", "/org/mate/ScreenSaver")):
                bus.connect(service, path, service, "ActiveChanged", self, '1locked(bool)')

    @Slot(bool)
    def locked(self, active):
        if active:
            self.window.controller.send("lock")

    def close(self):
        if self.filter:
            from PySide6.QtWidgets import QApplication
            QApplication.instance().removeNativeEventFilter(self.filter)
            self.api.WTSUnRegisterSessionNotification(self.hwnd)
