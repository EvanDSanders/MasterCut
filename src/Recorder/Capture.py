"""Capture thread: pulls frames from a source and feeds the encoder."""

import os
import sys
import threading
import time
from pathlib import Path
from typing import Optional, Protocol

import av
import numpy as np
from PySide6.QtCore import QObject, QThread, Signal

from src.Configuration.DataTypes.RecordingSettings import RecordingSettings
from src.Recorder.AudioFeeder import AudioFeeder, AudioSource
from src.Recorder.Encoder import AudioSlot, Encoder, buildCommand, canvasSize
from src.Recorder.WindowProvider import Frame, FrameSource


class AudioInput(Protocol):
    def setSource(self, source: Optional[AudioSource]) -> None: ...


class FrameComposer:
    """Fits frames of any size onto the fixed canvas and converts them to YUV 4:2:0.

    The picture keeps its aspect ratio and is centred on black. Scaling and colour
    conversion happen in one pass, which is much cheaper than scaling BGRA and
    leaves the encoder pipe with 37% of the data.
    """

    BLACK_Y: int = 16
    """Luma of black in limited range."""

    NEUTRAL: int = 128
    """Chroma of grey and black."""

    def __init__(self, width: int, height: int) -> None:
        """Create the composer.

        Args:
            width: Canvas width (even).
            height: Canvas height (even).
        """
        self._width: int = width
        self._height: int = height
        self._buffer: bytearray = bytearray(width * height * 3 // 2)
        self._lumaSize: int = width * height
        self._chromaSize: int = self._lumaSize // 4
        self._last: tuple[int, int] = (0, 0)
        self._clear()

    @property
    def frameBytes(self) -> int:
        """Size of one composed frame in bytes."""
        return len(self._buffer)

    def compose(self, frame: Frame) -> memoryview:
        """Return the canvas for ``frame``.

        The returned view is the composer's own buffer: it stays valid, unchanged, until
        the next ``compose`` call, so it may be written again to repeat a frame.

        Args:
            frame: The captured picture (BGRA).

        Returns:
            ``width * height * 3 / 2`` bytes of YUV 4:2:0 planar data.
        """
        scale: float = min(self._width / frame.width, self._height / frame.height)
        newWidth: int = max(2, int(frame.width * scale) // 2 * 2)
        newHeight: int = max(2, int(frame.height * scale) // 2 * 2)
        source: np.ndarray = np.frombuffer(frame.data, dtype=np.uint8).reshape(frame.height, frame.width, 4)
        converted = av.VideoFrame.from_ndarray(source, format="bgra").reformat(
            width=newWidth, height=newHeight, format="yuv420p", interpolation="AREA"
        )
        if self._last != (newWidth, newHeight):
            self._clear()
            self._last = (newWidth, newHeight)
        top: int = (self._height - newHeight) // 2 // 2 * 2
        left: int = (self._width - newWidth) // 2 // 2 * 2
        view: memoryview = memoryview(self._buffer)
        planes: list[tuple[int, int, int, int, int]] = [
            (0, self._width, left, top, 1),
            (self._lumaSize, self._width // 2, left // 2, top // 2, 2),
            (self._lumaSize + self._chromaSize, self._width // 2, left // 2, top // 2, 2),
        ]
        for plane, (offset, stride, x, y, shrink) in zip(converted.planes, planes):
            rows: int = newHeight // shrink
            columns: int = newWidth // shrink
            target: np.ndarray = np.frombuffer(view[offset : offset + stride * (self._height // shrink)], dtype=np.uint8)
            target = target.reshape(self._height // shrink, stride)
            data: np.ndarray = np.frombuffer(plane, dtype=np.uint8).reshape(-1, plane.line_size)
            target[y : y + rows, x : x + columns] = data[:rows, :columns]
        return view

    def _clear(self) -> None:
        """Fill the canvas with black."""
        self._buffer[: self._lumaSize] = bytes([self.BLACK_Y]) * self._lumaSize
        self._buffer[self._lumaSize :] = bytes([self.NEUTRAL]) * (2 * self._chromaSize)


class CaptureThread(QThread):
    """Runs one ffmpeg encoder and feeds it frames at the configured rate.

    When the source has no picture (window minimized) the last frame is repeated, so
    the chunks keep being cut.

    The source can be swapped while running (the encoder, canvas and chunks are
    unaffected), so following a game change does not interrupt the buffer.

    Signals:
        failed(str): Capture stopped on its own; the reason.
        sourceChanged(str): A new source was opened; its label.
        audioState(int, bool, float): Audio track index, whether a device is now connected,
            and the time (seconds since the epoch) of the change.
    """

    failed = Signal(str)
    sourceChanged = Signal(str)
    audioState = Signal(int, bool, float)

    def __init__(
        self,
        source: FrameSource,
        settings: RecordingSettings,
        audioNames: list[str],
        audioSources: list[Optional[AudioSource]],
        directory: Path,
        parent: Optional[QObject] = None,
    ) -> None:
        """Create the thread; it starts with ``start()``.

        Args:
            source: First source to capture.
            settings: Settings snapshot for this run.
            audioNames: Audio track names in track order. Fixed for this run.
            audioSources: Initial source per track, parallel to ``audioNames``; None is silence.
            directory: Buffer folder.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._settings: RecordingSettings = settings.model_copy()
        self._audioNames: list[str] = list(audioNames)
        self._audioSources: list[Optional[AudioSource]] = list(audioSources)
        self._feeders: list[AudioInput] = []
        self._directory: Path = directory
        self._lock: threading.Lock = threading.Lock()
        self._pending: Optional[FrameSource] = source
        self._stop: threading.Event = threading.Event()
        self._encoderPid: int = 0
        self._grabbed: int = 0
        self.sessionMs: int = int(time.time() * 1000)

    @property
    def encoderPid(self) -> int:
        """Process ID of ffmpeg, or 0 before it starts."""
        return self._encoderPid

    @property
    def framesGrabbed(self) -> int:
        """Number of new pictures taken from the source so far (repeated frames are not counted)."""
        return self._grabbed

    def setSource(self, source: FrameSource) -> None:
        """Switch to ``source`` at the next frame boundary.

        Args:
            source: The new source. A not yet used pending source is closed.
        """
        with self._lock:
            old, self._pending = self._pending, source
        if old is not None:
            old.close()

    def setAudioSources(self, sources: list[Optional[AudioSource]]) -> None:
        """Change what each audio track records, without restarting anything.

        Args:
            sources: One entry per track, parallel to the track names; None is silence.
                A list of a different length is ignored.
        """
        with self._lock:
            self._audioSources = list(sources)
            feeders = list(self._feeders)
        if len(sources) == len(feeders):
            for feeder, source in zip(feeders, sources):
                feeder.setSource(source)

    def stop(self) -> None:
        """Ask the thread to finish. Use ``wait()`` to block until it has."""
        self._stop.set()

    def run(self) -> None:
        """Start ffmpeg, then grab, fit and write frames until stopped."""
        self._directory.mkdir(parents=True, exist_ok=True)
        encoder = None
        source: Optional[FrameSource] = None
        readEnds: list[int] = []
        pipes: list[AudioFeeder] = []
        try:
            if sys.platform == "win32":
                from src.Platforms.Windows.BufferEncoder import BufferEncoder
                encoder = BufferEncoder(self._settings, self._audioNames, self.sessionMs, self._directory, self.audioState.emit)
                inputs = encoder.inputs
            else:
                slots: list[AudioSlot] = []
                for i, name in enumerate(self._audioNames):
                    read, write = os.pipe()
                    readEnds.append(read)
                    slots.append(AudioSlot(name, read))
                    pipes.append(AudioFeeder(write, name, lambda connected, when, i=i: self.audioState.emit(i, connected, when)))
                encoder = Encoder(buildCommand(self._settings, slots, self.sessionMs, self._directory), tuple(readEnds))
                for read in readEnds:
                    os.close(read)
                readEnds.clear()
                inputs = pipes
            with self._lock:
                self._feeders = inputs
                for feeder, audioSource in zip(inputs, self._audioSources):
                    feeder.setSource(audioSource)
            for feeder in pipes:
                feeder.start()
            self._encoderPid = encoder.pid
            composer: FrameComposer = FrameComposer(*canvasSize(self._settings))
            period: float = 1 / self._settings.fps
            due: float = time.monotonic()
            last: Optional[memoryview] = None
            while not self._stop.is_set():
                with self._lock:
                    pending, self._pending = self._pending, None
                if pending is not None:
                    if source is not None:
                        source.close()
                    source = pending
                    source.open()
                    self.sourceChanged.emit(source.label)
                if not encoder.alive:
                    self.failed.emit(encoder.errorText or "ffmpeg stopped")
                    return
                frame: Optional[Frame] = source.grab() if source is not None else None
                if frame is not None:
                    last = composer.compose(frame)
                    self._grabbed += 1
                if last is not None and not encoder.write(last):
                    self.failed.emit(encoder.errorText or "ffmpeg stopped")
                    return
                due += period
                delay: float = due - time.monotonic()
                if delay > 0:
                    self._stop.wait(delay)
                else:
                    due = time.monotonic()
        except Exception as error:  # noqa: BLE001 - reported to the service
            self.failed.emit(str(error))
        finally:
            for read in readEnds:
                os.close(read)
            if source is not None:
                source.close()
            for feeder in pipes:
                feeder.stop()
            for feeder in pipes:
                if feeder.is_alive():
                    feeder.join(2)
                else:
                    feeder.closePipe()
            if encoder is not None:
                try:
                    encoder.close()
                except Exception as exc:
                    self.failed.emit(f"Could not finish the buffer: {exc}")
            with self._lock:
                if self._pending is not None:
                    self._pending.close()
                    self._pending = None
