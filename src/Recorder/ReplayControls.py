"""The terminal Enter key and the Windows global replay shortcut."""
import os
import queue
import sys
import threading


class ReplayControls:
    def __init__(self):
        self.events = queue.SimpleQueue()
        self.stop_event = threading.Event()
        self.thread = None
        self.shortcut = None
        self.console = sys.stdin is not None and sys.stdin.isatty()

    def start(self):
        if sys.platform == "win32":
            self.thread = threading.Thread(target=self._windows_hotkey)
            self.thread.start()
        else:
            from src.Platforms.Shortcut import Shortcut
            try:
                self.shortcut = Shortcut("Ctrl+Alt+S", lambda: self.events.put("save"))
                self.events.put("Global save shortcut ready: Ctrl+Alt+S.")
            except RuntimeError as exc:
                self.events.put(str(exc))

    def _windows_hotkey(self):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        wm_hotkey = 0x0312
        mod_alt_ctrl_norepeat = 0x4003
        for key, label in ((ord("S"), "S"), (0x78, "F9"), (0x79, "F10")):
            if user32.RegisterHotKey(None, 1, mod_alt_ctrl_norepeat, key):
                self.events.put(f"Global save shortcut ready: Ctrl+Alt+{label}.")
                break
            error = ctypes.get_last_error()
            if error != 1409:
                self.events.put(f"Shortcut registration failed (Windows error {error}). Press Enter to save.")
                return
        else:
            self.events.put("All three shortcuts are in use. Press Enter in this terminal to save.")
            return
        try:
            message = wintypes.MSG()
            while not self.stop_event.wait(0.015):
                while user32.PeekMessageW(ctypes.byref(message), None, wm_hotkey, wm_hotkey, 1):
                    if message.wParam == 1:
                        self.events.put("save")
        finally:
            user32.UnregisterHotKey(None, 1)

    def poll(self):
        if self.console and sys.platform == "win32":
            import msvcrt
            while msvcrt.kbhit():
                key = msvcrt.getwch()
                if key in ("\x00", "\xe0"):
                    msvcrt.getwch()
                elif key.lower() == "h":
                    self.events.put("history")
                elif key == "\r":
                    self.events.put("save")
        elif self.console:
            import select
            if select.select([sys.stdin], [], [], 0)[0]:
                data = os.read(sys.stdin.fileno(), 4096)
                if not data:
                    self.console = False
                for line in data.splitlines():
                    self.events.put("history" if line.strip().lower() == b"h" else "save")
        while True:
            try:
                yield self.events.get_nowait()
            except queue.Empty:
                return

    def close(self):
        if self.shortcut:
            self.shortcut.close()
        self.stop_event.set()
        if self.thread:
            self.thread.join()
