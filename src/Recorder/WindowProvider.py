"""Abstract capture sources. Platforms implement them; the recorder only sees frames."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from src.BackgroundDetection.Detection import WindowInfo


@dataclass(frozen=True)
class Frame:
    """One captured picture.

    Attributes:
        width: Width in pixels.
        height: Height in pixels.
        data: ``width * height * 4`` bytes, BGRA (alpha is ignored).
    """

    width: int
    height: int
    data: bytes


@dataclass(frozen=True)
class DisplayInfo:
    """A display that can be recorded.

    Attributes:
        name: System name of the display.
        width: Width in pixels.
        height: Height in pixels.
    """

    name: str
    width: int
    height: int

    @property
    def label(self) -> str:
        """List text, e.g. ``eDP-1 (2560x1440)``."""
        return f"{self.name} ({self.width}x{self.height})"


class FrameSource(ABC):
    """Something that produces frames: one window or one display.

    ``open``, ``grab`` and ``close`` are always called from the capture thread, so
    a source may hold thread-bound resources such as an X connection.
    """

    @property
    @abstractmethod
    def label(self) -> str:
        """Human readable description of what is captured."""

    @abstractmethod
    def open(self) -> None:
        """Acquire resources. Called once before the first ``grab``."""

    @abstractmethod
    def grab(self) -> Optional[Frame]:
        """Return the current picture, or None if none is available (e.g. window minimized or closed)."""

    @abstractmethod
    def close(self) -> None:
        """Release resources. Safe to call if ``open`` failed."""


class WindowProvider(ABC):
    """Creates ``FrameSource`` objects from the information found by detection."""

    @abstractmethod
    def createWindowSource(self, window: WindowInfo) -> FrameSource:
        """Create a source that captures only ``window``, even when other windows cover it."""

    @abstractmethod
    def createDesktopSource(self) -> FrameSource:
        """Create a source that captures the display the mouse pointer is on, following it between displays."""

    @abstractmethod
    def createDisplaySource(self, display: DisplayInfo) -> FrameSource:
        """Create a source that captures one particular display, wherever the mouse is."""

    @abstractmethod
    def listWindows(self) -> list[WindowInfo]:
        """Return the windows that can be picked for recording, topmost first."""

    @abstractmethod
    def listDisplays(self) -> list[DisplayInfo]:
        """Return the available displays."""
