"""exportClip: progress, metadata, GIF output and input validation."""

from pathlib import Path

import av
import pytest

from src.Media.Audio import decodeAudioStream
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
