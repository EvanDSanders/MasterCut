"""Audio/video alignment after the encoder stalls. Run with ``python -m Tests.test_av_sync`` or pytest."""

import os
import shutil
import signal
import tempfile
import threading
import time
from pathlib import Path

import av
import numpy as np

from src.Configuration.DataTypes.RecordingSettings import RecordingSettings
from src.Recorder.AudioFeeder import SAMPLE_RATE, AudioFeeder, AudioSource
from src.Recorder.Encoder import AudioSlot, Encoder, buildCommand, canvasSize

RUN_S: float = 20.0
STALL_AT_S: float = 8.0
STALL_S: float = 3.0
STARTUP_S: float = 5.0
"""ffmpeg reads no video for about 4 s after it starts; the picture before that is a repeated first frame."""
FLASH_S: float = 0.2
"""A beep (audio) and a white frame (video) start every second and last this long."""

MAX_SHIFT_S: float = 0.1
"""Largest tolerated change of audio-to-video offset caused by the stall."""

BEEP_SOURCE: tuple[str, ...] = (
    "ffmpeg", "-loglevel", "quiet", "-re", "-f", "lavfi",
    "-i", f"aevalsrc=if(lt(mod(t\\,1)\\,{FLASH_S})\\,0.5*sin(2*PI*1000*t)\\,0):s={SAMPLE_RATE}:c=stereo",
    "-f", "s16le", "-",
)


def _onsets(times: np.ndarray, active: np.ndarray) -> list[float]:
    """Return the times at which ``active`` goes from False to True."""
    rising = np.flatnonzero(active[1:] & ~active[:-1]) + 1
    return [float(times[i]) for i in rising]


def _videoOnsets(path: Path) -> list[float]:
    """Times of white-frame starts in the video stream."""
    times: list[float] = []
    levels: list[float] = []
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        for frame in container.decode(stream):
            times.append(float(frame.pts * stream.time_base))
            levels.append(float(frame.to_ndarray(format="gray").mean()))
    return _onsets(np.array(times), np.array(levels) > 120)


def _audioOnsets(path: Path) -> list[float]:
    """Times of beep starts in the audio stream, placed by packet timestamps so gaps stay gaps."""
    envelope: dict[int, float] = {}
    with av.open(str(path)) as container:
        stream = container.streams.audio[0]
        for frame in container.decode(stream):
            samples: np.ndarray = frame.to_ndarray().astype(np.float32)
            start: float = float(frame.pts * stream.time_base)
            block: int = SAMPLE_RATE // 100
            for offset in range(0, samples.shape[1] - block + 1, block):
                chunk = samples[:, offset : offset + block]
                envelope[int(round((start + offset / SAMPLE_RATE) * 100))] = float(np.abs(chunk).max())
    steps: np.ndarray = np.array(sorted(envelope))
    levels: np.ndarray = np.array([envelope[s] for s in steps])
    return _onsets(steps / 100.0, levels > 0.05 * 32768 if levels.max() > 1.5 else levels > 0.05)


def _offsets(audio: list[float], video: list[float]) -> list[tuple[float, float]]:
    """Pair every beep with the nearest flash; return ``(video time, audio - video)``."""
    pairs: list[tuple[float, float]] = []
    for beep in audio:
        nearest: float = min(video, key=lambda flash: abs(flash - beep))
        pairs.append((nearest, beep - nearest))
    return pairs


def test_encoder_stall_does_not_shift_audio() -> None:
    """Freezing ffmpeg for a few seconds must not change how audio lines up with video."""
    if shutil.which("ffmpeg") is None:
        return
    settings = RecordingSettings(height=720, fps=30, audio_timing="samples")
    width, height = canvasSize(settings)
    black = bytes([16]) * (width * height) + bytes([128]) * (width * height // 2)
    white = bytes([235]) * (width * height) + bytes([128]) * (width * height // 2)
    with tempfile.TemporaryDirectory() as directory:
        out: Path = Path(directory) / "out.mkv"
        read, write = os.pipe()
        feeder = AudioFeeder(write)
        feeder.setSource(AudioSource("beep", BEEP_SOURCE))
        command: list[str] = buildCommand(settings, [AudioSlot("a", read)], 0, Path(directory))
        command = command[: command.index("-f", command.index("-force_key_frames"))] + ["-f", "matroska", str(out)]
        encoder = Encoder(command, (read,))
        os.close(read)
        feeder.start()
        stalled = threading.Event()

        def stall() -> None:
            time.sleep(STALL_AT_S)
            os.kill(encoder.pid, signal.SIGSTOP)
            stalled.set()
            time.sleep(STALL_S)
            os.kill(encoder.pid, signal.SIGCONT)

        threading.Thread(target=stall, daemon=True).start()
        start: float = time.monotonic()
        count: int = 0
        while time.monotonic() - start < RUN_S:
            flashing: bool = (time.monotonic() - start) % 1.0 < FLASH_S
            encoder.write(white if flashing else black)
            count += 1
            time.sleep(max(0.0, start + count / settings.fps - time.monotonic()))
        feeder.stop()
        feeder.join(5)
        encoder.close()
        audio: list[float] = _audioOnsets(out)
        video: list[float] = _videoOnsets(out)

    pairs = _offsets(audio, video)
    assert len(pairs) >= 6 and len(video) >= 6, f"too few beeps/flashes: {audio} {video}"
    before = [offset for flash, offset in pairs if STARTUP_S < flash < STALL_AT_S - 0.5]
    after = [offset for flash, offset in pairs if flash > STALL_AT_S + STALL_S + 2.0]
    assert before and after, f"no beeps outside the stall: {pairs}"
    shift: float = float(np.median(after) - np.median(before))
    assert abs(shift) <= MAX_SHIFT_S, f"audio moved {shift * 1000:.0f} ms against video after the stall: {pairs}"


if __name__ == "__main__":
    test_encoder_stall_does_not_shift_audio()
    print("ok test_encoder_stall_does_not_shift_audio")
