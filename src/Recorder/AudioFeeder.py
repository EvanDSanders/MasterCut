"""Real-time raw audio feeder for one fixed track slot. Qt-free."""

import os
import select
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

SAMPLE_RATE: int = 48000
CHANNELS: int = 2
FRAME_BYTES: int = 4
"""Bytes per stereo s16 frame."""

TICK_S: float = 0.01
CATCH_UP_FRAMES: int = SAMPLE_RATE // 50
"""Silence is written once the track is this far (20 ms) behind the clock."""

MAX_AHEAD_FRAMES: int = SAMPLE_RATE // 5
"""Reading pauses while the track is this far (200 ms) ahead of the clock."""

RETRY_S: float = 2.0
"""Wait before restarting a source program that exited."""

MAX_BEHIND_FRAMES: int = SAMPLE_RATE // 10
"""Sound still queued when the track is this far (100 ms) behind the clock is stale; it is replaced by silence."""

READ_BYTES: int = 65536

CONNECT_GRACE_S: float = 0.3
"""A source program still running this long after it started counts as connected, even if it is silent."""


@dataclass(frozen=True)
class AudioSource:
    """Where a track's sound comes from.

    Attributes:
        label: Human readable description.
        command: A program that writes raw signed 16-bit little-endian stereo at 48 kHz to stdout.
    """

    label: str
    command: tuple[str, ...]


class AudioFeeder(threading.Thread):
    """Writes a never-ending 48 kHz stereo stream to a pipe in real time.

    The stream is the sound of the current ``AudioSource``, or silence while there is
    none, it has not produced data yet or it has ended. The pipe therefore always
    carries exactly one second of audio per second, so the encoder's track never
    shifts when a device is lost or found again. Changing the source swaps the
    program without touching the pipe.
    """

    def __init__(
        self, writeFd: int, name: str = "", onState: Optional[Callable[[bool, float], None]] = None
    ) -> None:
        """Create the feeder (it starts with ``start()``).

        Args:
            writeFd: Write end of the pipe. The feeder closes it when it ends.
            name: Thread name.
            onState: Called from the feeder thread as ``(connected, time)`` whenever a
                device becomes connected or is lost; ``time`` is seconds since the epoch.
        """
        super().__init__(name=name or "AudioFeeder", daemon=True)
        self._fd: int = writeFd
        self._lock: threading.Lock = threading.Lock()
        self._wanted: Optional[AudioSource] = None
        self._stopEvent: threading.Event = threading.Event()
        self._onState: Optional[Callable[[bool, float], None]] = onState
        self._connected: bool = False
        self._closed: bool = False
        self._silence: bytes = bytes(CATCH_UP_FRAMES * 50 * FRAME_BYTES)

    def setSource(self, source: Optional[AudioSource]) -> None:
        """Choose the sound source; None means silence. Equal sources are ignored.

        Args:
            source: The new source.
        """
        with self._lock:
            self._wanted = source

    def stop(self) -> None:
        """Ask the feeder to end; it closes the pipe so the encoder sees the end of the track."""
        self._stopEvent.set()

    def run(self) -> None:
        """Feed the pipe until stopped."""
        process: Optional[subprocess.Popen[bytes]] = None
        current: Optional[AudioSource] = None
        retryAt: float = 0.0
        carry: bytes = b""
        spawnedAt: float = 0.0
        start: float = time.monotonic()
        written: int = 0
        try:
            while not self._stopEvent.is_set():
                with self._lock:
                    wanted: Optional[AudioSource] = self._wanted
                now: float = time.monotonic()
                if wanted != current or (process is None and wanted is not None and now >= retryAt):
                    self._kill(process)
                    process, carry = None, b""
                    self._setConnected(False)
                    current = wanted
                    if wanted is not None:
                        process = self._spawn(wanted)
                        spawnedAt = now
                        retryAt = now + RETRY_S
                if process is not None and process.poll() is not None and not self._drained(process):
                    self._kill(process)
                    process = None
                    self._setConnected(False)
                if process is not None and not self._connected and now - spawnedAt >= CONNECT_GRACE_S:
                    self._setConnected(True)
                expected: int = int((now - start) * SAMPLE_RATE)
                data: bytes = b""
                if process is not None and process.stdout is not None and written - expected < MAX_AHEAD_FRAMES:
                    ready, _, _ = select.select([process.stdout], [], [], 0)
                    if ready:
                        data = os.read(process.stdout.fileno(), READ_BYTES)
                        if not data:
                            self._kill(process)
                            process = None
                            self._setConnected(False)
                        else:
                            self._setConnected(True)
                if data:
                    data = carry + data
                    usable: int = len(data) // FRAME_BYTES * FRAME_BYTES
                    carry = data[usable:]
                    stale: int = min(expected - written - MAX_BEHIND_FRAMES, usable // FRAME_BYTES)
                    if stale > 0:
                        self._writeAll(self._silence[: min(stale * FRAME_BYTES, len(self._silence))])
                        written += min(stale, len(self._silence) // FRAME_BYTES)
                        data = data[stale * FRAME_BYTES :]
                        usable -= stale * FRAME_BYTES
                    if usable:
                        self._writeAll(data[:usable])
                        written += usable // FRAME_BYTES
                    continue
                deficit: int = expected - written
                if deficit >= CATCH_UP_FRAMES:
                    self._writeAll(self._silence[: min(deficit * FRAME_BYTES, len(self._silence))])
                    written += min(deficit, len(self._silence) // FRAME_BYTES)
                else:
                    self._stopEvent.wait(TICK_S)
        except OSError:
            pass
        finally:
            self._kill(process)
            self._setConnected(False)
            self.closePipe()

    @staticmethod
    def _drained(process: subprocess.Popen[bytes]) -> bool:
        """Return True if an exited process still has unread output."""
        if process.stdout is None:
            return False
        ready, _, _ = select.select([process.stdout], [], [], 0)
        return bool(ready)

    def _setConnected(self, connected: bool) -> None:
        """Record a change of connection state and report it."""
        if connected != self._connected:
            self._connected = connected
            if self._onState is not None:
                self._onState(connected, time.time())

    def closePipe(self) -> None:
        """Close the pipe's write end once. Called when the feeder ends, or for one that never started."""
        if not self._closed:
            self._closed = True
            try:
                os.close(self._fd)
            except OSError:
                pass

    def _writeAll(self, data: bytes) -> None:
        """Write all of ``data`` to the pipe, blocking while the encoder catches up."""
        view: memoryview = memoryview(data)
        while view and not self._stopEvent.is_set():
            view = view[os.write(self._fd, view):]

    @staticmethod
    def _spawn(source: AudioSource) -> Optional[subprocess.Popen[bytes]]:
        """Start the source program, or return None if it can't be started."""
        try:
            return subprocess.Popen(source.command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        except OSError:
            return None

    @staticmethod
    def _kill(process: Optional[subprocess.Popen[bytes]]) -> None:
        """Stop a source program and release its pipe."""
        if process is None:
            return
        process.kill()
        process.wait()
        if process.stdout is not None:
            process.stdout.close()
