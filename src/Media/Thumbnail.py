"""Clip thumbnails. Qt-free."""

import subprocess
from pathlib import Path

import av
import numpy as np

GRID: int = 5
"""Blank check samples ``GRID x GRID`` pixels."""


def isBlank(source: Path) -> bool:
    """Tell whether the first frame of a video is blank.

    Samples ``GRID x GRID`` pixels evenly across the frame, corners included.

    Args:
        source: Video file.

    Returns:
        True if every sampled pixel is 0 in every channel, or the frame cannot be decoded.
    """
    try:
        with av.open(str(source)) as container:
            frame = next(container.decode(video=0))
            pixels: np.ndarray = frame.to_ndarray(format="rgb24")
    except (av.error.FFmpegError, StopIteration, OSError):
        return True
    rows = np.linspace(0, pixels.shape[0] - 1, GRID).round().astype(int)
    columns = np.linspace(0, pixels.shape[1] - 1, GRID).round().astype(int)
    return not pixels[np.ix_(rows, columns)].any()


def pickSource(sources: list[Path]) -> Path:
    """Choose the video to take the thumbnail from: the middle one, or a non-blank one near it.

    A clip taken early in a recording can start with blank footage. The middle video is tried first, then
    the ones after it up to the end, then the ones before it, back to the start.

    Args:
        sources: Videos in clip order. Must not be empty.

    Returns:
        The first with a non-blank first frame, or the middle one if all are blank.
    """
    middle: int = len(sources) // 2
    order: list[int] = [*range(middle, len(sources)), *range(middle - 1, -1, -1)]
    for index in order:
        if not isBlank(sources[index]):
            return sources[index]
    return sources[middle]


def makeThumbnail(source: Path, dest: Path, height: int) -> None:
    """Write the first frame of a video as a JPEG scaled to ``height``.

    The frame is never scaled up: if the video is shorter than ``height`` it keeps its own height.

    Args:
        source: Video file.
        dest: JPEG file to write.
        height: Wanted height in pixels.

    Raises:
        RuntimeError: If ffmpeg fails or writes nothing. No partial file is left behind.
    """
    tmp: Path = dest.with_name(dest.stem + ".part" + dest.suffix)
    command: list[str] = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
        "-frames:v", "1", "-an", "-vf", f"scale=-2:min({height}\\,ih)", "-q:v", "3", str(tmp),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0 or not tmp.exists():
        tmp.unlink(missing_ok=True)
        raise RuntimeError(result.stderr.strip() or "ffmpeg wrote no thumbnail")
    tmp.replace(dest)
