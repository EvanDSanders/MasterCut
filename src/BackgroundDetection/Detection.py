"""Abstract window detection shared by all platforms."""

from abc import abstractmethod
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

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


POLL_INTERVAL_MS: int = 1000
"""How often the open window list is re-read to notice windows opening and closing."""


class Detection(QObject):
    """Abstract window detection.

    Platform subclasses implement ``hook``, ``unhook``, ``queryFocusedWindow`` and
    ``listWindows``, and call ``_onWindowEvent`` when the window manager reports a change.

    Every open window matching a tracked rule is a *matched* window. Of those, the
    one focused most recently is the *recorded* window. Focusing an unrelated window
    never changes the recorded window; it only changes when its window closes
    (then the most recently focused surviving matched window takes over) or
    another matched window is focused.

    Signals:
        focusChanged(WindowInfo | None): Any focused window or title change.
        windowFocused(Window, WindowInfo): A tracked window became focused.
        windowUnfocused(Window): A tracked window lost focus.
        matchesChanged(): The set of matched rules or the recorded rule changed.
        targetChanged(Window | None, WindowInfo | None): The recorded window changed.
    """

    focusChanged = Signal(object)
    windowFocused = Signal(object, object)
    windowUnfocused = Signal(object)
    matchesChanged = Signal()
    targetChanged = Signal(object, object)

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
        self._open: list[WindowInfo] = []
        self._matched: dict[int, tuple[WindowInfo, Window]] = {}
        self._mru: list[int] = []
        self._targetId: Optional[int] = None
        self._timer: QTimer = QTimer(self)
        self._timer.setInterval(POLL_INTERVAL_MS)
        self._timer.timeout.connect(self.refresh)

    def setWindows(self, windows: list[Window]) -> None:
        """Replace tracked rules and re-evaluate the current focus."""
        self._windows = list(windows)
        if self._hooked:
            self._open = self.listWindows()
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

    @property
    def matchedRules(self) -> list[Window]:
        """Tracked rules that currently match at least one open window, in rule order."""
        matched: list[Window] = []
        for rule in self._windows:
            if any(r is rule for _info, r in self._matched.values()):
                matched.append(rule)
        return matched

    @property
    def recordedRule(self) -> Optional[Window]:
        """The rule of the recorded window, or None."""
        target = self._matched.get(self._targetId) if self._targetId is not None else None
        return target[1] if target else None

    @property
    def recordedWindow(self) -> Optional[WindowInfo]:
        """The recorded window, or None."""
        target = self._matched.get(self._targetId) if self._targetId is not None else None
        return target[0] if target else None

    def refresh(self) -> None:
        """Re-read the open windows and the focus, then update matches and the recorded window."""
        self._open = self.listWindows()
        self._evaluate(self.queryFocusedWindow())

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
        self._open = self.listWindows()
        self.checkFocus()
        self._timer.start()

    def stop(self) -> None:
        """Unhook the window manager. Idempotent."""
        if not self._hooked:
            return
        self._timer.stop()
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
        self._updateMatches(info)

    def _updateMatches(self, focused: Optional[WindowInfo]) -> None:
        """Recompute matched windows and pick the recorded one.

        Args:
            focused: The currently focused window, which may be newer than the cached list.
        """
        windows: list[WindowInfo] = [w for w in self._open if focused is None or w.id != focused.id]
        if focused is not None:
            windows.append(focused)
        matched: dict[int, tuple[WindowInfo, Window]] = {}
        for info in windows:
            rule: Optional[Window] = self.match(info)
            if rule is not None:
                matched[info.id] = (info, rule)
        self._mru = [i for i in self._mru if i in matched]
        if focused is not None and focused.id in matched:
            if focused.id in self._mru:
                self._mru.remove(focused.id)
            self._mru.insert(0, focused.id)
            target: Optional[int] = focused.id
        elif self._targetId in matched:
            target = self._targetId
        elif self._mru:
            target = self._mru[0]
        else:
            target = next(reversed(matched), None)
        oldRules: list[Window] = self.matchedRules
        oldTarget: Optional[tuple[WindowInfo, Window]] = self._matched.get(self._targetId) if self._targetId is not None else None
        self._matched = matched
        targetChanged: bool = target != self._targetId
        self._targetId = target
        newTarget: Optional[tuple[WindowInfo, Window]] = matched.get(target) if target is not None else None
        ruleChanged: bool = (oldTarget[1] if oldTarget else None) is not (newTarget[1] if newTarget else None)
        newRules: list[Window] = self.matchedRules
        if targetChanged:
            self.targetChanged.emit(newTarget[1] if newTarget else None, newTarget[0] if newTarget else None)
        if ruleChanged or len(oldRules) != len(newRules) or any(a is not b for a, b in zip(oldRules, newRules)):
            self.matchesChanged.emit()

    @abstractmethod
    def hook(self) -> None:
        """Begin listening to the window manager; call ``_onWindowEvent`` on updates."""

    @abstractmethod
    def unhook(self) -> None:
        """Stop listening and release resources."""

    @abstractmethod
    def queryFocusedWindow(self) -> Optional[WindowInfo]:
        """Return the currently focused window, or None."""

    @abstractmethod
    def listWindows(self) -> list[WindowInfo]:
        """Return every open top-level window, bottom of the stacking order first."""
