"""Joining chunks into a clip and naming clip folders."""

import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.Media.ClipInfo import ClipInfo, readInfo
from src.Media.Probe import probe
from src.Recorder import Clipper
from src.Recorder.Buffer import Chunk
from Tests.support.media import makeVideo

START = datetime(2026, 3, 5, 12, tzinfo=timezone.utc)


def _info(duration: float = 3.0) -> ClipInfo:
    return ClipInfo(id="ABC123", name="ClipABC123", start=START, created=START + timedelta(seconds=duration), duration_s=duration, game="Game")


def _chunks(folder: Path, count: int = 3) -> list[Chunk]:
    folder.mkdir(parents=True, exist_ok=True)
    return [Chunk(makeVideo(folder / f"buf_1_{i:06d}.mkv"), i, i + 1, 1) for i in range(count)]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Half-Life 2", "Half-Life 2"),
        ("A/B:C*?", "A_B_C"),
        ("///", "Unknown"),
        ("", "Unknown"),
        ("  .hidden. ", "hidden"),
        ("Café ★ Game", "Café _ Game"),
        ("x" * 100, "x" * 64),
        ("a" * 63 + ".b", "a" * 63),
        ("Game (2026)_v1.0", "Game (2026)_v1.0"),
    ],
)
def test_safe_name(name: str, expected: str) -> None:
    assert Clipper.safeName(name) == expected


def test_clip_path(tmp_path: Path) -> None:
    assert Clipper.clipPath(tmp_path, "A/B", _info()) == tmp_path / "A_B" / "ClipABC123.mkv"


def test_empty_chunk_list_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="No footage"):
        Clipper.assemble([], _info(), tmp_path / "x.mkv")
    assert not (tmp_path / "x.mkv").exists()


@pytest.mark.ffmpeg
def test_assemble_joins_chunks_and_stores_the_info(tmp_path: Path) -> None:
    dest = tmp_path / "Apps" / "Game" / "ClipABC123.mkv"
    assert Clipper.assemble(_chunks(tmp_path / "Buffer"), _info(), dest) == dest
    assert readInfo(dest) == _info()
    assert abs(probe(str(dest)).durationMs - 3000) <= 100
    assert probe(str(dest)).audioNames == ["Game", "Mic"]
    assert sorted(p.name for p in dest.parent.iterdir()) == ["ClipABC123.mkv"]


@pytest.mark.ffmpeg
def test_a_path_with_an_apostrophe_is_joined(tmp_path: Path) -> None:
    dest = tmp_path / "ClipABC123.mkv"
    Clipper.assemble(_chunks(tmp_path / "it's a buffer", 2), _info(2.0), dest)
    assert abs(probe(str(dest)).durationMs - 2000) <= 100


@pytest.mark.ffmpeg
def test_failure_leaves_no_partial_clip_and_removes_the_list(tmp_path: Path, monkeypatch) -> None:
    broken = tmp_path / "Buffer" / "buf_1_000000.mkv"
    broken.parent.mkdir()
    broken.write_bytes(b"not media")
    listings: list[str] = []
    real = subprocess.run

    def spy(command, *args, **kwargs):
        listings.append(command[command.index("-i") + 1])
        return real(command, *args, **kwargs)

    monkeypatch.setattr(Clipper.subprocess, "run", spy)
    dest = tmp_path / "Apps" / "ClipABC123.mkv"
    with pytest.raises(RuntimeError):
        Clipper.assemble([Chunk(broken, 0, 1, 1)], _info(), dest)
    assert not dest.exists() and not list(dest.parent.glob("*.part*"))
    assert listings and not Path(listings[0]).exists()
