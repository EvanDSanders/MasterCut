"""exportClip: progress, metadata, GIF output and input validation."""

from pathlib import Path
from dataclasses import replace

import av
import numpy as np
import pytest

from src.Media.Audio import TrackSettings, decodeAudioStream
from src.Media.Export import ExportTrack, exportClip
from src.Media.Probe import probe


@pytest.fixture
def track(sample_video: Path) -> ExportTrack:
    return ExportTrack(decodeAudioStream(str(sample_video), 1, "Mic"), name="Mic")


def test_progress_is_monotonic_and_finishes_at_one(sample_video: Path, tmp_path: Path, track) -> None:
    seen: list[float] = []
    exportClip(str(sample_video), str(tmp_path / "out.mp4"), 0, 1000, [track], progress=seen.append)
    assert seen and seen[-1] == 1.0
    assert seen == sorted(seen) and all(0.0 <= value <= 1.0 for value in seen)


def test_metadata_is_written(sample_video: Path, tmp_path: Path, track) -> None:
    out = tmp_path / "tagged.mkv"
    exportClip(str(sample_video), str(out), 0, 500, [track], metadata={"MASTERCUT": "{}", "title": "Hello"})
    with av.open(str(out)) as movie:
        tags = {key.upper(): value for key, value in movie.metadata.items()}
    assert tags["MASTERCUT"] == "{}" and tags["TITLE"] == "Hello"


def test_gif_has_no_audio(sample_video: Path, tmp_path: Path, track) -> None:
    out = tmp_path / "clip.gif"
    exportClip(str(sample_video), str(out), 0, 500, [track])
    assert probe(str(out)).audioNames == []


def test_every_track_becomes_a_stream_with_its_name(sample_video: Path, tmp_path: Path) -> None:
    tracks = [ExportTrack(decodeAudioStream(str(sample_video), i, name), name=name) for i, name in enumerate(("Game", "Mic"))]
    exportClip(str(sample_video), str(tmp_path / "both.mkv"), 0, 800, tracks)
    assert probe(str(tmp_path / "both.mkv")).audioNames == ["Game", "Mic"]


def _tone_amplitude(samples: np.ndarray, rate: int, frequency: int) -> float:
    """Measure a tone away from AAC boundary padding, independent of phase."""
    mono: np.ndarray = samples[4096:-4096, 0].astype(float)
    times: np.ndarray = np.arange(len(mono)) / rate
    return float(2 * abs(np.mean(mono * np.exp(-2j * np.pi * frequency * times))))


@pytest.mark.parametrize("extension", [".mkv", ".mp4", ".mov"])
def test_mixed_export_contains_both_tones_with_boosted_gains(sample_video: Path, tmp_path: Path, extension: str) -> None:
    """Normal players hear both sources, at their edited levels, on the default stream."""
    tracks = [
        ExportTrack(decodeAudioStream(str(sample_video), 0), TrackSettings(volumes=[3.0], boosted=True), "Game"),
        ExportTrack(decodeAudioStream(str(sample_video), 1), TrackSettings(volumes=[0.5]), "Mic"),
    ]
    dest: Path = tmp_path / ("mixed" + extension)
    exportClip(str(sample_video), str(dest), 200, 800, tracks, mixAudio=True)
    assert probe(str(dest)).audioNames == ["Mix"]
    audio = decodeAudioStream(str(dest), 0)
    game = _tone_amplitude(audio.samples, audio.sampleRate, 440)
    mic = _tone_amplitude(audio.samples, audio.sampleRate, 880)
    assert mic > 1000 and game / mic == pytest.approx(6.0, rel=0.15)


def test_mixed_export_respects_muted_sources(sample_video: Path, tmp_path: Path) -> None:
    """A muted source contributes no tone to the mixed output."""
    tracks = [ExportTrack(decodeAudioStream(str(sample_video), i), name=str(i)) for i in range(2)]
    tracks[0].settings.muted = True
    dest = tmp_path / "muted.mp4"
    exportClip(str(sample_video), str(dest), 0, 1000, tracks, mixAudio=True)
    audio = decodeAudioStream(str(dest), 0)
    assert _tone_amplitude(audio.samples, audio.sampleRate, 440) < _tone_amplitude(audio.samples, audio.sampleRate, 880) / 30


def test_mixed_export_with_no_tracks_stays_silent(sample_video: Path, tmp_path: Path) -> None:
    """Mix mode never invents an audio stream when all sources are excluded."""
    dest = tmp_path / "silent-mix.mp4"
    exportClip(str(sample_video), str(dest), 0, 800, [], mixAudio=True)
    assert probe(str(dest)).audioNames == []


def test_mix_handles_short_sources_and_different_rates(sample_video: Path, tmp_path: Path) -> None:
    """The longest track survives even when the first ends early and rates differ."""
    first = decodeAudioStream(str(sample_video), 0)
    second = decodeAudioStream(str(sample_video), 1)
    short = replace(first, samples=first.samples[:first.sampleRate // 4])
    slower = replace(second, samples=second.samples[::2], sampleRate=second.sampleRate // 2)
    dest = tmp_path / "unequal.mkv"
    exportClip(str(sample_video), str(dest), 0, 1000, [ExportTrack(short), ExportTrack(slower)], mixAudio=True)
    audio = decodeAudioStream(str(dest), 0)
    assert audio.durationMs >= 980
    tail = audio.samples[audio.sampleRate // 2:]
    assert _tone_amplitude(tail, audio.sampleRate, 880) > 4000
    assert _tone_amplitude(tail, audio.sampleRate, 440) < 100


def test_no_tracks_gives_video_only(sample_video: Path, tmp_path: Path) -> None:
    exportClip(str(sample_video), str(tmp_path / "silent.mp4"), 0, 800, [])
    assert probe(str(tmp_path / "silent.mp4")).audioNames == []


@pytest.mark.parametrize(("start", "end"), [(500, 500), (800, 200)])
def test_empty_range_is_rejected(sample_video: Path, tmp_path: Path, start: int, end: int) -> None:
    with pytest.raises(ValueError, match="empty"):
        exportClip(str(sample_video), str(tmp_path / "x.mp4"), start, end, [])
    assert not (tmp_path / "x.mp4").exists()


def test_unsupported_extension_is_rejected(sample_video: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Unsupported"):
        exportClip(str(sample_video), str(tmp_path / "x.avi"), 0, 500, [])


def test_staging_folder_is_removed(sample_video: Path, tmp_path: Path, track) -> None:
    exportClip(str(sample_video), str(tmp_path / "out.mp4"), 0, 500, [track])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["out.mp4"]
