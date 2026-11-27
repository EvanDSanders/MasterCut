"""Abstract window detection shared by all platforms."""

from abc import abstractmethod
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QObject, Signal

from src.Configuration.DataTypes.Window import Window


@dataclass(frozen=True)
class WindowInfo:
    """Runtime snapshot of a window. Handles are transient and never persisted.

    Attributes:
        id: Platform window handle.
        title: Window title.
        wm_class: Window class.
        executable: Executable name of the owning process.
        pid: Owning process ID (0 if unknown).
    """

    id: int
    title: str = ""
    wm_class: str = ""
    executable: str = ""
    pid: int = 0


class Detection(QObject):
    """Abstract window detection.

    Platform subclasses implement ``hook``, ``unhook`` and ``queryFocusedWindow``,
    and call ``_onWindowEvent`` when the window manager reports a change.

    Signals:
        focusChanged(WindowInfo | None): Any focused window or title change.
        windowFocused(Window, WindowInfo): A tracked window became focused.
        windowUnfocused(Window): A tracked window lost focus.
    """

    focusChanged = Signal(object)
    windowFocused = Signal(object, object)
    windowUnfocused = Signal(object)

    def __init__(self, windows: Optional[list[Window]] = None, parent: Optional[QObject] = None) -> None:
        """Create the detector.

        Args:
            windows: Rules for tracked windows.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._windows: list[Window] = list(windows or [])
        self._current: Optional[WindowInfo] = None
        self._active: Optional[Window] = None
        self._hooked: bool = False

    def setWindows(self, windows: list[Window]) -> None:
        """Replace tracked rules and re-evaluate the current focus."""
        self._windows = list(windows)
        self._evaluate(self._current)

    @property
    def windows(self) -> list[Window]:
        """Copy of the tracked window rules."""
        return list(self._windows)

    @property
    def focusedWindow(self) -> Optional[WindowInfo]:
        """The last known focused window, if any."""
        return self._current

    @property
    def activeMatch(self) -> Optional[Window]:
        """The tracked rule matching the focused window, if any."""
        return self._active

    def match(self, info: Optional[WindowInfo]) -> Optional[Window]:
        """Return the first tracked rule matching ``info``, or None."""
        if info is None:
            return None
        for w in self._windows:
            if w.matches(info.title, info.wm_class, info.executable):
                return w
        return None

    def isWindowFocused(self, window: Window) -> bool:
        """Return True if ``window`` is the currently matched tracked rule."""
        return self._active == window

    def checkFocus(self) -> Optional[WindowInfo]:
        """Query the window manager now, update state and fire signals.

        Returns:
            The focused window, or None.
        """
        info: Optional[WindowInfo] = self.queryFocusedWindow()
        self._evaluate(info)
        return info

    @property
    def isHooked(self) -> bool:
        """True while hooked to the window manager."""
        return self._hooked

    def start(self) -> None:
        """Hook the window manager and evaluate the current focus. Idempotent."""
        if self._hooked:
            return
        self.hook()
        self._hooked = True
        self.checkFocus()

    def stop(self) -> None:
        """Unhook the window manager. Idempotent."""
        if not self._hooked:
            return
        self.unhook()
        self._hooked = False

    def _onWindowEvent(self, info: Optional[WindowInfo]) -> None:
        """Called by subclasses on a focus or title update."""
        self._evaluate(info)

    def _evaluate(self, info: Optional[WindowInfo]) -> None:
        """Update stored state from ``info`` and emit the relevant signals."""
        if info != self._current:
            self._current = info
            self.focusChanged.emit(info)
        new: Optional[Window] = self.match(info)
        if new != self._active:
            old: Optional[Window] = self._active
            self._active = new
            if old is not None:
                self.windowUnfocused.emit(old)
            if new is not None:
                self.windowFocused.emit(new, info)

    @abstractmethod
    def hook(self) -> None:
        """Begin listening to the window manager; call ``_onWindowEvent`` on updates."""

    @abstractmethod
    def unhook(self) -> None:
        """Stop listening and release resources."""

    @abstractmethod
    def queryFocusedWindow(self) -> Optional[WindowInfo]:
        """Return the currently focused window, or None."""
