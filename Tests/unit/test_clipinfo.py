"""Clip metadata: trimming, gaps, game lists, tags and the ID generator."""

import itertools
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.Media import ClipInfo as module
from src.Media.ClipInfo import (
    TAG, AppSpan, AudioTrackInfo, ClipInfo, TimeSpan, metadataArgs, metadataTags, newClipId, readInfo, writeInfo,
)

START = datetime(2026, 3, 5, 12, 0, 0, tzinfo=timezone.utc)


def _info(**changes) -> ClipInfo:
    fields = dict(
        id="ABC123", name="Clip", start=START, created=START + timedelta(seconds=10), duration_s=10.0, game="B",
        spans=[AppSpan(game="A", start_s=0, end_s=4), AppSpan(game="B", start_s=4, end_s=10)],
        other_detected=["C", "A"],
        audio=[
            AudioTrackInfo(name="Game Audio", connected=[TimeSpan(start_s=0, end_s=10)]),
            AudioTrackInfo(name="Mic", connected=[TimeSpan(start_s=2, end_s=6)]),
        ],
        thumbnail="ClipABC123.jpg",
    )
    fields.update(changes)
    return ClipInfo(**fields)


def _spans(items) -> list[tuple[float, float]]:
    return [(round(i.start_s, 3), round(i.end_s, 3)) for i in items]


def test_trimmed_cuts_and_shifts_spans_and_connections() -> None:
    trimmed = _info().trimmed(3000, 7000, keep=[1], name="New", clipId="NEW123")
    assert (trimmed.id, trimmed.name, trimmed.duration_s) == ("NEW123", "New", 4.0)
    assert [(s.game, *_spans([s])[0]) for s in trimmed.spans] == [("A", 0.0, 1.0), ("B", 1.0, 4.0)]
    assert trimmed.game == "B"
    assert trimmed.other_detected == ["C"]
    assert trimmed.start == START + timedelta(seconds=3)
    assert trimmed.created == START + timedelta(seconds=7)
    assert trimmed.audio_tracks == ["Mic"]
    assert _spans(trimmed.audio[0].connected) == [(0.0, 3.0)]
    assert trimmed.thumbnail is None


def test_trimmed_without_overlap_keeps_the_main_game_and_id() -> None:
    trimmed = _info(spans=[AppSpan(game="A", start_s=0, end_s=1)]).trimmed(5000, 8000, keep=[0, 9], name="x")
    assert trimmed.spans == [] and trimmed.game == "B" and trimmed.id == "ABC123"
    assert trimmed.audio_tracks == ["Game Audio"]


def test_trimmed_drops_connections_outside_the_range() -> None:
    trimmed = _info().trimmed(7000, 9000, keep=[1], name="x")
    assert trimmed.audio[0].connected == [] and not trimmed.audio[0].everConnected


def test_mixed_audio_unions_connections_without_changing_original() -> None:
    """The exported mixed stream is present when any of its sources was connected."""
    original = _info(audio=[
        AudioTrackInfo(name="Game", connected=[TimeSpan(start_s=0, end_s=3), TimeSpan(start_s=8, end_s=10)]),
        AudioTrackInfo(name="Mic", connected=[TimeSpan(start_s=2, end_s=6)]),
    ])
    result = original.mixedAudio()
    assert result.audio_tracks == ["Mix"]
    assert _spans(result.audio[0].connected) == [(0, 6), (8, 10)]
    assert _spans(original.audio[0].connected) == [(0, 3), (8, 10)]
    assert _info(audio=[]).mixedAudio().audio == []


def test_games_lists_recorded_before_detected_without_duplicates() -> None:
    assert _info().games == ["A", "B", "C"]


def test_thumbnail_path(tmp_path: Path) -> None:
    clip = tmp_path / "ClipABC123.mkv"
    info = _info()
    assert info.thumbnailPath(clip) is None
    (tmp_path / "ClipABC123.jpg").write_bytes(b"jpg")
    assert info.thumbnailPath(clip) == tmp_path / "ClipABC123.jpg"
    assert _info(thumbnail=None).thumbnailPath(clip) is None


def test_gaps_handle_unsorted_and_overlapping_spans() -> None:
    track = AudioTrackInfo(
        name="x", connected=[TimeSpan(start_s=6, end_s=8), TimeSpan(start_s=1, end_s=4), TimeSpan(start_s=3, end_s=5)]
    )
    assert _spans(track.gaps(10.0)) == [(0.0, 1.0), (5.0, 6.0), (8.0, 10.0)]
    assert track.everConnected


def test_zero_length_connection_is_not_connected() -> None:
    assert not AudioTrackInfo(name="x", connected=[TimeSpan(start_s=2, end_s=2)]).everConnected


def test_gap_at_the_nominal_end_reaches_the_real_end() -> None:
    track = AudioTrackInfo(name="x", connected=[TimeSpan(start_s=0, end_s=30.0)])
    assert track.gaps(30.4, 30.0) == []
    assert _spans(track.gaps(30.4)) == [(30.0, 30.4)]


def test_metadata_tags_and_args() -> None:
    info = _info()
    tags = metadataTags(info)
    assert tags["title"] == "Clip"
    assert ClipInfo.model_validate_json(tags[TAG]) == info
    assert metadataArgs(info) == ["-metadata", f"{TAG}={tags[TAG]}", "-metadata", "title=Clip"]


def test_new_clip_id_skips_ids_in_use(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "Apps" / "Game").mkdir(parents=True)
    (tmp_path / "Apps" / "Game" / "ClipAAAAAA.mkv").write_bytes(b"x")
    letters = itertools.cycle("A" * 6 + "B" * 6)
    monkeypatch.setattr(module.secrets, "choice", lambda _alphabet: next(letters))
    assert newClipId(tmp_path) == "BBBBBB"


def test_new_clip_id_shape(tmp_path: Path) -> None:
    clipId = newClipId(tmp_path)
    assert len(clipId) == module.ID_LENGTH and set(clipId) <= set(module.ID_ALPHABET)


@pytest.mark.ffmpeg
def test_write_and_read_back(sample_video: Path, tmp_path: Path) -> None:
    clip = tmp_path / "ClipABC123.mkv"
    clip.write_bytes(sample_video.read_bytes())
    assert readInfo(clip) is None
    info = _info()
    writeInfo(clip, info)
    assert readInfo(clip) == info
    assert not list(tmp_path.glob("*.part*"))
    writeInfo(clip, _info(name="Renamed"))
    assert readInfo(clip).name == "Renamed"


@pytest.mark.ffmpeg
def test_read_info_of_unusable_files_is_none(tmp_path: Path) -> None:
    garbage = tmp_path / "garbage.mkv"
    garbage.write_bytes(b"not a video")
    assert readInfo(garbage) is None
    assert readInfo(tmp_path / "missing.mkv") is None


@pytest.mark.ffmpeg
def test_failed_write_leaves_the_original(tmp_path: Path) -> None:
    garbage = tmp_path / "garbage.mkv"
    garbage.write_bytes(b"not a video")
    with pytest.raises(RuntimeError):
        writeInfo(garbage, _info())
    assert garbage.read_bytes() == b"not a video"
    assert [p.name for p in tmp_path.iterdir()] == ["garbage.mkv"]


@pytest.mark.ffmpeg
def test_invalid_json_in_the_tag_is_none(sample_video: Path, tmp_path: Path) -> None:
    import subprocess

    clip = tmp_path / "bad.mkv"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(sample_video), "-c", "copy", "-metadata", f"{TAG}={{broken", str(clip)],
        check=True,
    )
    assert readInfo(clip) is None
