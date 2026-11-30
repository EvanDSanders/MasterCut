"""Feed one Windows process's 48 kHz stereo PCM to FFmpeg over a local pipe."""
import ctypes
from ctypes import wintypes
import os
import sys
import threading
import time

RATE = 48000
BLOCK = 4  # stereo signed 16-bit PCM


def stream_pcm(capture, sink, stop):
    started = time.monotonic()
    written = 0
    while not stop.is_set():
        chunk = capture.read_frame(timeout_ms=10)
        if chunk:
            data = bytes(chunk)
            if len(data) % BLOCK:
                raise RuntimeError("Process audio returned an incomplete PCM frame.")
            sink.write(data)
            written += len(data) // BLOCK
        else:
            # The engine can deliver no packets during silence. Leave 20 ms
            # of jitter tolerance so a late audio packet gets its original slot.
            due = int((time.monotonic() - started - 0.020) * RATE) - written
            if due > 0:
                frames = min(due, RATE // 10)
                sink.write(bytes(frames * BLOCK))
                written += frames
            stop.wait(0.001)


class GameAudioPipe:
    def __init__(self, path, pid, executable):
        if sys.getwindowsversion().build < 20348:
            raise RuntimeError("Game audio requires Windows build 20348 or later.")
        import msvcrt
        try:
            import winaudio
        except ImportError as exc:
            raise RuntimeError("Install requirements-game-audio.txt in the MasterCut environment.") from exc

        self.pid = pid
        self.executable = executable
        self.audio = winaudio
        self.stop = threading.Event()
        self.error = None
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        create = api.CreateNamedPipeW
        create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                           wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                           wintypes.DWORD, wintypes.LPVOID]
        create.restype = wintypes.HANDLE
        self.connect = api.ConnectNamedPipe
        self.connect.argtypes = [wintypes.HANDLE, wintypes.LPVOID]
        self.connect.restype = wintypes.BOOL
        # Outbound byte pipe, first instance, local clients only.
        handle = create(path, 0x00080002, 0x08, 1, 8192, 0, 0, None)
        if handle == wintypes.HANDLE(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        self.handle = handle
        fd = msvcrt.open_osfhandle(handle, os.O_BINARY | os.O_WRONLY)
        self.sink = os.fdopen(fd, "wb", buffering=0)
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        try:
            with self.sink as sink:
                if not self.connect(self.handle, None):
                    code = ctypes.get_last_error()
                    if code != 535:  # already connected
                        raise ctypes.WinError(code)
                with self.audio.Capture(name=self.executable, sample_rate=RATE, channels=2) as capture:
                    if int(capture.target_pid) != self.pid:
                        raise RuntimeError(f"Audio session PID {capture.target_pid} differs from game PID {self.pid}.")
                    stream_pcm(capture, sink, self.stop)
        except Exception as exc:
            if not self.stop.is_set():
                self.error = str(exc) or repr(exc)
