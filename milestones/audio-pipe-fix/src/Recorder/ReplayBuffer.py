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
        self.with_audio = False

    @property
    def frames(self):
        with self._lock:
            return self._frames

    def start(self, window_id, backend="gdi", game_audio=None):
        video = window_input(window_id, sys.platform, os.getenv("DISPLAY"), backend)
        if not game_audio:
            self.start_input(video)
            return
        pid, executable = game_audio
        if not pid or not executable or "," in executable:
            raise ValueError("Game audio requires one identifiable game process.")
        path = r"\\.\pipe\mastercut-" + uuid4().hex
        audio = ["-thread_queue_size", "128", "-use_wallclock_as_timestamps", "1",
                 "-isync", "0", "-probesize", "32", "-analyzeduration", "0",
                 "-f", "s16le", "-ar", "48000", "-ac", "2", "-i", path]
        video = ["-thread_queue_size", "128", "-use_wallclock_as_timestamps", "1", *video]
        self.start_input(video, audio, (path, pid, executable))

    def start_input(self, source, audio_source=None, pipe_config=None):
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
        self.with_audio = audio_source is not None
        audio_options = ["-map", "1:a:0", "-af",
                         "asetpts=STARTPTS+N/SR/TB,aresample=48000:first_pts=0,asetnsamples=n=1600:p=1",
                         "-ac", "2", "-c:a", "pcm_s16le"] if self.with_audio else ["-an"]
        command = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostats",
            "-stats_period", "0.03", "-progress", "pipe:1", "-n", *source, *(audio_source or []),
            "-map", "0:v:0", *audio_options, "-vf",
            "setpts=PTS-STARTPTS,fps=30,pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
            "-pix_fmt", "yuv420p", "-b:v", "8M", "-g", str(SEGMENT_FRAMES),
            "-keyint_min", str(SEGMENT_FRAMES), "-sc_threshold", "0", "-bf", "0",
            "-flags", "+cgop", "-f", "segment", "-segment_time", str(SEGMENT_SECONDS),
            "-segment_format", "matroska", "-reset_timestamps", "1", "part-%08d.mkv",
        ]
        env = os.environ.copy()
        env.pop("MASTERCUT_AUDIO_PIPE", None)
        if pipe_config:
            env["MASTERCUT_AUDIO_PIPE"] = json.dumps(pipe_config)
        with self.log.open("wb") as log:
            self.process = start_capture_process(
                command, cwd=self.cache, stdout=subprocess.PIPE, stderr=log, env=env)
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

    def request_save(self, history=False):
        if self.process is None or not self.frames:
            raise ValueError("Waiting for the first recorded frame.")
        if len(self._pending) + len(self._running) >= 8:
            raise ValueError("Eight replay saves are pending. Try again after a save completes.")
        end = self.frames
        length = self.history_frames if history else self.clip_seconds * FPS
        first = max(0, self._first_kept * SEGMENT_FRAMES, end - length)
        prefix = "history-" if history else "clip-"
        interval = Interval(first, end, prefix + uuid4().hex)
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
            audio_options = ["-an"]
            if self.with_audio:
                # Each capture packet spans one 30 fps video frame at 48 kHz.
                start = offset * 1600
                end = (offset + count) * 1600
                audio_options = ["-map", "0:a:0", "-af",
                                 f"atrim=start_sample={start}:end_sample={end},asetpts=N/SR/TB",
                                 "-c:a", "aac", "-b:a", "192k", "-metadata:s:a:0", "title=Game audio"]
            command = [
                self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
                "-xerror", "-f", "concat", "-safe", "1", "-i", str(manifest),
                "-map", "0:v:0", "-vf", f"trim=start_frame={offset}:end_frame={offset+count},settb=1/{FPS},setpts=N",
                "-r", str(FPS), "-fps_mode", "cfr", *audio_options, "-c:v", "libx264",
                "-preset", "veryfast", "-crf", "18",
                "-pix_fmt", "yuv420p", str(partial)]
            result = subprocess.run(command, capture_output=True, timeout=max(300, count / FPS * 5), **isolated_process_options())
            if result.returncode:
                raise RuntimeError(result.stderr.decode(errors="replace").strip() or "FFmpeg save failed.")
            probe = subprocess.run([
                self.ffprobe, "-v", "error", "-count_packets",
                "-show_entries", "stream=codec_type,codec_name,nb_read_packets,sample_rate,channels:format=duration", "-of", "json",
                str(partial)], capture_output=True, timeout=max(60, count / FPS), **isolated_process_options())
            if probe.returncode:
                raise RuntimeError("Could not probe the replay.")
            metadata = json.loads(probe.stdout)
            packets = int(metadata["streams"][0]["nb_read_packets"])
            duration = float(metadata["format"]["duration"])
            tolerance = 0.002
            if self.with_audio:
                streams = [s for s in metadata["streams"] if s["codec_type"] == "audio"]
                if (len(streams) != 1 or streams[0]["codec_name"] != "aac"
                        or streams[0]["sample_rate"] != "48000" or streams[0]["channels"] != 2
                        or abs(int(streams[0]["nb_read_packets"]) * 1024 - count * 1600) > 2048):
                    raise RuntimeError("Game audio track verification failed.")
                tolerance += 1024 / 48000  # AAC encoder priming
            if packets != count or abs(duration - count / FPS) > tolerance:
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
