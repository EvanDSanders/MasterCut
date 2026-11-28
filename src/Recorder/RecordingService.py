"""Serialize capture commands off the UI thread; FFmpeg lives in its own worker."""
from collections import deque
from dataclasses import dataclass
import queue
import sys
import threading
import time

from .Inputs import capture_inputs
from .Timeline import Timeline


class Availability:
    """Check the original handle before reusing a previously focused window."""
    def __init__(self):
        self.display = None
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            self.api = ctypes.WinDLL("user32")
            for name in ("IsWindowVisible", "IsIconic"):
                getattr(self.api, name).argtypes = [wintypes.HWND]
            self.api.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

    def __call__(self, info):
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            owner = wintypes.DWORD()
            thread = self.api.GetWindowThreadProcessId(info.id, ctypes.byref(owner))
            return bool(thread and (not info.pid or info.pid == owner.value) and
                        self.api.IsWindowVisible(info.id) and not self.api.IsIconic(info.id))
        from Xlib import X, display, error
        if self.display is None:
            self.display = display.Display()
        try:
            w = self.display.create_resource_object("window", info.id)
            if w.get_attributes().map_state != X.IsViewable:
                return False
            prop = w.get_full_property(self.display.intern_atom("_NET_WM_PID"), X.AnyPropertyType)
            return not info.pid or bool(prop and len(prop.value) and prop.value[0] == info.pid)
        except (error.BadWindow, error.BadDrawable):
            return False

    def close(self):
        if self.display:
            self.display.close()


@dataclass(frozen=True)
class Status:
    mode: str = "idle"
    label: str = "Idle"
    first: int = 0
    end: int = 0
    fps: int = 30
    pending: int = 0
    paused: bool = False


