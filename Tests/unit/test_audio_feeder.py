"""AudioFeeder: a real-time 48 kHz stereo stream into a pipe, silent when there is no source."""

import os
import sys
import threading
import time

import pytest

from src.Recorder.AudioFeeder import FRAME_BYTES, SAMPLE_RATE, AudioFeeder, AudioSource

pytestmark = [pytest.mark.timing, pytest.mark.posix]

BYTES_PER_SECOND = SAMPLE_RATE * FRAME_BYTES
A = bytes((5, 0, 5, 0))
B = bytes((9, 0, 9, 0))


def _source(marker: bytes) -> AudioSource:
    code = (
        "import sys, time\n"
        f"payload = {marker!r} * 960\n"
        "while True:\n"
        "    sys.stdout.buffer.write(payload)\n"
        "    sys.stdout.buffer.flush()\n"
        "    time.sleep(.02)\n"
    )
    return AudioSource(str(marker[0]), (sys.executable, "-u", "-c", code))


class Run:
    """A feeder wired to a pipe that is drained by a thread."""

    def __init__(self) -> None:
        self.read, write = os.pipe()
        self.states: list[tuple[bool, float]] = []
        self.feeder = AudioFeeder(write, "test", lambda connected, when: self.states.append((connected, when)))
        self.data = bytearray()
        self.eof = threading.Event()
        threading.Thread(target=self._drain, daemon=True).start()
        self.started = time.monotonic()

    def _drain(self) -> None:
        while chunk := os.read(self.read, 65536):
            self.data += chunk
        self.eof.set()

    def run(self, seconds: float) -> None:
        self.feeder.start()
        self.started = time.monotonic()
        time.sleep(seconds)

    def finish(self) -> bytes:
        elapsed = time.monotonic() - self.started
        self.feeder.stop()
        self.feeder.join(5)
        assert self.eof.wait(5), "the pipe was not closed"
        os.close(self.read)
        self.elapsed = elapsed
        return bytes(self.data)


def test_no_source_writes_silence_in_real_time() -> None:
    run = Run()
    run.run(1.0)
    data = run.finish()
    assert not any(data)
    assert 0.8 * BYTES_PER_SECOND * run.elapsed <= len(data) <= 1.2 * BYTES_PER_SECOND * run.elapsed
    assert len(data) % FRAME_BYTES == 0


def test_a_source_is_passed_through_at_the_same_rate() -> None:
    run = Run()
    run.feeder.setSource(_source(A))
    run.run(1.2)
    data = run.finish()
    assert A in data
    assert 0.7 * BYTES_PER_SECOND * run.elapsed <= len(data) <= 1.3 * BYTES_PER_SECOND * run.elapsed


def test_switching_source_changes_the_sound_without_a_gap_in_the_stream() -> None:
    run = Run()
    run.feeder.setSource(_source(A))
    run.run(0.8)
    run.feeder.setSource(_source(B))
    time.sleep(0.8)
    data = run.finish()
    assert A in data and B in data
    assert data.rindex(A) < data.rindex(B)
    assert 0.7 * BYTES_PER_SECOND * run.elapsed <= len(data) <= 1.3 * BYTES_PER_SECOND * run.elapsed


def test_state_callback_reports_connection_and_loss() -> None:
    run = Run()
    run.feeder.setSource(_source(A))
    run.run(0.8)
    assert [connected for connected, _when in run.states] == [True]
    run.feeder.setSource(None)
    time.sleep(0.3)
    run.finish()
    assert [connected for connected, _when in run.states] == [True, False]
    assert all(abs(when - time.time()) < 30 for _connected, when in run.states)


def test_a_program_that_cannot_start_means_silence() -> None:
    run = Run()
    run.feeder.setSource(AudioSource("broken", ("/nonexistent/program-for-tests",)))
    run.run(0.6)
    data = run.finish()
    assert len(data) > 0.4 * BYTES_PER_SECOND * run.elapsed and not any(data)
    assert run.states == []


def test_a_program_that_exits_is_replaced_by_silence() -> None:
    run = Run()
    run.feeder.setSource(AudioSource("short", (sys.executable, "-c", f"import sys; sys.stdout.buffer.write({A!r} * 480)")))
    run.run(0.9)
    data = run.finish()
    assert A in data and len(data) > 0.7 * BYTES_PER_SECOND * run.elapsed


def test_stopping_closes_the_pipe_and_close_is_idempotent() -> None:
    run = Run()
    run.run(0.2)
    run.finish()
    run.feeder.closePipe()
    run.feeder.closePipe()


def test_a_feeder_that_never_started_can_release_its_pipe() -> None:
    read, write = os.pipe()
    feeder = AudioFeeder(write)
    feeder.closePipe()
    feeder.closePipe()
    assert os.read(read, 10) == b""
    os.close(read)
