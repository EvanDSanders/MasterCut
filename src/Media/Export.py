"""Probe an original and export a new, frame-trimmed MP4 with selected tracks."""
from dataclasses import dataclass
import json
import math
from pathlib import Path
import subprocess
import tempfile

from src.Recorder.MediaTools import isolated_process_options, media_tool


@dataclass(frozen=True)
class MediaInfo:
    duration: float
    audio: tuple


def probe(path):
    result = subprocess.run([media_tool("ffprobe"), "-v", "error", "-show_streams", "-show_format",
                             "-of", "json", str(Path(path).resolve())], capture_output=True,
                            timeout=30, **isolated_process_options())
    if result.returncode:
        raise ValueError("Could not open media: " + result.stderr.decode(errors="replace")[-500:])
    info = json.loads(result.stdout)
    if not any(s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
               for s in info["streams"]):
        raise ValueError("The file has no video.")
    duration = float(info["format"].get("duration", 0))
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("The file has no readable duration.")
    tracks = tuple(s.get("tags", {}).get("title") or s.get("tags", {}).get("handler_name") or f"Audio {n + 1}"
                   for n, s in enumerate(s for s in info["streams"] if s["codec_type"] == "audio"))
    return MediaInfo(duration, tracks)


def export_mp4(source, output, start, end, tracks=()):
    source, output = Path(source).resolve(), Path(output).resolve()
    info = probe(source)
    if not (0 <= start < end <= info.duration + 0.001):
        raise ValueError("Set the end after the start, within the clip duration.")
    if output.suffix.lower() != ".mp4" or output == source or output.exists():
        raise ValueError("Choose a new .mp4 filename. Existing files are preserved.")
    if len(set(tracks)) != len(tracks) or any(i not in range(len(info.audio)) for i in tracks):
        raise ValueError("Invalid audio track selection.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".mastercut-export-", dir=output.parent) as temp:
        partial = Path(temp) / "export.mp4"
        args = [media_tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-xerror",
                "-ss", str(start), "-i", str(source), "-t", str(end-start), "-map", "0:V:0"]
        for n, i in enumerate(tracks):
            args += ["-map", f"0:a:{i}", f"-metadata:s:a:{n}", f"handler_name={info.audio[i]}"]
        args += ["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(partial)]
        result = subprocess.run(args, capture_output=True, timeout=max(120, int(end-start)*8),
                                **isolated_process_options())
        if result.returncode:
            raise RuntimeError("Export failed: " + result.stderr.decode(errors="replace")[-1000:])
        checked = probe(partial)
        if len(checked.audio) != len(tracks):
            raise RuntimeError("Exported audio track count differs from the selection.")
        # Reserve the user's requested name exclusively, including on non-NTFS filesystems.
        with output.open("xb"):
            pass
        try:
            partial.replace(output)
        except OSError:
            output.unlink(missing_ok=True)
            raise
    return output
