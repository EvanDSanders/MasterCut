"""Gain envelopes, waveform peaks and audio decoding."""

from pathlib import Path

import numpy as np
import pytest

from src.Media import Audio as module
from src.Media.Audio import AudioStreamData, TrackSettings, _peaks, decodeAudioStream, gainEnvelope


def test_gain_envelope_switches_at_the_break() -> None:
    gain = gainEnvelope([500], [0.2, 1.0], startSample=495, count=10, rate=1000)
    assert gain.dtype == np.float32
    assert gain.tolist() == pytest.approx([0.2] * 5 + [1.0] * 5)


def test_gain_envelope_without_breaks_is_constant() -> None:
    assert gainEnvelope([], [0.5], 0, 4, 44100).tolist() == [0.5] * 4


def test_gain_envelope_with_several_breaks() -> None:
    gain = gainEnvelope([10, 20], [0.1, 0.5, 0.9], startSample=0, count=30, rate=1000)
    assert [gain[0], gain[9], gain[10], gain[19], gain[20], gain[29]] == pytest.approx([0.1, 0.1, 0.5, 0.5, 0.9, 0.9])


def test_track_settings_defaults() -> None:
    settings = TrackSettings()
    assert (settings.breaksMs, settings.volumes, settings.muted) == ([], [1.0], False)


def test_peaks_of_nothing_is_one_zero_bin() -> None:
    low, high = _peaks(np.zeros((0, 2), dtype=np.int16))
    assert low.tolist() == [0.0] and high.tolist() == [0.0]


def test_peaks_cover_the_waveform_range() -> None:
    wave = (np.sin(np.linspace(0, 40 * np.pi, 20000)) * 16384).astype(np.int16)
    low, high = _peaks(np.stack([wave, wave], axis=1))
    assert len(low) == len(high) == module.PEAK_BINS
    assert high.max() == pytest.approx(0.5, abs=0.01) and low.min() == pytest.approx(-0.5, abs=0.01)
    assert (low <= high).all()


def test_short_audio_gets_one_bin_per_sample() -> None:
    low, _high = _peaks(np.array([[100, 100], [200, 200], [300, 300]], dtype=np.int16))
    assert len(low) == 3


def test_stream_duration() -> None:
    data = AudioStreamData(0, "x", 44100, np.zeros((22050, 2), dtype=np.int16))
    assert data.durationMs == 500


def test_decode_returns_stereo_44k_with_peaks(sample_video: Path) -> None:
    data = decodeAudioStream(str(sample_video), 1, "Mic")
    assert data is not None
    assert (data.index, data.name, data.sampleRate) == (1, "Mic", module.SAMPLE_RATE)
    assert data.samples.dtype == np.int16 and data.samples.shape[1] == 2
    assert abs(data.durationMs - 1000) <= 30
    assert data.peakMax.max() > 0.1 and data.peakMin.min() < -0.1


def test_decode_can_be_cancelled(sample_video: Path) -> None:
    assert decodeAudioStream(str(sample_video), 0, "Game", lambda: True) is None


def test_decode_calls_the_cancel_callback_while_working(sample_video: Path) -> None:
    calls: list[int] = []
    decodeAudioStream(str(sample_video), 0, "Game", lambda: calls.append(1) or False)
    assert calls
