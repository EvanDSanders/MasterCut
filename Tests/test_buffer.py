"""Buffer and clip metadata tests. Run with ``python -m Tests.test_buffer`` or pytest."""

import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from src.Media.ClipInfo import AppSpan, AudioTrackInfo, ClipInfo, TimeSpan, newClipId
from src.Recorder.Buffer import Buffer
from src.Recorder.Clipper import safeName


def _make(directory: Path, session: int, count: int) -> None:
    """Create ``count`` empty chunk files for one session."""
    for index in range(count):
        (directory / f"buf_{session}_{index:06d}.mkv").write_bytes(b"x")


def test_last_chunks_excludes_open_chunk() -> None:
    """The newest chunk is being written and must not be selected."""
    with tempfile.TemporaryDirectory() as d:
        _make(Path(d), 1_000_000, 10)
        buffer: Buffer = Buffer(Path(d), 2, 3600)
        picked = buffer.lastChunks(6, recording=True)
        assert [c.path.name[-10:-4] for c in picked] == ["000006", "000007", "000008"]
        assert buffer.lastChunks(6, recording=False)[-1].path.name.endswith("000009.mkv")


def test_last_chunks_stops_at_gap() -> None:
    """A recording gap ends the selection."""
    with tempfile.TemporaryDirectory() as d:
        _make(Path(d), 1_000_000, 3)
        _make(Path(d), 1_000_000 + 600_000, 3)
        picked = Buffer(Path(d), 2, 3600).lastChunks(60, recording=False)
        assert len(picked) == 3


def test_prune_respects_history_and_pins() -> None:
    """Old chunks go; pinned ones stay."""
    with tempfile.TemporaryDirectory() as d:
        now: float = time.time()
        _make(Path(d), int((now - 1000) * 1000), 3)
        buffer: Buffer = Buffer(Path(d), 2, 100)
        buffer.pin(buffer.chunks()[:1])
        removed = buffer.prune(now)
        assert len(removed) == 2
        assert len(buffer.chunks()) == 1


def test_clip_info_roundtrip_and_games() -> None:
    """ClipInfo survives JSON and lists recorded games before detected ones."""
    now: datetime = datetime.now(timezone.utc)
    info: ClipInfo = ClipInfo(
        id="ABC123", name="x", start=now, created=now, duration_s=5.0, game="B",
        spans=[AppSpan(game="A", start_s=0, end_s=2), AppSpan(game="B", start_s=2, end_s=5)], other_detected=["C"],
    )
    assert ClipInfo.model_validate_json(info.model_dump_json()) == info
    assert info.games == ["A", "B", "C"]


def test_audio_gaps() -> None:
    """Unconnected sections are the complement of the connected spans; a span reaching the nominal end reaches the real end."""
    track: AudioTrackInfo = AudioTrackInfo(name="Mic", connected=[TimeSpan(start_s=2, end_s=5), TimeSpan(start_s=8, end_s=10)])
    gaps = [(g.start_s, g.end_s) for g in track.gaps(10.4, 10.0)]
    assert gaps == [(0.0, 2.0), (5.0, 8.0)]
    assert [(g.start_s, g.end_s) for g in track.gaps(10.0)] == [(0.0, 2.0), (5.0, 8.0)]
    assert not AudioTrackInfo(name="x").everConnected
    assert [(g.start_s, g.end_s) for g in AudioTrackInfo(name="x").gaps(4.0)] == [(0.0, 4.0)]


def test_ids_and_names() -> None:
    """IDs are 6 characters; folder names are sanitised."""
    with tempfile.TemporaryDirectory() as d:
        assert len(newClipId(Path(d))) == 6
    assert safeName("A/B:C*?") == "A_B_C"
    assert safeName("///") == "Unknown"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
