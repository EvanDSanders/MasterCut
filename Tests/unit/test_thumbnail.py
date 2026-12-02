"""Thumbnails: blank detection, source choice and writing the JPEG."""

import subprocess
from pathlib import Path

import av
import pytest

from src.Media import Thumbnail as module
from Tests.support.media import makeVideo


@pytest.fixture(scope="module")
def black(tmp_path_factory) -> Path:
    return makeVideo(tmp_path_factory.mktemp("black") / "black.mkv", frames=3, base=0, step=0)


def test_black_first_frame_is_blank(black: Path) -> None:
    assert module.isBlank(black) is True


def test_lit_first_frame_is_not_blank(sample_video: Path) -> None:
    assert module.isBlank(sample_video) is False


def test_unreadable_file_counts_as_blank(tmp_path: Path) -> None:
    broken = tmp_path / "broken.mkv"
    broken.write_bytes(b"nope")
    assert module.isBlank(broken) is True
    assert module.isBlank(tmp_path / "missing.mkv") is True


@pytest.mark.parametrize(
    ("lit", "expected"),
    [
        ({2}, 2),
        ({3}, 3),
        ({4, 0}, 4),
        ({1}, 1),
        ({0}, 0),
        (set(), 2),
    ],
)
def test_pick_source_prefers_middle_then_later_then_earlier(monkeypatch, lit, expected) -> None:
    sources = [Path(f"{i}.mkv") for i in range(5)]
    monkeypatch.setattr(module, "isBlank", lambda path: int(path.stem) not in lit)
    assert module.pickSource(sources) == sources[expected]


def test_pick_source_of_a_single_video(monkeypatch) -> None:
    monkeypatch.setattr(module, "isBlank", lambda _path: True)
    assert module.pickSource([Path("only.mkv")]) == Path("only.mkv")


def _size(path: Path) -> tuple[int, int]:
    with av.open(str(path)) as image:
        frame = next(image.decode(video=0))
        return frame.width, frame.height


@pytest.mark.ffmpeg
def test_thumbnail_is_never_scaled_up(sample_video: Path, tmp_path: Path) -> None:
    out = tmp_path / "thumb.jpg"
    module.makeThumbnail(sample_video, out, 480)
    assert _size(out) == (64, 48)


@pytest.mark.ffmpeg
def test_thumbnail_is_scaled_down_keeping_the_aspect_ratio(sample_video: Path, tmp_path: Path) -> None:
    out = tmp_path / "thumb.jpg"
    module.makeThumbnail(sample_video, out, 24)
    assert _size(out) == (32, 24)
    assert not list(tmp_path.glob("*.part*"))


@pytest.mark.ffmpeg
def test_failed_thumbnail_raises_and_leaves_nothing(tmp_path: Path) -> None:
    out = tmp_path / "thumb.jpg"
    with pytest.raises(RuntimeError):
        module.makeThumbnail(tmp_path / "missing.mkv", out, 100)
    assert list(tmp_path.iterdir()) == []


def test_ffmpeg_that_writes_nothing_is_an_error(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(module.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""))
    with pytest.raises(RuntimeError, match="no thumbnail"):
        module.makeThumbnail(tmp_path / "in.mkv", tmp_path / "out.jpg", 100)
