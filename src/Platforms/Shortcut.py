"""Register one global replay shortcut on the thread that will release it."""
import sys
import threading


class Shortcut:
    def __init__(self, label, callback):
        self.label = label
        self.key = label.split("+")[-1]
        self.callback = callback
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.error = None
        self.thread = threading.Thread(target=self.run, name="replay-shortcut", daemon=True)
        self.thread.start()
        if not self.ready.wait(4) or self.error:
            self.close()
            raise RuntimeError(self.error or "Shortcut registration timed out.")

    def close(self):
        self.stop.set()
        self.thread.join(timeout=4)

    def run(self):
        try:
            if sys.platform == "win32":
                self.windows()
            else:
                self.x11()
        except Exception as exc:
            self.error = f"{self.label} unavailable: {exc}"
        finally:
            self.ready.set()

    def windows(self):
        import ctypes
        from ctypes import wintypes
        api = ctypes.WinDLL("user32", use_last_error=True)
        key = {"S": ord("S"), "F9": 0x78, "F10": 0x79}[self.key]
        if not api.RegisterHotKey(None, 1, 0x4003, key):
            raise ctypes.WinError(ctypes.get_last_error())
        self.ready.set()
        try:
            msg = wintypes.MSG()
            while not self.stop.wait(.015):
                while api.PeekMessageW(ctypes.byref(msg), None, 0x0312, 0x0312, 1):
                    self.callback()
        finally:
            api.UnregisterHotKey(None, 1)

    def x11(self):
        from Xlib import X, XK, display
        d = display.Display()
        try:
            key = d.keysym_to_keycode(XK.string_to_keysym(self.key))
            numlock = d.keysym_to_keycode(XK.string_to_keysym("Num_Lock"))
            num_mask = next((1 << n for n, codes in enumerate(d.get_modifier_mapping()) if numlock in codes), 0)
            root = d.screen().root
            errors = []
            def on_error(err, request):
                errors.append(err)
                return True
            for extra in {0, X.LockMask, num_mask, X.LockMask | num_mask}:
                root.grab_key(key, X.ControlMask | X.Mod1Mask | extra, False, X.GrabModeAsync,
                              X.GrabModeAsync, onerror=on_error)
            d.sync()
            if errors or not key:
                raise RuntimeError("another program owns the shortcut, or the key is unavailable")
            self.ready.set()
            last_release = None
            while not self.stop.wait(.015):
                while d.pending_events():
                    event = d.next_event()
                    if event.type == X.KeyRelease:
                        last_release = event.time
                    elif event.type == X.KeyPress and event.time != last_release:
                        self.callback()
        finally:
            d.close()
