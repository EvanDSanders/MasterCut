"""Single-window, constant-rate video history. Public commands run on the UI thread."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
from uuid import uuid4

from .MediaTools import isolated_process_options, media_tool, start_capture_process
from .WindowRecorder import isolated_window_input
from src.Media.ClipAssembler import assemble


FPS = 30
SEGMENT_SECONDS = 2
SEGMENT_FRAMES = FPS * SEGMENT_SECONDS
MIN_FREE = 512 * 1024 * 1024


@dataclass(frozen=True)
class Interval:
    first: int
    end: int  # exclusive
    name: str
    fps: int = FPS

    @property
    def first_segment(self):
        return self.first // (SEGMENT_SECONDS * self.fps)

    @property
    def last_segment(self):
        return (self.end - 1) // (SEGMENT_SECONDS * self.fps)


class ReplayBuffer:
    def __init__(self, root, clip_seconds=30, history_seconds=3600, profile=None):
        if not 0 < clip_seconds <= history_seconds <= 7200:
            raise ValueError("Replay length must fit within a history of at most two hours.")
        self.root = Path(root).resolve()
        self.clip_seconds = clip_seconds
        self.profile = profile
        self.fps = profile.fps if profile else FPS
        self.history_frames = history_seconds * self.fps
        self.tracks = ()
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
        video, env = isolated_window_input(window_id, backend, self.fps)
        if not game_audio:
            self.start_input(video, worker_env=env)
            return
        pid, executable = game_audio
        if not pid or not executable or "," in executable:
            raise ValueError("Game audio requires one identifiable game process.")
        path = r"\\.\pipe\mastercut-" + uuid4().hex
        audio = ["-thread_queue_size", "128", "-use_wallclock_as_timestamps", "1",
                 "-isync", "0", "-probesize", "32", "-analyzeduration", "0",
                 "-f", "s16le", "-ar", "48000", "-ac", "2", "-i", path]
        video = ["-thread_queue_size", "128", "-use_wallclock_as_timestamps", "1", *video]
        self.start_input(video, audio, (path, pid, executable), worker_env=env)

    def start_input(self, source, audio_source=None, pipe_config=None, *, extra_audio=(), track_names=None, worker_env=None):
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
        inputs = ([audio_source] if audio_source else []) + list(extra_audio)
        self.with_audio = bool(inputs)
        self.tracks = tuple(track_names if track_names is not None else ("Game audio",) * len(inputs))
        if len(self.tracks) != len(inputs):
            raise ValueError("Each audio input needs a track label.")
        samples = 48000 // self.fps
        audio_options = []
        for i, label in enumerate(self.tracks):
            audio_options.extend(["-map", f"{i+1}:a:0", f"-filter:a:{i}",
                                  f"asetpts=STARTPTS+N/SR/TB,aresample=48000:first_pts=0,asetnsamples=n={samples}:p=1",
                                  f"-metadata:s:a:{i}", f"title={label}"])
        if inputs:
            audio_options.extend(["-ac", "2", "-c:a", "pcm_s16le"])
        else:
            audio_options = ["-an"]
        filters = [f"setpts=PTS-STARTPTS", f"fps={self.fps}"]
        if self.profile:
            height = self.profile.height
            width = height * 16 // 9
            filters.extend([f"scale={width}:{height}:force_original_aspect_ratio=decrease",
                            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2", "setsar=1"])
        else:
            filters.append("pad=ceil(iw/2)*2:ceil(ih/2)*2")
        command = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostats",
            "-stats_period", "0.03", "-progress", "pipe:1", "-n", *source,
            *(option for args in inputs for option in args),
            "-map", "0:v:0", *audio_options, "-filter_threads", "2", "-vf", ",".join(filters),
            "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
            "-pix_fmt", "yuv420p", "-b:v", f"{self.profile.mbps if self.profile else 8}M",
            "-g", str(SEGMENT_SECONDS*self.fps), "-keyint_min", str(SEGMENT_SECONDS*self.fps),
            "-sc_threshold", "0", "-bf", "0", "-flags", "+cgop",
            "-f", "segment", "-segment_time", str(SEGMENT_SECONDS),
            "-segment_format", "matroska", "-reset_timestamps", "1", "part-%08d.mkv",
        ]
        env = os.environ.copy()
        env.pop("MASTERCUT_AUDIO_PIPE", None)
        env.pop("MASTERCUT_XPIXMAP", None)
        env.pop("MASTERCUT_PULSE_STREAM", None)
        env.update(worker_env or {})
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
        reserve = self.profile.disk_reserve if self.profile else MIN_FREE
        if shutil.disk_usage(self.root).free < reserve:
            raise RuntimeError(f"Buffer volume has less than {reserve//(1024**2)} MiB free: {self.root}")
        self._space_check = time.monotonic()

    def request_save(self, history=False):
        if self.process is None or not self.frames:
            raise ValueError("Waiting for the first recorded frame.")
        if len(self._pending) + len(self._running) >= 8:
            raise ValueError("Eight replay saves are pending. Try again after a save completes.")
        end = self.frames
        length = self.history_frames if history else self.clip_seconds * self.fps
        first = max(0, self._first_kept * self.fps * SEGMENT_SECONDS, end - length)
        prefix = "history-" if history else "clip-"
        interval = Interval(first, end, prefix + uuid4().hex, self.fps)
        self._pending.append(interval)
        return interval

    def _part(self, index):
        return self.cache / f"part-{index:08d}.mkv"

    def service(self, sealed=False):
        """Return completed saves or errors. A closed segment can be pinned immediately."""
        messages = []
        if self.process is None and not sealed:
            return messages
        for interval, future in list(self._running.items()):
            if future.done():
                del self._running[interval]
                try:
                    output = future.result()
                    seconds = (interval.end - interval.first) / self.fps
                    messages.append(f"Saved {seconds:.2f}s to {output}")
                except Exception as exc:
                    self.failed_saves += 1
                    messages.append(f"Save failed: {exc}")
        for interval in list(self._pending):
            # The segment muxer closes the previous file before opening its successor.
            if sealed or self._part(interval.last_segment + 1).exists():
                self._running[interval] = self._executor.submit(self._assemble, interval)
                self._pending.remove(interval)

        expire_before = max(0, self.frames - self.history_frames) // (self.fps * SEGMENT_SECONDS)
        for interval in (*self._pending, *self._running):
            expire_before = min(expire_before, interval.first_segment)
        self.evict(expire_before)
        if not sealed and time.monotonic() - self._space_check > 1:
            self._check_space()
        return messages

    def evict(self, before_segment):
        while self._first_kept < before_segment:
            self._part(self._first_kept).unlink()
            self._first_kept += 1

    def _assemble(self, interval):
        output = self.root / "clips" / (interval.name + ".mkv")
        parts = [self._part(i) for i in range(interval.first_segment, interval.last_segment + 1)]
        return assemble(parts, self.cache, output, interval.first % (SEGMENT_SECONDS*self.fps),
                        interval.end-interval.first, self.fps, self.tracks)

    def seal(self):
        """Stop the worker, join progress reporting and leave its segments readable."""
        process = self.process
        if process is None:
            return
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
                raise RuntimeError(f"Capture failed. Inspect {self.log}")
        finally:
            process.stdin.close()
            self._reader.join()
            self.process = None

    def discard(self):
        self._executor.shutdown(wait=True)
        shutil.rmtree(self.cache)
        if self.log.stat().st_size == 0:
            self.log.unlink()
            self.session.rmdir()

    def finish(self):
        messages = []
        if self.process is None:
            return messages
        try:
            self.seal()
            messages.extend(self.service(sealed=True))
            self._executor.shutdown(wait=True)
            messages.extend(self.service(sealed=True))
            if not self.failed_saves:
                self.discard()
            return messages
        finally:
            self._executor.shutdown(wait=True)
