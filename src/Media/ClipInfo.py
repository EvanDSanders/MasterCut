"""Clip metadata stored inside the clip's MKV file. Qt-free."""

import json
import os
import secrets
import string
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, Optional

import av
from pydantic import BaseModel, ConfigDict, Field, ValidationError

TAG: str = "MASTERCUT"
"""Name of the global MKV tag that holds the ``ClipInfo`` JSON."""

ID_LENGTH: int = 6
ID_ALPHABET: str = string.ascii_uppercase + string.digits
INFO_VERSION: int = 1

SourceKind = Literal["window", "desktop"]


class AppSpan(BaseModel):
    """A stretch of a clip during which one game was the recorded window.

    Attributes:
        game: Name of the window setting that matched.
        start_s: Start, in seconds from the beginning of the clip.
        end_s: End, in seconds from the beginning of the clip.
    """

    game: str
    start_s: float = Field(ge=0)
    end_s: float = Field(ge=0)


class TimeSpan(BaseModel):
    """A stretch of a clip, in seconds from the beginning of the clip.

    Attributes:
        start_s: Start.
        end_s: End.
    """

    start_s: float = Field(ge=0)
    end_s: float = Field(ge=0)


class AudioTrackInfo(BaseModel):
    """One audio track of a clip and when its device was connected.

    Attributes:
        name: Track title.
        connected: Spans during which a device was connected and recorded. Outside
            them the track holds silence. Empty means the track never had audio.
    """

    name: str
    connected: list[TimeSpan] = Field(default_factory=list)

    @property
    def everConnected(self) -> bool:
        """True if a device was connected at some point in the clip."""
        return any(span.end_s > span.start_s for span in self.connected)

    def gaps(self, duration_s: float, nominal_s: Optional[float] = None) -> list[TimeSpan]:
        """Return the spans with no device connected.

        Args:
            duration_s: Actual length of the media in seconds.
            nominal_s: The clip length the spans were recorded against. The media is
                usually a little longer (chunks are cut at keyframes), so a span that
                reaches the nominal end is taken to reach the real end.

        Returns:
            The complement of ``connected`` within ``0..duration_s``, in order.
        """
        gaps: list[TimeSpan] = []
        cursor: float = 0.0
        spans: list[TimeSpan] = [
            TimeSpan(start_s=s.start_s, end_s=duration_s) if nominal_s is not None and s.end_s >= nominal_s - 0.05 else s
            for s in self.connected
        ]
        for span in sorted(spans, key=lambda s: s.start_s):
            if span.start_s > cursor:
                gaps.append(TimeSpan(start_s=cursor, end_s=span.start_s))
            cursor = max(cursor, span.end_s)
        if cursor < duration_s:
            gaps.append(TimeSpan(start_s=cursor, end_s=duration_s))
        return gaps


