"""Test doubles for the platform edge: capture sources, window/audio detection and the capture thread."""

import sys
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal

from src.BackgroundDetection.AudioDetection import AudioDetection, AudioInfo, AudioStream
from src.BackgroundDetection.Detection import Detection, WindowInfo
from src.Recorder.AudioFeeder import AudioSource
from src.Recorder.WindowProvider import DisplayInfo, Frame, FrameSource, WindowProvider


class FakeFrameSource(FrameSource):
    """A frame source that returns scripted pictures and counts its lifecycle calls.

    ``frames`` is consumed in order; ``None`` entries mean "no picture right now". When the script
    is exhausted the last entry repeats.
    """

    def __init__(self, frames: Optional[list[Optional[Frame]]] = None, label: str = "Fake") -> None:
        self.frames: list[Optional[Frame]] = list(frames) if frames else [Frame(4, 4, bytes(64))]
        self._label: str = label
        self.opened: int = 0
        self.closed: int = 0
        self.grabs: int = 0

    @property
    def label(self) -> str:
        return self._label

    def open(self) -> None:
        self.opened += 1

    def grab(self) -> Optional[Frame]:
        index: int = min(self.grabs, len(self.frames) - 1)
        self.grabs += 1
        return self.frames[index]

    def close(self) -> None:
        self.closed += 1


class FakeProvider(WindowProvider):
    """A window provider with settable window and display lists."""

    def __init__(self, windows: Optional[list[WindowInfo]] = None, displays: Optional[list[DisplayInfo]] = None) -> None:
        self.windows: list[WindowInfo] = list(windows or [])
        self.displays: list[DisplayInfo] = list(displays or [])
        self.created: list[FakeFrameSource] = []

    def _make(self, label: str) -> FakeFrameSource:
        source = FakeFrameSource(label=label)
        self.created.append(source)
        return source

    def createWindowSource(self, window: WindowInfo) -> FrameSource:
        return self._make(window.title or window.wm_class)

    def createDesktopSource(self) -> FrameSource:
        return self._make("Desktop")

    def createDisplaySource(self, display: DisplayInfo) -> FrameSource:
        return self._make(display.label)

    def listWindows(self) -> list[WindowInfo]:
        return list(self.windows)

    def listDisplays(self) -> list[DisplayInfo]:
        return list(self.displays)


class FakeDetection(Detection):
    """Window detection driven by the test: set ``open_windows`` and call ``focus``."""

    def __init__(self, windows=None, parent=None) -> None:
        super().__init__(windows, parent)
        self.open_windows: list[WindowInfo] = []
        self.focused: Optional[WindowInfo] = None
        self.hooks: int = 0
        self.unhooks: int = 0

    def hook(self) -> None:
        self.hooks += 1

    def unhook(self) -> None:
        self.unhooks += 1

    def queryFocusedWindow(self) -> Optional[WindowInfo]:
        return self.focused

    def listWindows(self) -> list[WindowInfo]:
        return list(self.open_windows)

    def focus(self, info: Optional[WindowInfo]) -> None:
        """Pretend the window manager reported a new focused window."""
        self.focused = info
        self._onWindowEvent(info)

    def open(self, *infos: WindowInfo) -> None:
        """Replace the list of open windows and re-read it."""
        self.open_windows = list(infos)
        self.refresh()


class FakeAudioDetection(AudioDetection):
    """Audio detection with settable devices, streams and default output."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.fake_devices: list[AudioInfo] = []
        self.fake_streams: list[AudioStream] = []
        self.fake_default: Optional[AudioInfo] = None

    def listDevices(self) -> list[AudioInfo]:
        return list(self.fake_devices)

    def listStreams(self) -> list[AudioStream]:
        return list(self.fake_streams)

    def queryDefaultOutput(self, devices: list[AudioInfo]) -> Optional[AudioInfo]:
        return self.fake_default

    def deviceSource(self, device: AudioInfo) -> AudioSource:
        return AudioSource(device.description or device.node, (sys.executable, "-c", f"# device {device.node}"))

    def streamSource(self, stream: AudioStream) -> AudioSource:
        return AudioSource(stream.app, (sys.executable, "-c", f"# stream {stream.id}"))


class FakeCapture(QThread):
    """Stands in for ``CaptureThread`` so service tests never start ffmpeg.

    It idles until ``stop`` and records what the service asked of it. Replace the class with
    ``monkeypatch.setattr("src.Recorder.RecordingService.CaptureThread", FakeCapture)``.
    """

    failed = Signal(str)
    sourceChanged = Signal(str)
    audioState = Signal(int, bool, float)

    instances: list["FakeCapture"] = []

    def __init__(self, source, settings, audioNames, audioSources, directory: Path, parent=None) -> None:
        super().__init__(parent)
        self.source = source
        self.settings = settings
        self.audioNames: list[str] = list(audioNames)
        self.audioSources: list[Optional[AudioSource]] = list(audioSources)
        self.directory: Path = directory
        self.sessionMs: int = 1_700_000_000_000 + len(FakeCapture.instances)
        self.encoderPid: int = 0
        self.sources: list[FrameSource] = [source]
        self._halt: threading.Event = threading.Event()
        FakeCapture.instances.append(self)

    def setSource(self, source) -> None:
        self.sources.append(source)
        self.source = source

    def setAudioSources(self, sources) -> None:
        self.audioSources = list(sources)

    def stop(self) -> None:
        self._halt.set()

    def run(self) -> None:
        self._halt.wait()


class FakeEncoder:
    """Stands in for ``Encoder``: stores frames instead of piping them to ffmpeg.

    Args:
        dieAfter: After this many written frames ``alive`` turns False.
        failWrites: Make ``write`` report a closed pipe.
    """

    def __init__(self, dieAfter: Optional[int] = None, failWrites: bool = False) -> None:
        self.frames: list[bytes] = []
        self.dieAfter: Optional[int] = dieAfter
        self.failWrites: bool = failWrites
        self.closed: bool = False
        self.pid: int = 4242
        self.errorText: str = "fake ffmpeg stopped"

    @property
    def alive(self) -> bool:
        return not self.closed and (self.dieAfter is None or len(self.frames) < self.dieAfter)

    def write(self, data) -> bool:
        if self.failWrites:
            return False
        self.frames.append(bytes(data))
        return True

    def close(self, timeout: float = 10.0) -> None:
        self.closed = True
