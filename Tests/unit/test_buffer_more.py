"""More Buffer behaviour: naming, selection edge cases, pins and cleanup."""

from collections import Counter
from pathlib import Path

from src.Recorder.Buffer import Buffer


def test_chunk_times_come_from_the_name(chunk_dir) -> None:
    folder = chunk_dir(1_000_000, 4)
    chunks = Buffer(folder, 2, 3600).chunks()
    assert [c.start for c in chunks] == [1000.0, 1002.0, 1004.0, 1006.0]
    assert chunks[3].end == 1008.0 and chunks[0].session == 1_000_000


def test_other_files_are_ignored(chunk_dir) -> None:
    folder = chunk_dir(1_000_000, 1)
    for name in ("notes.txt", "buf_x_000001.mkv", "buf_1_2.mp4", "xbuf_1_000002.mkv", "buf_1_000002.mkv.part"):
        (folder / name).write_bytes(b"x")
    assert [c.path.name for c in Buffer(folder, 2, 3600).chunks()] == ["buf_1000000_000000.mkv"]


def test_missing_folder_has_no_chunks(tmp_path: Path) -> None:
    buffer = Buffer(tmp_path / "nowhere", 2, 3600)
    assert buffer.chunks() == [] and buffer.complete(True) == [] and buffer.lastChunks(30, True) == []
    assert buffer.prune(0) == []


def test_ensure_creates_the_folder(tmp_path: Path) -> None:
    buffer = Buffer(tmp_path / "a" / "Buffer", 2, 3600)
    buffer.ensure()
    assert (tmp_path / "a" / "Buffer").is_dir()


def test_recording_hides_only_the_newest_chunk(chunk_dir) -> None:
    buffer = Buffer(chunk_dir(1_000_000, 3), 2, 3600)
    assert len(buffer.complete(True)) == 2 and len(buffer.complete(False)) == 3


def test_a_request_shorter_than_one_chunk_still_selects_one(chunk_dir) -> None:
    picked = Buffer(chunk_dir(1_000_000, 5), 2, 3600).lastChunks(1, recording=False)
    assert [c.path.name[-10:-4] for c in picked] == ["000004"]


def test_a_request_longer_than_the_buffer_returns_everything(chunk_dir) -> None:
    assert len(Buffer(chunk_dir(1_000_000, 3), 2, 3600).lastChunks(600, recording=False)) == 3


def test_selection_never_crosses_an_encoder_session(chunk_dir) -> None:
    folder = chunk_dir(1_000_000, 3)
    chunk_dir(1_006_000, 2, folder)
    picked = Buffer(folder, 2, 3600).lastChunks(60, recording=False)
    assert {c.session for c in picked} == {1_006_000} and len(picked) == 2


def test_prune_keeps_recent_chunks(chunk_dir) -> None:
    buffer = Buffer(chunk_dir(1_000_000, 5), 2, 100)
    assert buffer.prune(now=1102) == []
    removed = buffer.prune(now=1104.5)
    assert [p.name[-10:-4] for p in removed] == ["000000", "000001"]


def test_clear_keeps_pinned_chunks(chunk_dir) -> None:
    buffer = Buffer(chunk_dir(1_000_000, 3), 2, 3600)
    buffer.pin(buffer.chunks()[:1])
    buffer.clear()
    assert [c.path.name[-10:-4] for c in buffer.chunks()] == ["000000"]


def test_unpinning_something_never_pinned_is_harmless(chunk_dir) -> None:
    buffer = Buffer(chunk_dir(1_000_000, 1), 2, 3600)
    buffer.unpin(buffer.chunks())
    buffer.unpin(buffer.chunks())
    assert len(buffer.prune(now=10**9)) == 1


def test_pins_are_counted(chunk_dir) -> None:
    pins: Counter = Counter()
    buffer = Buffer(chunk_dir(1_000_000, 1), 2, 1, pins)
    chunks = buffer.chunks()
    buffer.pin(chunks)
    buffer.pin(chunks)
    buffer.unpin(chunks)
    assert buffer.prune(now=10**9) == []
    buffer.unpin(chunks)
    assert len(buffer.prune(now=10**9)) == 1