class ClipInfo(BaseModel):
    """Everything known about one clip. Stored as JSON in the clip's metadata.

    Attributes:
        version: Schema version.
        id: Six character clip ID, also part of the file name.
        name: User-editable display name.
        start: UTC time of the first frame.
        created: UTC time of the last frame (when the clip's footage ends).
        duration_s: Clip length in seconds.
        game: Main game: the one recorded at the end of the clip.
        spans: Games recorded during the clip, in order, with clip-relative times.
        other_detected: Games that were detected during the clip but not recorded.
        audio: The audio tracks in stream order, each with the spans its device was connected.
        source: ``window`` for a game window, ``desktop`` for a display.
        width: Video width in pixels.
        height: Video height in pixels.
        fps: Frame rate.
        bitrate_mbps: Nominal video bitrate in Mb/s.
        thumbnail: File name of the clip's JPEG thumbnail, stored next to the clip; None if it has none.
        app_version: Name of the program that wrote the clip.
    """

    model_config = ConfigDict(extra="ignore")

    version: int = INFO_VERSION
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    start: datetime
    created: datetime
    duration_s: float = Field(ge=0)
    game: str = Field(min_length=1)
    spans: list[AppSpan] = Field(default_factory=list)
    other_detected: list[str] = Field(default_factory=list)
    audio: list[AudioTrackInfo] = Field(default_factory=list)
    source: SourceKind = "window"
    width: int = 0
    height: int = 0
    fps: int = 0
    bitrate_mbps: int = 0
    thumbnail: Optional[str] = None
    app_version: str = "MasterCut"

    def thumbnailPath(self, clip: Path) -> Optional[Path]:
        """Return the thumbnail file of a clip.

        Args:
            clip: The clip file the thumbnail sits next to.

        Returns:
            The path, or None if the clip has no thumbnail or the file is missing.
        """
        if not self.thumbnail:
            return None
        path: Path = clip.with_name(self.thumbnail)
        return path if path.is_file() else None

    @property
    def audio_tracks(self) -> list[str]:
        """Audio track names in stream order."""
        return [track.name for track in self.audio]

    def mixedAudio(self) -> "ClipInfo":
        """Return metadata for a single mixed stream, connected when any selected source was connected.

        Merge overlapping source spans so reopening an export displays the actual
        mixed track rather than stale per-source tracks or false device gaps.
        """
        if not self.audio:
            return self.model_copy()
        spans: list[TimeSpan] = []
        for span in sorted((s for t in self.audio for s in t.connected), key=lambda s: s.start_s):
            if spans and span.start_s <= spans[-1].end_s:
                spans[-1].end_s = max(spans[-1].end_s, span.end_s)
            else:
                spans.append(span.model_copy())
        return self.model_copy(update={"audio": [AudioTrackInfo(name="Mix", connected=spans)]})

    def trimmed(self, startMs: int, endMs: int, keep: list[int], name: str, clipId: Optional[str] = None) -> "ClipInfo":
        """Return the metadata of the sub-clip ``[startMs, endMs)`` that keeps only some audio tracks.

        Args:
            startMs: Start within this clip, in ms.
            endMs: End within this clip, in ms.
            keep: Indexes of the audio tracks that are kept, in output order.
            name: Name of the new clip.
            clipId: ID of the new clip; this clip's ID if None.

        Returns:
            The new metadata with game spans and device connections cut and shifted to the region.
        """
        low: float = startMs / 1000
        high: float = endMs / 1000
        spans: list[AppSpan] = [
            AppSpan(game=s.game, start_s=max(s.start_s, low) - low, end_s=min(s.end_s, high) - low)
            for s in self.spans
            if min(s.end_s, high) > max(s.start_s, low)
        ]
        game: str = spans[-1].game if spans else self.game
        recorded: set[str] = {s.game for s in spans} | {game}
        tracks: list[AudioTrackInfo] = []
        for index in keep:
            if index >= len(self.audio):
                continue
            source: AudioTrackInfo = self.audio[index]
            tracks.append(
                AudioTrackInfo(
                    name=source.name,
                    connected=[
                        TimeSpan(start_s=max(c.start_s, low) - low, end_s=min(c.end_s, high) - low)
                        for c in source.connected
                        if min(c.end_s, high) > max(c.start_s, low)
                    ],
                )
            )
        start: datetime = self.start + timedelta(seconds=low)
        return self.model_copy(
            update={
                "id": clipId or self.id,
                "name": name,
                "start": start,
                "created": start + timedelta(seconds=high - low),
                "duration_s": high - low,
                "game": game,
                "spans": spans,
                "other_detected": [g for g in self.other_detected if g not in recorded],
                "audio": tracks,
                "thumbnail": None,
            }
        )

    @property
    def games(self) -> list[str]:
        """Every game in the clip: the recorded ones in order, then the merely detected ones."""
        games: list[str] = []
        for name in [s.game for s in self.spans] + [self.game] + self.other_detected:
            if name not in games:
                games.append(name)
        return games


def newClipId(root: Path) -> str:
    """Create a clip ID that no clip under ``root`` uses.

    Args:
        root: Folder searched recursively for ``Clip<ID>.mkv`` files.

    Returns:
        A random ``ID_LENGTH`` character ID of capitals and digits.
    """
    while True:
        clipId: str = "".join(secrets.choice(ID_ALPHABET) for _ in range(ID_LENGTH))
        if not any(root.glob(f"**/Clip{clipId}.*")):
            return clipId


def metadataTags(info: ClipInfo) -> dict[str, str]:
    """Return the container tags that store ``info``: the JSON tag and the title.

    Args:
        info: Metadata to store.
    """
    return {TAG: info.model_dump_json(), "title": info.name}


def metadataArgs(info: ClipInfo) -> list[str]:
    """Return the ffmpeg arguments that write ``info`` as the global tag.

    Args:
        info: Metadata to store.

    Returns:
        ``["-metadata", "MASTERCUT=<json>", "-metadata", "title=<name>"]``.
    """
    arguments: list[str] = []
    for key, value in metadataTags(info).items():
        arguments += ["-metadata", f"{key}={value}"]
    return arguments


def readInfo(path: Path) -> Optional[ClipInfo]:
    """Read the clip metadata from a file.

    Args:
        path: Clip file.

    Returns:
        The metadata, or None if the file has none or it is invalid.
    """
    try:
        with av.open(str(path)) as container:
            tags: dict[str, str] = {k.upper(): v for k, v in container.metadata.items()}
        return ClipInfo.model_validate(json.loads(tags[TAG]))
    except (KeyError, ValueError, ValidationError, av.error.FFmpegError, OSError):
        return None


def writeInfo(path: Path, info: ClipInfo) -> None:
    """Replace the clip metadata in a file without re-encoding it.

    The file is remuxed to a temporary file next to it, which then replaces it.

    Args:
        path: Clip file to update.
        info: Metadata to store.

    Raises:
        RuntimeError: If ffmpeg fails. The original file is left untouched.
    """
    tmp: Path = path.with_name(path.stem + ".part" + path.suffix)
    command: list[str] = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(path),
        "-map", "0", "-c", "copy", *metadataArgs(info), str(tmp),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(result.stderr.strip() or "ffmpeg failed")
    os.replace(tmp, path)
