"""Abstract audio device and application stream detection shared by all platforms."""

from abc import abstractmethod
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from src.BackgroundDetection.Detection import WindowInfo
from src.Configuration.DataTypes.AudioDevice import AudioDevice, SourceKind
from src.Recorder.AudioFeeder import AudioSource

DEFAULT_INTERVAL_S: int = 5
"""Default time between rescans."""


@dataclass(frozen=True)
class AudioInfo:
    """Runtime snapshot of an audio device.

    Attributes:
        node: System identifier of the device.
        description: Human readable name.
        kind: ``In`` for a capture device, ``Out`` for the playback mix of an output.
    """

    node: str
    description: str
    kind: SourceKind

    @property
    def label(self) -> str:
        """List text, e.g. ``[In] Built-in Microphone``."""
        return f"[{self.kind}] {self.description or self.node}"


@dataclass(frozen=True)
class AudioStream:
    """Runtime snapshot of one application's playback stream.

    Attributes:
        id: Stream identifier.
        app: Application name reported by the stream.
        binary: Executable name of the owning process.
        pid: Owning process ID (0 if unknown).
        corked: True while the stream is paused.
    """

    id: int
    app: str = ""
    binary: str = ""
    pid: int = 0
    corked: bool = False


class AudioDetection(QObject):
    """Abstract audio detection.

    Every enabled audio rule that matches a present device of its kind is *detected*.
    The scan repeats on a timer and on ``refresh``. Platform subclasses implement the
    listing and the commands that read sound.

    Signals:
        devicesChanged(): The set of present devices or detected rules changed.
        refreshed(): A scan finished (every time, even without changes).
    """

    devicesChanged = Signal()
    refreshed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        """Create the detector (not scanning until ``start``).

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._rules: list[AudioDevice] = []
        self._devices: list[AudioInfo] = []
        self._streams: list[AudioStream] = []
        self._matches: list[Optional[AudioInfo]] = []
        self._shown: list[AudioInfo] = []
        self._default: Optional[AudioInfo] = None
        self._timer: QTimer = QTimer(self)
        self._timer.setInterval(DEFAULT_INTERVAL_S * 1000)
        self._timer.timeout.connect(self.refresh)

    def setRules(self, rules: list[AudioDevice]) -> None:
        """Replace the tracked rules (enabled ones, in track order) and rescan.

        Args:
            rules: The rules to match.
        """
        self._rules = list(rules)
        self.refresh()

    def setInterval(self, seconds: int) -> None:
        """Set the time between scans.

        Args:
            seconds: Interval in seconds.
        """
        self._timer.setInterval(max(1, seconds) * 1000)

    def start(self) -> None:
        """Scan now and then on the timer. Idempotent."""
        if not self._timer.isActive():
            self._timer.start()
        self.refresh()

    def stop(self) -> None:
        """Stop scanning."""
        self._timer.stop()

    @property
    def devices(self) -> list[AudioInfo]:
        """Copy of the devices found by the last scan."""
        return list(self._devices)

    @property
    def streams(self) -> list[AudioStream]:
        """Copy of the application streams found by the last scan."""
        return list(self._streams)

    @property
    def detectedRules(self) -> list[AudioDevice]:
        """The rules that matched a present device in the last scan, in rule order."""
        return [r for r, m in zip(self._rules, self._matches) if m is not None]

    @property
    def defaultOutput(self) -> Optional[AudioInfo]:
        """The ``Out`` device carrying the desktop's main playback mix, from the last scan."""
        return self._default

    def deviceFor(self, rule: AudioDevice) -> Optional[AudioInfo]:
        """Return the device ``rule`` matched in the last scan (by identity), or None."""
        for r, m in zip(self._rules, self._matches):
            if r is rule:
                return m
        return None

    def match(self, rule: AudioDevice) -> Optional[AudioInfo]:
        """Return the first present device of the rule's kind that the rule matches, or None."""
        for device in self._devices:
            if device.kind == rule.kind and rule.matches(device.description, device.node):
                return device
        return None

    def streamFor(self, window: Optional[WindowInfo]) -> Optional[AudioStream]:
        """Return the playback stream of ``window``'s application, or None.

        Matched by process ID first, then executable name, then application name
        against the window class. A playing stream is preferred over a paused one.

        Args:
            window: The recorded window.
        """
        if window is None:
            return None
        exe: str = window.executable.lower()
        wmClass: str = window.wm_class.lower()
        tiers: list[list[AudioStream]] = [[], [], []]
        for stream in self._streams:
            if window.pid and stream.pid == window.pid:
                tiers[0].append(stream)
            elif exe and stream.binary.lower() == exe:
                tiers[1].append(stream)
            elif wmClass and stream.app.lower() == wmClass:
                tiers[2].append(stream)
        for tier in tiers:
            if tier:
                return min(tier, key=lambda s: s.corked)
        return None

    def refresh(self) -> None:
        """Rescan devices and streams, update the matches and emit the signals."""
        self._devices = self.listDevices()
        self._streams = self.listStreams()
        self._default = self.queryDefaultOutput(self._devices)
        previous: list[Optional[AudioInfo]] = self._matches
        self._matches = [self.match(r) for r in self._rules]
        changed: bool = previous != self._matches or self._shown != self._devices
        self._shown = self._devices
        if changed:
            self.devicesChanged.emit()
        self.refreshed.emit()

    @abstractmethod
    def listDevices(self) -> list[AudioInfo]:
        """Return the present input devices and output mixes."""

    @abstractmethod
    def listStreams(self) -> list[AudioStream]:
        """Return the application playback streams."""

    @abstractmethod
    def queryDefaultOutput(self, devices: list[AudioInfo]) -> Optional[AudioInfo]:
        """Return the entry of ``devices`` that records the main desktop playback, or None."""

    @abstractmethod
    def deviceSource(self, device: AudioInfo) -> AudioSource:
        """Return the source that records ``device``."""

    @abstractmethod
    def streamSource(self, stream: AudioStream) -> AudioSource:
        """Return the source that records only ``stream``, leaving it audible."""
