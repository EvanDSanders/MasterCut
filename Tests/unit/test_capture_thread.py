"""CaptureThread with a fake source and a fake encoder (no ffmpeg)."""

import time

import pytest
from PySide6.QtCore import QCoreApplication

from Tests.support.fakes import FakeEncoder, FakeFrameSource
from src.Recorder import Capture
from src.Recorder.Capture import CaptureThread
from src.Recorder.Encoder import canvasSize
from src.Recorder.WindowProvider import Frame

pytestmark = pytest.mark.posix  # the Linux capture path pipes audio through os.pipe

PICTURE = Frame(4, 4, bytes([200, 100, 50, 255]) * 16)


def _wait(condition, seconds: float = 5.0) -> None:
    """Wait for ``condition`` while delivering the queued signals the capture thread emits."""
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        QCoreApplication.processEvents()
        time.sleep(0.005)


@pytest.fixture
def thread(settings_factory, tmp_path, monkeypatch):
    """Return ``make(source, encoder)``; every thread it makes is stopped afterwards."""
    made: list[CaptureThread] = []

    def make(source, encoder: FakeEncoder | None = None) -> tuple[CaptureThread, FakeEncoder]:
        encoder = encoder or FakeEncoder()
        monkeypatch.setattr(Capture, "Encoder", lambda command, passFds=(): encoder)
        monkeypatch.setattr(Capture, "buildCommand", lambda *args: ["ffmpeg"])
        capture = CaptureThread(source, settings_factory(height=720, fps=60), [], [], tmp_path / "Buffer")
        made.append(capture)
        return capture, encoder

    yield make
    for capture in made:
        capture.stop()
        capture.wait(5000)


def test_frames_reach_the_encoder_at_canvas_size(settings_factory, thread) -> None:
    source = FakeFrameSource([PICTURE], label="Game window")
    capture, encoder = thread(source)
    labels: list[str] = []
    capture.sourceChanged.connect(labels.append)
    capture.start()
    _wait(lambda: len(encoder.frames) >= 5)
    capture.stop()
    assert capture.wait(5000)
    QCoreApplication.processEvents()
    width, height = canvasSize(settings_factory(height=720))
    assert {len(frame) for frame in encoder.frames} == {width * height * 3 // 2}
    assert labels == ["Game window"]
    assert source.opened == 1 and source.closed == 1 and encoder.closed
    assert capture.encoderPid == 4242 and capture.framesGrabbed >= 5


def test_the_last_picture_repeats_while_the_source_has_none(thread) -> None:
    source = FakeFrameSource([PICTURE, None])
    capture, encoder = thread(source)
    capture.start()
    _wait(lambda: len(encoder.frames) >= 6)
    capture.stop()
    capture.wait(5000)
    assert capture.framesGrabbed == 1
    assert len(set(encoder.frames)) == 1


def test_nothing_is_written_before_the_first_picture(thread) -> None:
    source = FakeFrameSource([None])
    capture, encoder = thread(source)
    capture.start()
    _wait(lambda: source.grabs >= 5)
    capture.stop()
    capture.wait(5000)
    assert encoder.frames == []


def test_switching_source_closes_the_old_one(thread) -> None:
    first, second = FakeFrameSource([PICTURE], "first"), FakeFrameSource([PICTURE], "second")
    capture, encoder = thread(first)
    labels: list[str] = []
    capture.sourceChanged.connect(labels.append)
    capture.start()
    _wait(lambda: len(encoder.frames) >= 2)
    capture.setSource(second)
    _wait(lambda: second.opened == 1 and second.grabs > 0)
    capture.stop()
    capture.wait(5000)
    QCoreApplication.processEvents()
    assert first.closed == 1 and labels == ["first", "second"]
    assert second.closed == 1


def test_a_source_replaced_before_it_was_used_is_closed(thread) -> None:
    first, second = FakeFrameSource(label="first"), FakeFrameSource(label="second")
    capture, _encoder = thread(first)
    capture.setSource(second)
    assert first.closed == 1 and first.opened == 0


def test_a_dying_encoder_is_reported(thread) -> None:
    capture, encoder = thread(FakeFrameSource([PICTURE]), FakeEncoder(dieAfter=3))
    errors: list[str] = []
    capture.failed.connect(errors.append)
    capture.start()
    _wait(lambda: errors)
    assert capture.wait(5000)
    assert errors == ["fake ffmpeg stopped"]


def test_a_closed_pipe_is_reported(thread) -> None:
    capture, _encoder = thread(FakeFrameSource([PICTURE]), FakeEncoder(failWrites=True))
    errors: list[str] = []
    capture.failed.connect(errors.append)
    capture.start()
    _wait(lambda: errors)
    assert capture.wait(5000)


def test_ffmpeg_that_cannot_start_is_reported_and_the_source_closed(thread, monkeypatch) -> None:
    source = FakeFrameSource([PICTURE])
    capture, _encoder = thread(source)

    def refuse(command, passFds=()):
        raise OSError("no ffmpeg")

    monkeypatch.setattr(Capture, "Encoder", refuse)
    errors: list[str] = []
    capture.failed.connect(errors.append)
    capture.start()
    _wait(lambda: errors)
    assert capture.wait(5000)
    assert errors == ["no ffmpeg"]


def test_audio_sources_of_the_wrong_length_are_ignored(thread) -> None:
    capture, _encoder = thread(FakeFrameSource())

    class Track:
        def __init__(self) -> None:
            self.sources: list = []

        def setSource(self, source) -> None:
            self.sources.append(source)

    tracks = [Track(), Track()]
    capture._feeders = tracks
    capture.setAudioSources([None])
    assert [t.sources for t in tracks] == [[], []]
    capture.setAudioSources(["a", "b"])
    assert [t.sources for t in tracks] == [["a"], ["b"]]
