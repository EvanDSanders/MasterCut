"""Audio stream decoding and per-track gain envelopes. Qt-free."""

from dataclasses import dataclass, field
from typing import Callable, Optional, Sequence

import av
import numpy as np

SAMPLE_RATE: int = 44100
"""Rate every audio stream is resampled to, in Hz."""

PEAK_BINS: int = 8192
"""Maximum number of min/max bins kept for waveform drawing."""

MAX_VOLUME: float = 3.0
"""Maximum gain when a track's boost mode is enabled (300%)."""


@dataclass
class AudioStreamData:
    """One decoded audio stream.

    Attributes:
        index: Position among the file's audio streams (0-based).
        name: Stream title if the file has one, else an empty string.
        sampleRate: Sample rate of ``samples`` in Hz.
        samples: Interleaved stereo int16 samples, shape ``(n, 2)``.
        peakMin: Per-bin minimum of the mono mix, range -1..1.
        peakMax: Per-bin maximum of the mono mix, range -1..1.
    """

    index: int
    name: str
    sampleRate: int
    samples: np.ndarray
    peakMin: np.ndarray = field(default_factory=lambda: np.zeros(1, dtype=np.float32))
    peakMax: np.ndarray = field(default_factory=lambda: np.zeros(1, dtype=np.float32))

    @property
    def durationMs(self) -> int:
        """Length of the decoded audio in milliseconds."""
        return int(len(self.samples) * 1000 / self.sampleRate)


@dataclass
class TrackSettings:
    """Volume settings of one audio track.

    ``volumes`` has one more entry than ``breaksMs``: segment ``i`` runs from
    ``breaksMs[i-1]`` (or 0) to ``breaksMs[i]`` (or the end).

    Attributes:
        breaksMs: Sorted break positions in milliseconds.
        volumes: Per-segment gain, 0.0 - 3.0 (above 1.0 requires boost mode).
        muted: Mute flag, stored apart from ``volumes`` so unmuting restores them.
        boosted: Whether adjustments may exceed 100%.
    """

    breaksMs: list[int] = field(default_factory=list)
    volumes: list[float] = field(default_factory=lambda: [1.0])
    muted: bool = False
    boosted: bool = False


def gainEnvelope(breaksMs: Sequence[int], volumes: Sequence[float], startSample: int, count: int, rate: int) -> np.ndarray:
    """Build the per-sample gain for a run of samples.

    Args:
        breaksMs: Sorted break positions in milliseconds.
        volumes: Per-segment volume, one more entry than ``breaksMs``.
        startSample: Index of the first sample in the run.
        count: Number of samples.
        rate: Sample rate in Hz.

    Returns:
        A float32 array of length ``count``.
    """
    timesMs: np.ndarray = (startSample + np.arange(count, dtype=np.float64)) * 1000.0 / rate
    segments: np.ndarray = np.searchsorted(np.asarray(breaksMs, dtype=np.float64), timesMs, side="right")
    return np.asarray(volumes, dtype=np.float32)[segments]


def _peaks(samples: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Compute min/max waveform bins from stereo samples.

    Args:
        samples: Stereo int16 samples, shape ``(n, 2)``.

    Returns:
        ``(peakMin, peakMax)`` float32 arrays in -1..1.
    """
    if len(samples) == 0:
        return np.zeros(1, dtype=np.float32), np.zeros(1, dtype=np.float32)
    mono: np.ndarray = samples.astype(np.float32).mean(axis=1) / 32768.0
    bins: int = min(PEAK_BINS, len(mono))
    edges: np.ndarray = np.linspace(0, len(mono), bins, endpoint=False).astype(np.int64)
    return np.minimum.reduceat(mono, edges), np.maximum.reduceat(mono, edges)


def decodeAudioStream(
    path: str, index: int, name: str = "", isCancelled: Optional[Callable[[], bool]] = None
) -> Optional[AudioStreamData]:
    """Decode one audio stream to 44.1 kHz stereo int16.

    Args:
        path: Media file path.
        index: Position among the file's audio streams.
        name: Display name to store.
        isCancelled: Polled while decoding; return True to abort.

    Returns:
        The decoded stream, or None if cancelled.
    """
    chunks: list[np.ndarray] = []
    with av.open(path) as container:
        stream = container.streams.audio[index]
        resampler = av.AudioResampler(format="s16", layout="stereo", rate=SAMPLE_RATE)
        for packet in container.demux(stream):
            if isCancelled is not None and isCancelled():
                return None
            for frame in packet.decode():
                for out in resampler.resample(frame):
                    chunks.append(out.to_ndarray().reshape(-1, 2))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1, 2))
    samples: np.ndarray = np.concatenate(chunks) if chunks else np.zeros((0, 2), dtype=np.int16)
    peakMin, peakMax = _peaks(samples)
    return AudioStreamData(index, name, SAMPLE_RATE, samples, peakMin, peakMax)
