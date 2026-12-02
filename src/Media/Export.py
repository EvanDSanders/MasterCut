"""Trim and export a clip with selected audio tracks. Qt-free."""

from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable, Optional

import av
import numpy as np

from src.Media.Audio import AudioStreamData, TrackSettings, gainEnvelope

FORMATS: dict[str, str] = {".mp4": "mp4", ".mkv": "matroska", ".mov": "mov", ".gif": "gif"}
"""Supported output extensions -> FFmpeg muxer name."""

AUDIO_FRAME: int = 1024
"""Samples per audio chunk fed to the AAC encoder."""


@dataclass
class ExportTrack:
    """One audio track to write to the output.

    Attributes:
        data: Decoded audio.
        settings: Volume breaks and values to bake into the output.
        name: Stream title to write.
    """

    data: AudioStreamData
    settings: TrackSettings = field(default_factory=TrackSettings)
    name: str = ""


class _AudioWriter:
    """Encodes one trimmed, gain-adjusted track into an output stream."""

    def __init__(self, out: "av.container.OutputContainer", track: ExportTrack, startMs: int, endMs: int) -> None:
        """Create the stream and cut the sample range.

        Args:
            out: Output container.
            track: Track to write.
            startMs: Clip start in milliseconds.
            endMs: Clip end in milliseconds.
        """
        rate: int = track.data.sampleRate
        self.track: ExportTrack = track
        self.rate: int = rate
        self.first: int = int(startMs * rate / 1000)
        self.last: int = min(int(endMs * rate / 1000), len(track.data.samples))
        self.pos: int = self.first
        self.stream = out.add_stream("aac", rate=rate, layout="stereo")
        if track.name:
            self.stream.metadata["title"] = track.name
            self.stream.metadata["handler_name"] = track.name
        self.resampler = av.AudioResampler(format="fltp", layout="stereo", rate=rate, frame_size=AUDIO_FRAME)

    def feedUntil(self, out: "av.container.OutputContainer", seconds: float) -> None:
        """Encode audio up to a clip-relative time.

        Args:
            out: Output container.
            seconds: Clip-relative time to reach, in seconds.
        """
        target: int = min(self.last, self.first + int(seconds * self.rate))
        while self.pos < target:
            count: int = min(AUDIO_FRAME, self.last - self.pos)
            chunk: np.ndarray = self.track.data.samples[self.pos : self.pos + count].astype(np.float32)
            s: TrackSettings = self.track.settings
            chunk *= gainEnvelope(s.breaksMs, s.volumes, self.pos, count, self.rate)[:, None]
            frame = av.AudioFrame.from_ndarray(
                np.clip(chunk, -32768, 32767).astype(np.int16).reshape(1, -1), format="s16", layout="stereo"
            )
            frame.sample_rate = self.rate
            frame.pts = self.pos - self.first
            frame.time_base = Fraction(1, self.rate)
            self._encode(out, self.resampler.resample(frame))
            self.pos += count

    def finish(self, out: "av.container.OutputContainer") -> None:
        """Drain the resampler and encoder.

        Args:
            out: Output container.
        """
        self.feedUntil(out, (self.last - self.first) / self.rate)
        self._encode(out, self.resampler.resample(None))
        out.mux(self.stream.encode(None))

    def _encode(self, out: "av.container.OutputContainer", frames: list) -> None:
        """Encode frames and mux the packets.

        Args:
            out: Output container.
            frames: Resampled audio frames.
        """
        for frame in frames:
            out.mux(self.stream.encode(frame))


def exportClip(
    source: str,
    dest: str,
    startMs: int,
    endMs: int,
    tracks: list[ExportTrack],
    progress: Optional[Callable[[float], None]] = None,
    metadata: Optional[dict[str, str]] = None,
) -> None:
    """Write ``[startMs, endMs)`` of ``source`` to ``dest``.

    Video is re-encoded to H.264 (GIF for ``.gif``). Each track becomes its own
    AAC stream with its volume envelope applied. GIF output has no audio.

    Args:
        source: Input media path. It is only read.
        dest: Output path; its extension selects the container.
        startMs: Clip start in milliseconds.
        endMs: Clip end in milliseconds.
        tracks: Audio tracks to include.
        progress: Called with a 0..1 fraction while encoding.
        metadata: Container tags to write, e.g. the clip information.

    Raises:
        ValueError: If the range is empty or the extension is unsupported.
    """
    ext: str = Path(dest).suffix.lower()
    if ext not in FORMATS:
        raise ValueError(f"Unsupported export format '{ext}'.")
    if endMs <= startMs:
        raise ValueError("Export range is empty.")
    output = Path(dest)
    if Path(source).resolve() == output.resolve() or (output.exists() and output.samefile(source)):
        raise ValueError("Choose a different export destination to preserve the source. Use Save to replace a managed clip.")
    with TemporaryDirectory(prefix=".mastercut-export-", dir=output.parent) as staging:
        partial = Path(staging) / ("export" + ext)
        _encode(source, str(partial), ext, startMs, endMs, tracks, progress, metadata)
        partial.replace(output)
    if progress is not None:
        progress(1.0)


def _encode(source, dest, ext, startMs, endMs, tracks, progress, metadata):
    isGif = ext == ".gif"
    with av.open(source) as inp, av.open(dest, "w", format=FORMATS[ext]) as out:
        if metadata:
            out.metadata.update(metadata)
        vin = inp.streams.video[0]
        fps: Fraction = Fraction(vin.average_rate or 30).limit_denominator(1000)
        width: int = vin.codec_context.width & ~1
        height: int = vin.codec_context.height & ~1
        vout = out.add_stream("gif" if isGif else "libx264", rate=fps)
        vout.width, vout.height = width, height
        vout.pix_fmt = "rgb8" if isGif else "yuv420p"
        if not isGif:
            vout.options = {"crf": "18", "preset": "veryfast"}
        writers: list[_AudioWriter] = [] if isGif else [_AudioWriter(out, t, startMs, endMs) for t in tracks]

        inp.seek(int(startMs * 1000), backward=True)
        span: float = (endMs - startMs) / 1000
        lastPts: int = -1
        for frame in inp.decode(vin):
            if frame.pts is None:
                continue
            seconds: float = float(frame.pts * vin.time_base) - startMs / 1000
            if seconds < -0.5 / float(fps):
                continue
            if seconds >= span:
                break
            pts: int = max(lastPts + 1, round(seconds * float(fps)))
            lastPts = pts
            image = frame.reformat(width=width, height=height, format=vout.pix_fmt)
            image.pts = pts
            image.time_base = Fraction(1) / fps
            out.mux(vout.encode(image))
            for w in writers:
                w.feedUntil(out, seconds + 0.25)
            if progress is not None:
                progress(min(1.0, max(0.0, seconds / span)))
        if lastPts < 0:
            raise ValueError("The selected range contains no video frames.")
        out.mux(vout.encode(None))
        for w in writers:
            w.finish(out)
