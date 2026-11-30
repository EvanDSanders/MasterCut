"""Windows global shortcuts, registered on their own message-pump thread."""
import ctypes
import queue
import sys
import threading


def parse_hotkey(text):
    parts = [p.strip().upper() for p in text.split('+')]
    if len(parts) < 2 or not all(parts):
        raise ValueError('Use a modified shortcut, such as Ctrl+Alt+S')
    modifiers = {'CTRL': 2, 'ALT': 1, 'SHIFT': 4, 'WIN': 8, 'META': 8}
    mask = 0
    for modifier in parts[:-1]:
        if modifier not in modifiers or mask & modifiers[modifier]:
            raise ValueError('Invalid or duplicate shortcut modifier')
        mask |= modifiers[modifier]
    key = parts[-1]
    if len(key) == 1 and key.isascii() and key.isalnum():
        code = ord(key)
    elif key.startswith('F') and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        code = 0x70 + int(key[1:]) - 1
    else:
        raise ValueError('Use a letter, number, or F1–F24 with Ctrl/Alt/Shift/Win')
    return mask | 0x4000, code  # MOD_NOREPEAT


class GlobalHotkey:
    def __init__(self, callback):
        self.callback = callback
        self.thread = None
        self.stop_event = threading.Event()
        self.text = None

    def bind(self, text):
        parse_hotkey(text)
        previous = self.text
        self.close()
        try:
            self._start(text)
        except Exception:
            if previous:
                self._start(previous)
            raise

    def _start(self, text):
        if sys.platform != 'win32':
            raise RuntimeError('Global shortcuts require Windows in this build')
        ready = queue.Queue()
        self.stop_event = threading.Event()
        modifiers, key = parse_hotkey(text)
        def run():
            from ctypes import wintypes as w
            user = ctypes.WinDLL('user32', use_last_error=True)
            user.RegisterHotKey.argtypes = [w.HWND, ctypes.c_int, w.UINT, w.UINT]
            user.RegisterHotKey.restype = w.BOOL
            user.UnregisterHotKey.argtypes = [w.HWND, ctypes.c_int]
            user.UnregisterHotKey.restype = w.BOOL
            user.PeekMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT]
            user.PeekMessageW.restype = w.BOOL
            if not user.RegisterHotKey(None, 1, modifiers, key):
                ready.put(RuntimeError(f'Windows could not register {text}. It may be reserved or in use.'))
                return
            ready.put(None)
            try:
                message = w.MSG()
                while not self.stop_event.wait(0.02):
                    while user.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                        if message.message == 0x0312:
                            self.callback()
            finally:
                user.UnregisterHotKey(None, 1)
        self.thread = threading.Thread(target=run, name='MasterCutHotkey', daemon=True)
        self.thread.start()
        try:
            error = ready.get(timeout=5)
        except queue.Empty:
            self.close()
            raise RuntimeError('Windows shortcut registration timed out')
        if error:
            self.close()
            raise error
        self.text = text

    def close(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=2)
        self.thread = None
        self.text = None
