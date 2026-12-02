"""Small synthetic media files for tests, written with PyAV only (no ffmpeg binary)."""

from pathlib import Path
from typing import Sequence

import av
import numpy as np

AUDIO_RATE: int = 44100


def makeVideo(
    path: Path,
    frames: int = 10,
    fps: int = 10,
    size: tuple[int, int] = (64, 48),
    audioNames: Sequence[str] = ("Game", "Mic"),
    audioFrequencies: Sequence[int] = (440, 880),
    base: int = 12,
    step: int = 19,
) -> Path:
    """Write a short MKV with a brightening video and one sine track per name.

    Args:
        path: Output file (``.mkv`` recommended).
        frames: Number of video frames; each is ``1 / fps`` s of video and audio.
        fps: Frame rate.
        size: ``(width, height)``.
        audioNames: Title of each audio stream.
        audioFrequencies: Sine frequency of each audio stream, parallel to ``audioNames``.
        base: Grey level of the first frame; 0 with ``step`` 0 gives an all-black video.
        step: Grey level added on each following frame.

    Returns:
        ``path``.
    """
    width, height = size
    perFrame: int = AUDIO_RATE // fps
    with av.open(str(path), "w") as out:
        video = out.add_stream("mpeg4", rate=fps)
        video.width, video.height = width, height
        audio = []
        for name in audioNames:
            stream = out.add_stream("pcm_s16le", rate=AUDIO_RATE, layout="stereo")
            stream.metadata["title"] = name
            audio.append(stream)
        for index in range(frames):
            image = np.full((height, width, 3), min(255, base + index * step), dtype=np.uint8)
            out.mux(video.encode(av.VideoFrame.from_ndarray(image, format="rgb24")))
            t = (np.arange(perFrame) + index * perFrame) / AUDIO_RATE
            for stream, freq in zip(audio, audioFrequencies):
                mono = (6000 * np.sin(2 * np.pi * freq * t)).astype(np.int16)
                frame = av.AudioFrame.from_ndarray(np.repeat(mono, 2)[None, :], format="s16", layout="stereo")
                frame.sample_rate = AUDIO_RATE
                out.mux(stream.encode(frame))
        for stream in [video, *audio]:
            out.mux(stream.encode(None))
    return path


def yuvFrame(width: int, height: int, luma: int = 16, chroma: int = 128) -> bytes:
    """Return one planar YUV 4:2:0 frame of a single colour."""
    return bytes([luma]) * (width * height) + bytes([chroma]) * (width * height // 2)
