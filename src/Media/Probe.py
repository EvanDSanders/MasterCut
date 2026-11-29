"""Media file inspection. Qt-free."""

from dataclasses import dataclass, field

import av


@dataclass
class MediaInfo:
    """Summary of a media file.

    Attributes:
        durationMs: Length in milliseconds.
        fps: Video frame rate, 30.0 if unknown.
        width: Video width in pixels.
        height: Video height in pixels.
        audioNames: Title of each audio stream; empty string where unknown.
    """

    durationMs: int
    fps: float
    width: int
    height: int
    audioNames: list[str] = field(default_factory=list)


def probe(path: str) -> MediaInfo:
    """Read duration, video size and audio stream names.

    Args:
        path: Media file path.

    Returns:
        The file summary.

    Raises:
        ValueError: If the file has no video stream.
        av.error.FFmpegError: If the file cannot be opened.
    """
    with av.open(path) as container:
        if not container.streams.video:
            raise ValueError("File has no video stream.")
        video = container.streams.video[0]
        duration: int = int(container.duration / 1000) if container.duration else 0
        if duration <= 0 and video.duration and video.time_base:
            duration = int(float(video.duration * video.time_base) * 1000)
        names: list[str] = [str(s.metadata.get("title") or s.metadata.get("handler_name") or "") for s in container.streams.audio]
        return MediaInfo(
            durationMs=duration,
            fps=float(video.average_rate) if video.average_rate else 30.0,
            width=video.codec_context.width,
            height=video.codec_context.height,
            audioNames=names,
        )
