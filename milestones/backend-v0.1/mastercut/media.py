from pathlib import Path
import json
import math
import subprocess
import uuid


class MediaService:
    def __init__(self, settings, storage):
        self.settings, self.storage = settings, storage

    def probe(self, source):
        source = Path(source).resolve(strict=True)
        result = subprocess.run([self.settings.ffprobe, "-v", "error", "-show_format",
                                 "-show_streams", "-of", "json", str(source)],
                                capture_output=True, text=True, timeout=30, check=True)
        return json.loads(result.stdout)

    def export(self, source, start=None, end=None, audio_tracks=None):
        """Remux a whole file, or re-encode an accurate trim, into a new MP4."""
        source = Path(source).resolve(strict=True)
        info = self.probe(source)
        duration = float(info["format"]["duration"])
        trimming = start is not None or end is not None
        start = 0.0 if start is None else float(start)
        end = duration if end is None else float(end)
        if not all(math.isfinite(n) for n in (start, end, duration)) or not 0 <= start < end <= duration:
            raise ValueError("Trim must satisfy 0 <= start < end <= media duration")
        available = [s for s in info["streams"] if s["codec_type"] == "audio"]
        if audio_tracks is not None and any(type(i) is not int or not 0 <= i < len(available) for i in audio_tracks):
            raise ValueError("Audio track index is out of range")
        self.storage.check_space()
        output = self.storage.inside(self.storage.exports / f"{uuid.uuid4().hex}.mp4")
        temp = output.with_suffix(".partial.mp4")
        args = [self.settings.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n", "-i", str(source)]
        if trimming:
            args += ["-ss", str(start), "-t", str(end - start)]
        args += ["-map", "0:v:0"]
        if audio_tracks is None:
            args += ["-map", "0:a?"]
        else:
            for track in dict.fromkeys(audio_tracks):
                args += ["-map", f"0:a:{track}"]
        args += (["-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac"]
                 if trimming else ["-c", "copy"])
        args += ["-movflags", "+faststart", str(temp)]
        try:
            result = subprocess.run(args, capture_output=True, text=True, timeout=3600)
            if result.returncode:
                raise RuntimeError(f"FFmpeg export failed: {result.stderr[-2000:]}")
            temp.rename(output)
            return self.storage.register(output, kind="export")
        finally:
            temp.unlink(missing_ok=True)
