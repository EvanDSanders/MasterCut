"""The SQLite clip index."""

import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.Media.ClipInfo import AppSpan, ClipInfo, writeInfo
from src.Storage import ClipRepository as module
from src.Storage.ClipRepository import ClipRepository


@pytest.fixture
def repo(tmp_path: Path) -> ClipRepository:
    return ClipRepository(tmp_path / "state" / "clips.sqlite3")


def _file(tmp_path: Path, name: str) -> Path:
    path = tmp_path / name
    path.write_bytes(b"x")
    return path


def _created(day: int, hour: int = 12) -> str:
    return datetime(2026, 3, day, hour, tzinfo=timezone.utc).isoformat()


def test_creates_folder_and_schema_idempotently(tmp_path: Path) -> None:
    ClipRepository(tmp_path / "a" / "b" / "clips.sqlite3")
    again = ClipRepository(tmp_path / "a" / "b" / "clips.sqlite3")
    assert again.list() == []


def test_add_and_list(repo: ClipRepository, tmp_path: Path) -> None:
    path = _file(tmp_path, "one.mkv")
    clip = repo.add(path, 5.0, [("A", 0, 2000), ("B", 2000, 5000)], _created(5), "First")
    (row,) = repo.list()
    assert row["id"] == clip and row["name"] == "First" and row["duration"] == 5.0
    assert row["path"] == str(path.resolve())
    assert set(row["apps"].split(",")) == {"A", "B"}


def test_adding_the_same_path_updates_the_row_and_replaces_spans(repo: ClipRepository, tmp_path: Path) -> None:
    path = _file(tmp_path, "one.mkv")
    first = repo.add(path, 5.0, [("A", 0, 5000)], _created(5), "Old")
    second = repo.add(path, 6.0, [("B", 0, 6000)], _created(5), "New")
    assert first == second
    (row,) = repo.list()
    assert (row["name"], row["duration"], row["apps"]) == ("New", 6.0, "B")
    assert repo.apps() == ["B"]


def test_add_without_spans_keeps_existing_ones(repo: ClipRepository, tmp_path: Path) -> None:
    path = _file(tmp_path, "one.mkv")
    repo.add(path, 5.0, [("A", 0, 5000)], _created(5))
    repo.add(path, 7.0)
    assert repo.apps() == ["A"] and repo.list()[0]["duration"] == 7.0


def test_name_defaults_to_the_file_stem_and_created_to_mtime(repo: ClipRepository, tmp_path: Path) -> None:
    path = _file(tmp_path, "My Clip.mkv")
    repo.add(path, 1.0)
    (row,) = repo.list()
    assert row["name"] == "My Clip"
    assert abs(datetime.fromisoformat(row["created"]).timestamp() - path.stat().st_mtime) < 1


def test_invalid_input_is_rejected(repo: ClipRepository, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="playable"):
        repo.add(_file(tmp_path, "zero.mkv"), 0)
    with pytest.raises(FileNotFoundError):
        repo.add(tmp_path / "missing.mkv", 1.0)


def test_apps_are_distinct_and_sorted_ignoring_case(repo: ClipRepository, tmp_path: Path) -> None:
    repo.add(_file(tmp_path, "1.mkv"), 1, [("beta", 0, 1000)], _created(1))
    repo.add(_file(tmp_path, "2.mkv"), 1, [("Alpha", 0, 1000), ("beta", 1000, 2000)], _created(2))
    assert repo.apps() == ["Alpha", "beta"]


