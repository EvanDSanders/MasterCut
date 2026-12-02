"""The ffmpeg command line and the encoder process wrapper."""

import sys
import time
from pathlib import Path

import pytest

from src.Recorder.Encoder import AudioSlot, Encoder, buildCommand, canvasSize


def _after(command: list[str], flag: str, occurrence: int = 0) -> str:
    indexes = [i for i, item in enumerate(command) if item == flag]
    return command[indexes[occurrence] + 1]


@pytest.mark.parametrize(("height", "size"), [(720, (1280, 720)), (1080, (1920, 1080))])
def test_canvas_is_sixteen_by_nine(settings_factory, height, size) -> None:
    assert canvasSize(settings_factory(height=height)) == size


def test_command_for_two_audio_tracks(settings_factory, tmp_path: Path) -> None:
    settings = settings_factory(fps=60, chunk_s=2, bitrate_mbps=8, height=1080)
    command = buildCommand(settings, [AudioSlot("Game Audio", 5), AudioSlot("Mic", 6)], 123, tmp_path)
    assert command[0] == "ffmpeg" and "-nostdin" in command
    assert _after(command, "-video_size") == "1920x1080" and _after(command, "-framerate") == "60"
    inputs = [command[i + 1] for i, item in enumerate(command) if item == "-i"]
    assert inputs == ["pipe:0", "pipe:5", "pipe:6"]
    assert command.count("-use_wallclock_as_timestamps") == 3
    assert _after(command, "-map", 0) == "0:v"
    assert [_after(command, "-map", 1), _after(command, "-map", 2)] == ["1:a", "2:a"]
    assert _after(command, "-metadata:s:a:0") == "title=Game Audio" and _after(command, "-metadata:s:a:1") == "title=Mic"
    assert _after(command, "-g") == "120"
    assert _after(command, "-force_key_frames") == "expr:gte(t,n_forced*2)"
    assert (_after(command, "-b:v"), _after(command, "-maxrate"), _after(command, "-bufsize")) == ("8M", "8M", "16M")
    assert _after(command, "-c:v") == "libx264" and _after(command, "-c:a") == "aac"
    assert _after(command, "-segment_time") == "2" and _after(command, "-reset_timestamps") == "1"
    assert command[-1] == str(tmp_path / "buf_123_%06d.mkv")


def test_sample_timing_stamps_only_the_video(settings_factory, tmp_path: Path) -> None:
    settings = settings_factory(audio_timing="samples")
    command = buildCommand(settings, [AudioSlot("a", 5)], 1, tmp_path)
    assert command.count("-use_wallclock_as_timestamps") == 1


def test_without_audio_there_are_no_audio_options(settings_factory, tmp_path: Path) -> None:
    command = buildCommand(settings_factory(), [], 1, tmp_path)
    assert "-c:a" not in command and "-af" not in command and not any(c.startswith("-metadata") for c in command)
    assert [command[i + 1] for i, item in enumerate(command) if item == "-i"] == ["pipe:0"]


@pytest.mark.parametrize(("fps", "chunk", "expected"), [(30, 1, "30"), (30, 5, "150"), (60, 3, "180")])
def test_keyframe_interval_is_one_chunk(settings_factory, tmp_path: Path, fps, chunk, expected) -> None:
    command = buildCommand(settings_factory(fps=fps, chunk_s=chunk), [], 1, tmp_path)
    assert _after(command, "-g") == expected and f"n_forced*{chunk}" in _after(command, "-force_key_frames")


def _python(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_encoder_passes_data_and_collects_errors() -> None:
    encoder = Encoder(_python("import sys; n = len(sys.stdin.buffer.read()); sys.stderr.write(f'got {n} bytes\\n')"))
    assert isinstance(encoder.pid, int) and encoder.alive
    assert encoder.write(b"x" * 10) is True
    encoder.close()
    assert not encoder.alive and "got 10 bytes" in encoder.errorText


def test_writing_to_a_dead_process_reports_failure() -> None:
    encoder = Encoder(_python("pass"))
    deadline = time.monotonic() + 5
    while encoder.alive and time.monotonic() < deadline:
        time.sleep(0.01)
    assert encoder.write(b"x" * 2_000_000) is False
    encoder.close()


def test_close_kills_a_process_that_will_not_stop() -> None:
    encoder = Encoder(_python("import time; time.sleep(60)"))
    started = time.monotonic()
    encoder.close(timeout=0.3)
    assert not encoder.alive and time.monotonic() - started < 10


def test_missing_program_raises() -> None:
    with pytest.raises(OSError):
        Encoder(["/nonexistent/ffmpeg-for-tests"])


def test_error_text_keeps_only_the_latest_lines() -> None:
    encoder = Encoder(_python("import sys\nfor i in range(40): sys.stderr.write(f'line {i}\\n')"))
    encoder.close()
    lines = encoder.errorText.splitlines()
    assert len(lines) == 12 and lines[-1] == "line 39"
