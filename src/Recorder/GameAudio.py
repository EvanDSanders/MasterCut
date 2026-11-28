"""Feed one Windows process's 48 kHz stereo PCM to FFmpeg over a local pipe."""
from collections import deque
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import wave
import sys
import threading
import time

RATE = 48000
BLOCK = 4  # stereo signed 16-bit PCM


def write_pcm(sink, data):
    remaining = memoryview(data)
    while remaining:
        size = sink.write(remaining)
        if not size:
            raise OSError("Game audio pipe stopped accepting samples.")
        remaining = remaining[size:]


class BufferedPipe:
    """Keep capture reads independent of pipe and diagnostic-file writes."""

    def __init__(self, sink, source_wav):
        self.sink = sink
        self.source_wav = source_wav
        self.pending = deque()
        self.bytes_pending = 0
        self.condition = threading.Condition()
        self.closed = False
        self.error = None
        self.writer = threading.Thread(target=self._write, daemon=True)
        self.writer.start()

    def check(self):
        if self.error is not None:
            raise RuntimeError("Game audio writer failed") from self.error

    def put(self, data, source=True):
        with self.condition:
            self.check()
            if self.bytes_pending + len(data) > 2 * RATE * BLOCK:
                raise RuntimeError("FFmpeg fell more than two seconds behind game audio.")
            self.pending.append((data, source))
            self.bytes_pending += len(data)
            self.condition.notify()

    def _write(self):
        diagnostic_left = 10 * RATE * BLOCK
        try:
            while True:
                with self.condition:
                    self.condition.wait_for(lambda: self.pending or self.closed)
                    if not self.pending:
                        return
                    data, source = self.pending.popleft()
                write_pcm(self.sink, data)
                if self.source_wav and source and diagnostic_left:
                    size = min(diagnostic_left, len(data))
                    self.source_wav.writeframes(data[:size])
                    diagnostic_left -= size
                with self.condition:
                    self.bytes_pending -= len(data)
        except Exception as exc:
            with self.condition:
                self.error = exc

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify()
        self.writer.join(timeout=3)
        if self.writer.is_alive():
            raise RuntimeError("Timed out draining the game audio pipe.")
        self.check()


def stream_pcm(capture, sink, stop, source_wav=None, clock=time.monotonic):
    output = BufferedPipe(sink, source_wav)
    try:
        _read_pcm(capture, output, stop, clock)
    finally:
        output.close()


def _read_pcm(capture, output, stop, clock):
    started = last_packet = clock()
    written = 0
    filling_silence = False
    while not stop.is_set():
        output.check()
        chunk = capture.read_frame(timeout_ms=10)
        now = clock()
        if chunk:
            data = bytes(chunk)
            if len(data) % BLOCK:
                raise RuntimeError("Process audio returned an incomplete PCM frame.")
            frames = len(data) // BLOCK
            if filling_silence:
                # Close a confirmed long silent interval up to the start of
                # this packet. Preserve the packet itself sample for sample.
                missing = int((now - started) * RATE) - written - frames
                if missing > 0:
                    while missing > 0 and not stop.is_set():
                        n = min(missing, RATE // 10)
                        output.put(bytes(n * BLOCK), source=False)
                        written += n
                        missing -= n
            output.put(data)
            written += frames
            last_packet = now
            filling_silence = False
        else:
            # A single read timeout can be ordinary scheduling jitter. Only
            # synthesize silence after sustained absence of source packets.
            if now - last_packet >= 0.200:
                filling_silence = True
                due = int((now - started - 0.100) * RATE) - written
                if due > 0:
                    n = min(due, RATE // 10)
                    output.put(bytes(n * BLOCK), source=False)
                    written += n
            stop.wait(0.001)


class GameAudioPipe:
    def __init__(self, path, pid, executable, system=False):
        if sys.getwindowsversion().build < 20348:
            raise RuntimeError("Game audio requires Windows build 20348 or later.")
        import msvcrt
        try:
            import winaudio
        except ImportError as exc:
            raise RuntimeError("Install requirements-game-audio.txt in the MasterCut environment.") from exc

        self.system = system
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
                selector = {"all": True} if self.system else {"name": self.executable}
                with self.audio.Capture(**selector, sample_rate=RATE, channels=2) as capture:
                    if not self.system and int(capture.target_pid) != self.pid:
                        raise RuntimeError(f"Audio session PID {capture.target_pid} differs from game PID {self.pid}.")
                    diagnostic = os.getenv("MASTERCUT_SOURCE_WAV")
                    if diagnostic:
                        from uuid import uuid4
                        folder = Path(diagnostic)
                        folder.mkdir(parents=True, exist_ok=True)
                        with wave.open(str(folder / f"game-source-{uuid4().hex}.wav"), "wb") as wav:
                            wav.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
                            stream_pcm(capture, sink, self.stop, wav)
                    else:
                        stream_pcm(capture, sink, self.stop)
        except Exception as exc:
            if not self.stop.is_set():
                self.error = str(exc) or repr(exc)
