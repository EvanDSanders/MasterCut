"""An armed session's frame timeline, shared by buttons, hotkey and tray."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import re
import tempfile
import time
from uuid import uuid4

from src.Storage.SaveRecovery import SESSION_FILE, checked_path, mark_session, publish_intent, write_json
from .ReplayBuffer import ReplayBuffer, SEGMENT_SECONDS
from .Resources import memory_bytes


@dataclass
class Span:
    start: int
    app: str
    buffer: ReplayBuffer

    @property
    def end(self):
        return self.start + self.buffer.frames


@dataclass(frozen=True)
class Slice:
    span: Span
    first: int
    end: int


@dataclass
class Save:
    slices: list
    path: Path
    created: str
    intent: Path
    future: object = None


def app_folder(name):
    # Prefix also covers Windows device names (CON, NUL, etc.).
    return "App-" + (re.sub(r'[^\w .-]', "_", name)[:72].strip(" .") or "Unknown")


class Timeline:
    """Mutated by one controller. Workers only read immutable, pinned intervals."""

    def __init__(self, profile, library, manual=False, clips_dir=None):
        self.clips_dir = clips_dir
        self.profile = profile
        self.library = library
        self.manual = manual
        self.spans = []
        self.active = None
        self.jobs = []
        self.failed = False
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="clip-assembly")
        self.fps = profile.fps
        self.segment_size = self.fps * SEGMENT_SECONDS
        self.base = 0
        checked_path(profile.media_root)
        checked_path(profile.cache_root).mkdir(parents=True, exist_ok=True)
        self.cache = Path(tempfile.mkdtemp(prefix="mastercut-", dir=profile.cache_root))
        mark_session(self.cache, profile.media_root)
        self._space_check = 0

    @property
    def end(self):
        return self.spans[-1].end if self.spans else self.base

    @property
    def first(self):
        if self.manual:
            return self.base
        return max(self.base, self.end - self.profile.history_minutes*60*self.fps)

    def start(self, app, source, **audio):
        self.seal()
        buffer = ReplayBuffer(self.cache, self.profile.clip_seconds, self.profile.history_minutes*60,
                              profile=self.profile)
        span = Span(self.end, app, buffer)
        buffer.start_input(source, **audio)
        self.spans.append(span)
        self.active = span

    def seal(self):
        if self.active:
            span, self.active = self.active, None
            try:
                span.buffer.seal()
            except Exception:
                self.failed = True
                raise

    def save(self, first=None, end=None, history=False):
        if len(self.jobs) >= 2:
            raise ValueError("Two clips are being saved. Wait for one to finish.")
        end = self.end if end is None else end
        if self.end <= self.first:
            raise ValueError("Waiting for recorded frames.")
        if first is None:
            first = self.first if history else max(self.first, end - self.profile.clip_seconds*self.fps)
        if not self.first <= first < end <= self.end:
            raise ValueError("That interval is no longer in history. Reopen history to select another.")
        slices = [Slice(s, max(first, s.start)-s.start, min(end, s.end)-s.start)
                  for s in self.spans if max(first, s.start) < min(end, s.end)]
        if sum(part.end-part.first for part in slices) != end-first:
            raise RuntimeError("Requested interval is missing recorded frames.")
        now = datetime.now(timezone.utc)
        folder = self.profile.media_root / "Clips" / "Apps" / app_folder(slices[-1].span.app)
        prefix = "history" if history else "clip"
        name = f"{prefix}-{now:%Y%m%d-%H%M%S}-{uuid4().hex}.mkv"
        if self.clips_dir is not None:
            folder = self.clips_dir
        job = Save(slices, folder / name, now.isoformat(), self.cache / f"save-{name}.json")
        write_json(job.intent, self._save_spec(job))
        self.jobs.append(job)
        return job.path

    def _ready(self, job):
        last = job.slices[-1]
        return last.span is not self.active or last.span.buffer._part((last.end-1)//self.segment_size+1).exists()

    def _save_spec(self, job):
        parts, associations = [], []
        count = 0
        for chunk in job.slices:
            span = chunk.span
            parts.extend(span.buffer._part(i) for i in range(chunk.first//self.segment_size,
                                                             (chunk.end-1)//self.segment_size+1))
            length = chunk.end - chunk.first
            associations.append((span.app, round(count*1000/self.fps), round((count+length)*1000/self.fps)))
            count += length
        record = {"duration": count/self.fps, "created": job.created, "spans": associations}
        return {"record": record, "output": job.path.relative_to(self.profile.media_root).as_posix(),
                "parts": [p.relative_to(self.cache).as_posix() for p in parts],
                "offset": job.slices[0].first % self.segment_size, "count": count, "fps": self.fps,
                "tracks": job.slices[0].span.buffer.tracks}

    def _publish(self, job):
        return publish_intent(self.cache, job.intent, self.profile.media_root, self.library,
                              self.profile.disk_reserve)

    def service(self):
        """Dispatch only closed tails, collect published clips, and evict unpinned parts."""
        results = []
        for job in self.jobs.copy():
            if job.future is None and self._ready(job):
                job.future = self.executor.submit(self._publish, job)
            if job.future is not None and job.future.done():
                self.jobs.remove(job)
                try:
                    results.append(job.future.result())
                except Exception as exc:
                    self.failed = True
                    results.append(exc)
        # A failed accepted save still owns its source files for startup recovery.
        floor = self.base if self.failed else self.first
        for job in self.jobs:
            head = job.slices[0]
            floor = min(floor, head.span.start + head.first)
        for span in self.spans.copy():
            if span.end <= floor and span is not self.active:
                span.buffer.discard()
                self.spans.remove(span)
                self.base = span.end
            else:
                span.buffer.evict(max(0, floor-span.start)//self.segment_size)
                break
        if self.active and time.monotonic()-self._space_check > 1:
            self.active.buffer._check_space()
            self._space_check = time.monotonic()
            if memory_bytes() > self.profile.memory_gb * 1_000_000_000:
                raise RuntimeError(f"Recording reached the {self.profile.memory_gb} GB memory limit.")
        return results

    def close(self, save_manual=False):
        results = []
        try:
            try:
                self.seal()
            except Exception as exc:
                results.append(exc)
            if self.manual and save_manual and self.first < self.end:
                self.save(self.first, self.end)
            results.extend(self.service())
            self.executor.shutdown(wait=True)
            results.extend(self.service())
            if not self.failed:
                for span in self.spans:
                    span.buffer.discard()
                (self.cache / SESSION_FILE).unlink()
                if not any(self.cache.iterdir()):
                    self.cache.rmdir()
        finally:
            self.executor.shutdown(wait=True)
        return results