class RecordingService:
    def __init__(self, library, available=None, inputs=capture_inputs, clips_dir=None):
        self.library = library
        self.available = available
        self.inputs = inputs
        self.clips_dir = clips_dir
        self.commands = queue.Queue()
        self.events = queue.SimpleQueue()
        self.timeline = self.profile = self.selected = self.screen = None
        self.current = None
        self.rules = []
        self.candidates = deque(maxlen=32)
        self.paused = self.resume_auto = False
        self.last_status = None
        self._trigger_clock = (None, None, 0)
        self._retry_after = {}
        self.thread = threading.Thread(target=self.run, name="recording-service")
        self.thread.start()

    def send(self, command, *args):
        if command in ("save", "history") and not args:
            # Latch the encoded endpoint on the calling thread, before a switch or a slow save.
            timeline, span, sealed_end = self._trigger_clock
            end = span.end if span is not None else sealed_end
            self.commands.put(("trigger", (timeline, end, command == "history")))
            return
        self.commands.put((command, args))

    def close(self):
        self.send("quit")
        self.thread.join()

    def report(self, results):
        for result in results:
            self.events.put(("error" if isinstance(result, Exception) else "saved", str(result)))

    def matches(self, info):
        return info and any(w.enabled and w.matches(info.title, info.wm_class, info.executable) for w in self.rules)

    def remember(self, info):
        if info:
            self.candidates = deque((w for w in self.candidates if w.id != info.id), maxlen=32)
            if self.matches(info):
                self.candidates.appendleft(info)

    def stop(self, publish=True):
        timeline, self.timeline = self.timeline, None
        self._trigger_clock = (None, None, 0)
        self._retry_after.clear()
        self.selected = self.screen = None
        self.paused = False
        self.candidates.clear()
        if timeline:
            self.report(timeline.close(save_manual=publish))

    def command(self, cmd, args):
        if cmd == "recover":
            from src.Storage.SaveRecovery import recover_saves
            profile, = args
            for message in [*recover_saves(profile, self.library), *self.library.recover(profile.media_root)]:
                self.events.put(("notice", message))
            self.events.put(("library", None))
        elif cmd == "focus":
            self.current, = args
            if self.timeline and not self.timeline.manual:
                self.remember(self.current)
        elif cmd == "rules":
            self.rules, = args
            self.candidates = deque((w for w in self.candidates if self.matches(w)), maxlen=32)
            self.remember(self.current)
        elif cmd in ("arm", "manual"):
            if cmd == "manual":
                self.resume_auto = bool(self.timeline and not self.timeline.manual)
            self.stop()
            self.profile = args[0]
            if cmd == "arm" and not self.rules:
                raise ValueError("Enable a window in Configure Apps before arming.")
            self.timeline = Timeline(self.profile, self.library, manual=cmd == "manual", clips_dir=self.clips_dir)
            if cmd == "manual":
                self.screen = args[1]
                self.start_display()
            else:
                self.remember(self.current)
        elif cmd in ("stop", "lock"):
            resume = cmd == "stop" and self.resume_auto and self.timeline and self.timeline.manual
            self.resume_auto = False
            self.stop()
            if resume and self.rules:
                self.command("arm", (self.profile,))
        elif cmd == "pause":
            if not self.timeline:
                raise ValueError("Start recording before pausing.")
            self.paused = not self.paused
            if self.paused:
                self.timeline.seal()
                self.selected = None
            elif self.timeline.manual:
                self.start_display()
            else:
                self.remember(self.current)
        elif cmd in ("save", "history", "trigger"):
            if not self.timeline or self.timeline.manual:
                raise ValueError("Arm replay and focus a tracked window first.")
            if cmd == "trigger":
                session, end, history = args
                if session is not self.timeline or not end:
                    raise ValueError("Waiting for recorded frames in this session.")
                self.timeline.save(end=end, history=history)
            else:
                self.timeline.save(*args, history=cmd == "history")
            self.events.put(("notice", "Replay queued. Capture continues."))
        else:
            raise ValueError(f"Unknown command {cmd}")

    def start_display(self):
        name, rectangle = self.screen
        source, options = self.inputs(self.profile, screen=rectangle)
        self.timeline.start(name, source, **options)
        self.start_watch()

    def start_watch(self):
        self.last_frames = 0
        self.last_progress = time.monotonic()

    def update(self):
        timeline = self.timeline
        if not timeline:
            return Status()
        if timeline.active:
            buffer = timeline.active.buffer
            if buffer.process.poll() is not None:
                frames = buffer.frames
                timeline.seal()  # Report nonzero exit codes with the retained capture log.
                self.selected = None
                if timeline.manual or not frames:
                    raise RuntimeError(f"Capture input ended. Inspect {buffer.log}.")
            elif buffer.frames != self.last_frames:
                self.last_frames, self.last_progress = buffer.frames, time.monotonic()
            elif time.monotonic() - self.last_progress > 15:
                if timeline.manual:
                    raise RuntimeError(f"Display capture stopped producing frames. Inspect {buffer.log}.")
                self._retry_after[(self.selected.id, self.selected.pid)] = time.monotonic() + 3
                self.events.put(("notice", "Window stopped producing frames. Waiting for capture to resume."))
                timeline.seal()
                self.selected = None
        if not timeline.manual and not self.paused:
            now = time.monotonic()
            self._retry_after = {key:t for key,t in self._retry_after.items() if t > now}
            candidate = next((w for w in self.candidates if (w.id, w.pid) not in self._retry_after
                              and self.available(w)), None)
            if candidate is None:
                if self.selected:
                    timeline.seal()
                self.selected = None
            elif not self.selected or (candidate.id, candidate.pid) != (self.selected.id, self.selected.pid):
                label = candidate.executable or candidate.wm_class
                source, options = self.inputs(self.profile, info=candidate)
                timeline.start(label, source, **options)
                self.selected = candidate
                self.start_watch()
        self.report(timeline.service())
        self._trigger_clock = (timeline, timeline.active, timeline.end)
        mode = "manual" if timeline.manual else "replay"
        label = "Paused" if self.paused else "Waiting for a tracked window"
        if self._retry_after and not self.paused:
            label = "Waiting for window frames"
        if timeline.active:
            prefix = "Recording" if timeline.manual else "Buffering"
            if not timeline.active.buffer.frames:
                prefix = "Starting capture"
            label = f"{prefix} · {timeline.active.app}"
        return Status(mode, label, timeline.first, timeline.end, timeline.fps, len(timeline.jobs), self.paused)

    def run(self):
        self.available = self.available or Availability()
        try:
            while True:
                try:
                    try:
                        cmd, args = self.commands.get(timeout=.065)
                    except queue.Empty:
                        cmd, args = None, ()
                    if cmd == "quit":
                        self.resume_auto = False
                        self.stop()
                        break
                    if cmd:
                        try:
                            self.command(cmd, args)
                        except ValueError as exc:
                            if cmd in ("manual", "arm"):
                                self.stop(publish=False)
                            self.events.put(("notice", str(exc)))
                    status = self.update()
                except Exception as exc:
                    self.events.put(("error", str(exc)))
                    self.resume_auto = False
                    try:
                        if self.timeline:
                            self.timeline.failed = True
                        self.stop(publish=False)
                    except Exception as cleanup:
                        self.events.put(("error", str(cleanup)))
                    if cmd == "quit":
                        break
                    status = Status()
                if status != self.last_status:
                    self.events.put(("state", status))
                    self.last_status = status
        finally:
            if isinstance(self.available, Availability):
                self.available.close()