def test_filter_by_app_and_day_and_order(repo: ClipRepository, tmp_path: Path) -> None:
    repo.add(_file(tmp_path, "a.mkv"), 1, [("A", 0, 1000)], _created(4), "a")
    repo.add(_file(tmp_path, "b.mkv"), 1, [("B", 0, 1000)], _created(5), "b")
    repo.add(_file(tmp_path, "c.mkv"), 1, [("A", 0, 1000), ("B", 1000, 2000)], _created(6), "c")
    assert [r["name"] for r in repo.list()] == ["c", "b", "a"]
    assert [r["name"] for r in repo.list(newest=False)] == ["a", "b", "c"]
    assert [r["name"] for r in repo.list(app="A")] == ["c", "a"]
    assert [r["name"] for r in repo.list(app="B", newest=False)] == ["b", "c"]
    assert [r["name"] for r in repo.list(day="2026-03-05")] == ["b"]
    assert repo.list(app="A", day="2026-03-05") == []
    assert repo.list(app="Nobody") == []


def test_deleting_a_clip_removes_its_spans(repo: ClipRepository, tmp_path: Path) -> None:
    clip = repo.add(_file(tmp_path, "a.mkv"), 1, [("A", 0, 1000)], _created(4))
    with repo.connection() as db:
        db.execute("DELETE FROM clips WHERE id=?", (clip,))
    assert repo.apps() == []


def test_index_of_a_file_without_metadata(repo: ClipRepository, sample_video: Path, tmp_path: Path) -> None:
    clip = tmp_path / "Imported.mkv"
    clip.write_bytes(sample_video.read_bytes())
    repo.index(clip)
    (row,) = repo.list()
    assert row["name"] == "Imported" and row["apps"] is None
    assert abs(row["duration"] - 1.0) < 0.05
    assert repo.apps() == []


@pytest.mark.ffmpeg
def test_index_uses_the_clip_metadata(repo: ClipRepository, sample_video: Path, tmp_path: Path) -> None:
    clip = tmp_path / "ClipAAA111.mkv"
    clip.write_bytes(sample_video.read_bytes())
    start = datetime(2026, 3, 5, 12, tzinfo=timezone.utc)
    info = ClipInfo(
        id="AAA111", name="Two Games", start=start, created=start + timedelta(seconds=1), duration_s=1.0, game="B",
        spans=[AppSpan(game="A", start_s=0, end_s=0.4), AppSpan(game="B", start_s=0.4, end_s=1.0), AppSpan(game="Z", start_s=1, end_s=1)],
    )
    writeInfo(clip, info)
    repo.index(clip)
    (row,) = repo.list()
    assert row["name"] == "Two Games" and row["created"] == info.created.isoformat()
    assert repo.apps() == ["A", "B"]
    with repo.connection() as db:
        spans = [tuple(r) for r in db.execute("SELECT app, start_ms, end_ms FROM spans ORDER BY start_ms")]
    assert spans == [("A", 0, 400), ("B", 400, 1000)]


@pytest.mark.ffmpeg
def test_index_without_spans_covers_the_whole_clip_with_the_main_game(repo: ClipRepository, sample_video: Path, tmp_path: Path) -> None:
    clip = tmp_path / "ClipBBB222.mkv"
    clip.write_bytes(sample_video.read_bytes())
    start = datetime(2026, 3, 5, 12, tzinfo=timezone.utc)
    info = ClipInfo(id="BBB222", name="Solo", start=start, created=start, duration_s=1.0, game="Solo Game")
    writeInfo(clip, info)
    repo.index(clip)
    assert repo.apps() == ["Solo Game"]
    with repo.connection() as db:
        (span,) = [tuple(r) for r in db.execute("SELECT start_ms, end_ms FROM spans")]
    assert span[0] == 0 and abs(span[1] - 1000) < 50


def test_index_path_per_platform(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(module, "sys", types.SimpleNamespace(platform="linux"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert module.indexPath() == tmp_path / "state" / "MasterCut" / "clips.sqlite3"
    monkeypatch.delenv("XDG_STATE_HOME")
    assert module.indexPath() == Path.home() / ".local/state" / "MasterCut" / "clips.sqlite3"
    monkeypatch.setattr(module, "sys", types.SimpleNamespace(platform="win32"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert module.indexPath() == tmp_path / "local" / "MasterCut/State" / "clips.sqlite3"
