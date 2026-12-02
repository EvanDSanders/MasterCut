"""ffmpeg command for writing the rolling MKV buffer. Qt-free."""

import subprocess
import threading
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Deque, Optional

from src.Configuration.DataTypes.RecordingSettings import RecordingSettings

SAMPLE_RATE: int = 48000
"""Audio sample rate of every buffer track, in Hz."""


@dataclass(frozen=True)
class AudioSlot:
    """One audio track of the buffer, fed through a pipe.

    A slot keeps its position for the whole recording; the audio feeder writes
    silence into its pipe while a device is absent, so tracks never shift.

    Attributes:
        name: Track title.
        fd: Read end of the pipe, as seen by the ffmpeg process.
    """

    name: str
    fd: int = -1


def canvasSize(settings: RecordingSettings) -> tuple[int, int]:
    """Return the fixed output size ``(width, height)``: 16:9 at the configured height."""
    height: int = settings.height
    return height * 16 // 9 // 2 * 2, height


def buildCommand(settings: RecordingSettings, audio: list[AudioSlot], sessionMs: int, directory: Path) -> list[str]:
    """Build the ffmpeg command line.

    Raw YUV 4:2:0 frames arrive on stdin at the canvas size and each audio slot arrives
    as raw PCM on its own pipe. With ``audio_timing == "samples"`` audio is timed by
    sample count (the feeders write one second of audio per second); with ``"wallclock"``
    each read is stamped with its arrival time, which makes ffmpeg 8 drop most of the audio
    on some systems. Video is H.264 with a keyframe at every chunk
    boundary, audio is AAC, one stream per slot. The
    segment muxer writes ``buf_<sessionMs>_<index>.mkv``.

    Args:
        settings: Recording settings.
        audio: Audio slots in track order.
        sessionMs: Session start in ms since the epoch, used in the file names.
        directory: Buffer folder.

    Returns:
        The argument list.
    """
    width, height = canvasSize(settings)
    chunk: int = settings.chunk_s
    command: list[str] = [
        "ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin",
        "-f", "rawvideo", "-pix_fmt", "yuv420p", "-video_size", f"{width}x{height}",
        "-framerate", str(settings.fps), "-use_wallclock_as_timestamps", "1", "-i", "pipe:0",
    ]
    wallclock: list[str] = ["-use_wallclock_as_timestamps", "1"] if settings.audio_timing == "wallclock" else []
    for slot in audio:
        command += [
            "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "2", "-thread_queue_size", "1024",
            *wallclock, "-i", f"pipe:{slot.fd}",
        ]
    command += ["-map", "0:v"]
    for index, slot in enumerate(audio):
        command += ["-map", f"{index + 1}:a", f"-metadata:s:a:{index}", f"title={slot.name}"]
    command += [
        "-vf", f"fps={settings.fps},format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast",
        "-b:v", f"{settings.bitrate_mbps}M", "-maxrate", f"{settings.bitrate_mbps}M",
        "-bufsize", f"{settings.bitrate_mbps * 2}M",
        "-g", str(settings.fps * chunk), "-sc_threshold", "0",
        "-force_key_frames", f"expr:gte(t,n_forced*{chunk})",
    ]
    if audio:
        command += ["-c:a", "aac", "-b:a", "160k", "-ar", str(SAMPLE_RATE), "-af", "aresample=async=1000"]
    command += [
        "-f", "segment", "-segment_time", str(chunk), "-segment_format", "matroska",
        "-reset_timestamps", "1", str(directory / f"buf_{sessionMs}_%06d.mkv"),
    ]
    return command


class Encoder:
    """A running ffmpeg process that turns frames into buffer chunks."""

    def __init__(self, command: list[str], passFds: tuple[int, ...] = ()) -> None:
        """Start ffmpeg.

        Args:
            command: Command line from ``buildCommand``.
            passFds: Audio pipe read ends the process inherits.

        Raises:
            OSError: If ffmpeg cannot be started.
        """
        self._process: subprocess.Popen[bytes] = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, pass_fds=passFds
        )
        self._errors: Deque[str] = deque(maxlen=12)
        self._reader: threading.Thread = threading.Thread(target=self._drain, daemon=True)
        self._reader.start()

    @property
    def pid(self) -> int:
        """Process ID of ffmpeg."""
        return self._process.pid

    @property
    def alive(self) -> bool:
        """True while ffmpeg is running."""
        return self._process.poll() is None

    @property
    def errorText(self) -> str:
        """The most recent ffmpeg messages."""
        return "\n".join(self._errors)

    def write(self, data: "bytes | memoryview") -> bool:
        """Send one frame.

        Args:
            data: One canvas-sized YUV 4:2:0 frame.

        Returns:
            False if ffmpeg is no longer accepting data.
        """
        try:
            assert self._process.stdin is not None
            self._process.stdin.write(data)
            return True
        except (BrokenPipeError, OSError, ValueError):
            return False

    def close(self, timeout: float = 10.0) -> None:
        """Finish the current chunk and stop ffmpeg, killing it if it does not exit.

        Args:
            timeout: Seconds to wait for a clean exit.
        """
        try:
            if self._process.stdin is not None:
                self._process.stdin.close()
        except OSError:
            pass
        try:
            self._process.wait(timeout)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        self._reader.join(1)

    def _drain(self) -> None:
        """Collect stderr lines so the pipe never fills."""
        assert self._process.stderr is not None
        for line in self._process.stderr:
            self._errors.append(line.decode("utf-8", "replace").rstrip())
