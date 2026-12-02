"""Live mix of the editor's audio tracks, played through QAudioSink."""

import threading
from typing import Optional

import numpy as np
from PySide6.QtCore import QIODevice, QObject
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices, QtAudio

from src.Media.Audio import SAMPLE_RATE, gainEnvelope
from src.UI.Editor.AudioTrack import AudioTrack

BYTES_PER_FRAME: int = 4
"""Stereo int16."""

LEAD_MS: int = 80
"""Audio is read this far ahead of the video position to cover the sink buffer."""

DRIFT_MS: int = 150
"""Resync when audio and video differ by more than this."""


class MixerDevice(QIODevice):
    """Pull-mode source that mixes tracks at a cursor, applying volume and mute."""

    def __init__(self, parent: Optional[QObject] = None) -> None:
        """Create the device.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._tracks: list[AudioTrack] = []
        self._cursor: int = 0
        self._lock = threading.Lock()

    def setTracks(self, tracks: list[AudioTrack]) -> None:
        """Set the tracks to mix.

        Args:
            tracks: Tracks; ones without data are skipped.
        """
        with self._lock:
            self._tracks = list(tracks)

    @property
    def cursor(self) -> int:
        """Next sample index to be mixed."""
        return self._cursor

    def setCursor(self, sample: int) -> None:
        """Move the read cursor.

        Args:
            sample: Sample index.
        """
        with self._lock:
            self._cursor = max(0, sample)

    def isSequential(self) -> bool:
        """Report a stream device."""
        return True

    def bytesAvailable(self) -> int:
        """Report plenty of data; the mix is generated on demand."""
        return 1 << 16

    def writeData(self, data: bytes, length: int = 0) -> int:
        """Reject writes.

        Args:
            data: Ignored.
            length: Ignored.

        Returns:
            Always 0.
        """
        return 0

    def readData(self, maxlen: int) -> bytes:
        """Mix the next block.

        Args:
            maxlen: Maximum bytes to produce.

        Returns:
            Stereo int16 bytes; silence where no track has audio.
        """
        return self.mix(maxlen // BYTES_PER_FRAME)

    def mix(self, frames: int) -> bytes:
        """Mix ``frames`` samples at the cursor and advance it.

        Args:
            frames: Number of stereo frames.

        Returns:
            Stereo int16 bytes.
        """
        with self._lock:
            tracks: list[AudioTrack] = list(self._tracks)
            start: int = self._cursor
            self._cursor += frames
        acc: np.ndarray = np.zeros((frames, 2), dtype=np.float32)
        for track in tracks:
            data = track.data
            if data is None:
                continue
            settings = track.snapshot()
            if settings.muted:
                continue
            chunk: np.ndarray = data.samples[start : start + frames]
            if len(chunk) == 0:
                continue
            gain: np.ndarray = gainEnvelope(settings.breaksMs, settings.volumes, start, len(chunk), data.sampleRate)
            acc[: len(chunk)] += chunk.astype(np.float32) * gain[:, None]
        return np.clip(acc, -32768, 32767).astype(np.int16).tobytes()


class AudioMixer(QObject):
    """Plays the mix of all tracks in step with the video position."""

    def __init__(self, parent: Optional[QObject] = None) -> None:
        """Create the mixer; stays silent if no output device exists.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._device = MixerDevice(self)
        self._device.open(QIODevice.OpenModeFlag.ReadOnly)
        self._sink: Optional[QAudioSink] = None
        output = QMediaDevices.defaultAudioOutput()
        if not output.isNull():
            fmt = QAudioFormat()
            fmt.setSampleRate(SAMPLE_RATE)
            fmt.setChannelCount(2)
            fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            self._sink = QAudioSink(output, fmt, self)
            self._sink.setBufferSize(SAMPLE_RATE * LEAD_MS // 1000 * BYTES_PER_FRAME)

    def setTracks(self, tracks: list[AudioTrack]) -> None:
        """Set the tracks to mix.

        Args:
            tracks: Audio tracks.
        """
        self._device.setTracks(tracks)

    def _expected(self, positionMs: int) -> int:
        """Sample index the cursor should have for a video position.

        Args:
            positionMs: Video position in ms.

        Returns:
            Sample index.
        """
        return int((positionMs + LEAD_MS) * SAMPLE_RATE / 1000)

    def play(self, positionMs: int) -> None:
        """Start or resume audio at a video position.

        Args:
            positionMs: Video position in ms.
        """
        self._device.setCursor(self._expected(positionMs))
        if self._sink is None:
            return
        if self._sink.state() == QtAudio.State.SuspendedState:
            self._sink.resume()
        elif self._sink.state() in (QtAudio.State.StoppedState, QtAudio.State.IdleState):
            self._sink.start(self._device)

    def pause(self) -> None:
        """Pause audio."""
        if self._sink is not None and self._sink.state() == QtAudio.State.ActiveState:
            self._sink.suspend()

    def sync(self, positionMs: int, force: bool = False) -> None:
        """Realign the mix to the video if they drifted apart.

        Args:
            positionMs: Video position in ms.
            force: Realign even when within tolerance.
        """
        expected: int = self._expected(positionMs)
        if force or abs(self._device.cursor - expected) > DRIFT_MS * SAMPLE_RATE // 1000:
            self._device.setCursor(expected)
