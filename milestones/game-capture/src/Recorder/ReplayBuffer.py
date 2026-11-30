"""Single-window, constant-rate video history. Public commands run on the UI thread."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4

from .MediaTools import isolated_process_options, media_tool, start_capture_process
from .WindowRecorder import window_input


FPS = 30
SEGMENT_SECONDS = 2
SEGMENT_FRAMES = FPS * SEGMENT_SECONDS
MIN_FREE = 512 * 1024 * 1024


@dataclass(frozen=True)
class Interval:
    first: int
    end: int  # exclusive
    name: str

    @property
    def first_segment(self):
        return self.first // SEGMENT_FRAMES

    @property
    def last_segment(self):
        return (self.end - 1) // SEGMENT_FRAMES


class ReplayBuffer:
    def __init__(self, root, clip_seconds=30, history_seconds=3600):
        if not 0 < clip_seconds <= history_seconds <= 7200:
            raise ValueError("Replay length must fit within a history of at most two hours.")
        self.root = Path(root).resolve()
        self.clip_seconds = clip_seconds
        self.history_frames = history_seconds * FPS
        self.ffmpeg = media_tool("ffmpeg")
        self.ffprobe = media_tool("ffprobe")
        self.process = None
        self._reader = None
        self._frames = 0
        self._lock = threading.Lock()
        self._first_kept = 0
        self._pending = []
        self._running = {}
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="replay-save")
        self._space_check = 0
        self.failed_saves = 0

    @property
    def frames(self):
        with self._lock:
            return self._frames

    def start(self, window_id, backend="gdi"):
        self.start_input(window_input(window_id, sys.platform, os.getenv("DISPLAY"), backend))

    def start_input(self, source):
        if self.process is not None or self._reader is not None:
            raise RuntimeError("This replay session has already been started.")
        self.root.mkdir(parents=True, exist_ok=True)
        self._check_space()
        self.session = Path(tempfile.mkdtemp(prefix="session-", dir=self.root))
        self.cache = self.session / "buffer"
        self.cache.mkdir()
        self.log = self.session / "capture.log"
        # Normalize the timeline to a strict 30 fps before encoding. Fixed closed
        # GOPs put frame 60*n at the start of segment n, including after input jitter.
        command = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostats",
            "-stats_period", "0.03", "-progress", "pipe:1", "-n", *source,
            "-map", "0:v:0", "-an", "-vf",
            "setpts=PTS-STARTPTS,fps=30,pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
            "-pix_fmt", "yuv420p", "-b:v", "8M", "-g", str(SEGMENT_FRAMES),
            "-keyint_min", str(SEGMENT_FRAMES), "-sc_threshold", "0", "-bf", "0",
            "-flags", "+cgop", "-f", "segment", "-segment_time", str(SEGMENT_SECONDS),
            "-segment_format", "matroska", "-reset_timestamps", "1", "part-%08d.mkv",
        ]
        with self.log.open("wb") as log:
            self.process = start_capture_process(
                command, cwd=self.cache, stdout=subprocess.PIPE, stderr=log)
        self._reader = threading.Thread(target=self._read_progress, args=(self.process.stdout,))
        self._reader.start()

    def _read_progress(self, stream):
        with stream:
            for line in stream:
                key, _, value = line.partition(b"=")
                if key == b"frame" and value.strip().isdigit():
                    with self._lock:
                        self._frames = int(value)

    def _check_space(self):
        if shutil.disk_usage(self.root).free < MIN_FREE:
            raise RuntimeError(f"Buffer volume has less than 512 MiB free: {self.root}")
        self._space_check = time.monotonic()

    def request_save(self):
        if self.process is None or not self.frames:
            raise ValueError("Waiting for the first recorded frame.")
        if len(self._pending) + len(self._running) >= 8:
            raise ValueError("Eight replay saves are pending. Try again after a save completes.")
        end = self.frames
        first = max(self._first_kept * SEGMENT_FRAMES, end - self.clip_seconds * FPS)
        interval = Interval(first, end, "clip-" + uuid4().hex)
        self._pending.append(interval)
        return interval

    def _part(self, index):
        return self.cache / f"part-{index:08d}.mkv"

    def service(self, sealed=False):
        """Return completed saves or errors. A closed segment can be pinned immediately."""
        messages = []
        if self.process is None:
            return messages
        for interval, future in list(self._running.items()):
            if future.done():
                del self._running[interval]
                try:
                    output = future.result()
                    seconds = (interval.end - interval.first) / FPS
                    messages.append(f"Saved {seconds:.2f}s to {output}")
                except Exception as exc:
                    self.failed_saves += 1
                    messages.append(f"Save failed: {exc}")
        for interval in list(self._pending):
            # The segment muxer closes the previous file before opening its successor.
            if sealed or self._part(interval.last_segment + 1).exists():
                self._running[interval] = self._executor.submit(self._assemble, interval)
                self._pending.remove(interval)

        expire_before = max(0, self.frames - self.history_frames) // SEGMENT_FRAMES
        for interval in (*self._pending, *self._running):
            expire_before = min(expire_before, interval.first_segment)
        while self._first_kept < expire_before:
            self._part(self._first_kept).unlink()
            self._first_kept += 1
        if not sealed and time.monotonic() - self._space_check > 1:
            self._check_space()
        return messages

    def _assemble(self, interval):
        # All names in the concat file are generated relative to this private cache.
        manifest = self.cache / (interval.name + ".ffconcat")
        clips = self.root / "clips"
        clips.mkdir(exist_ok=True)
        partial = clips / (interval.name + ".partial.mkv")
        output = clips / (interval.name + ".mkv")
        offset = interval.first - interval.first_segment * SEGMENT_FRAMES
        count = interval.end - interval.first
        try:
            manifest.write_text("ffconcat version 1.0\n" + "".join(
                f"file '{self._part(i).name}'\n"
                for i in range(interval.first_segment, interval.last_segment + 1)), encoding="ascii")
            command = [
                self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
                "-xerror", "-f", "concat", "-safe", "1", "-i", str(manifest),
                "-vf", f"trim=start_frame={offset}:end_frame={offset+count},settb=1/{FPS},setpts=N",
                "-r", str(FPS), "-fps_mode", "cfr", "-an", "-c:v", "libx264",
                "-preset", "veryfast", "-crf", "18",
                "-pix_fmt", "yuv420p", str(partial)]
            result = subprocess.run(command, capture_output=True, timeout=300, **isolated_process_options())
            if result.returncode:
                raise RuntimeError(result.stderr.decode(errors="replace").strip() or "FFmpeg save failed.")
            probe = subprocess.run([
                self.ffprobe, "-v", "error", "-select_streams", "v:0", "-count_packets",
                "-show_entries", "stream=nb_read_packets:format=duration", "-of", "json",
                str(partial)], capture_output=True, timeout=60, **isolated_process_options())
            if probe.returncode:
                raise RuntimeError("Could not probe the replay.")
            metadata = json.loads(probe.stdout)
            packets = int(metadata["streams"][0]["nb_read_packets"])
            duration = float(metadata["format"]["duration"])
            if packets != count or abs(duration - count / FPS) > 0.002:
                raise RuntimeError(f"Replay verification failed: {packets} packets, {duration}s. "
                                   f"Expected {count} frames at {FPS} fps.")
            partial.rename(output)
            return output
        finally:
            partial.unlink(missing_ok=True)
            manifest.unlink(missing_ok=True)

    def finish(self):
        """Flush the open tail, drain accepted saves, then release this session's cache."""
        process = self.process
        messages = []
        if process is None:
            return messages
        try:
            if process.poll() is None:
                try:
                    process.stdin.write(b"q\n")
                    process.stdin.flush()
                except (BrokenPipeError, OSError):
                    pass
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise RuntimeError(f"Capture timed out. Session retained at {self.session}")
            self._reader.join()
            if process.returncode:
                raise RuntimeError(f"Capture failed. Inspect {self.log}. "
                                   f"{len(self._pending)} queued save(s) could not be finalized.")
            messages.extend(self.service(sealed=True))
            self._executor.shutdown(wait=True)
            messages.extend(self.service(sealed=True))
            if not self.failed_saves:
                shutil.rmtree(self.cache)
                if self.log.stat().st_size == 0:
                    self.log.unlink()
                    self.session.rmdir()
            return messages
        finally:
            self._executor.shutdown(wait=True)
            process.stdin.close()
            self._reader.join()
            self.process = None
