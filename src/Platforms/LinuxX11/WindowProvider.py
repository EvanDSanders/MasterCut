"""X11 capture sources: a single window through XComposite, or the display under the mouse."""

from typing import Any, Optional

from Xlib import X, display
from Xlib.error import BadAccess, BadDrawable, BadMatch, BadPixmap, BadWindow, CatchError, XError
from Xlib.ext import composite

from src.BackgroundDetection.Detection import WindowInfo
from src.Platforms.LinuxX11.Detection import X11Detection
from src.Platforms.LinuxX11.Shm import ShmReader
from src.Recorder.WindowProvider import DisplayInfo, Frame, FrameSource, WindowProvider

_CAPTURE_ERRORS: tuple[type[Exception], ...] = (BadWindow, BadDrawable, BadMatch, BadPixmap, BadAccess, XError)
ALL_PLANES: int = 0xFFFFFFFF
SHM_FAILURE_LIMIT: int = 3
"""Consecutive frames where shared memory failed but the socket worked, before shared memory is given up for the source."""

POINTER_POLL_FRAMES: int = 5
"""The desktop source checks which display the mouse is on every this many frames."""


class X11WindowSource(FrameSource):
    """Captures one window from its off-screen XComposite buffer.

    The pixels are the window's own, so windows covering it do not appear. A
    minimized or unmapped window yields no frame. Frames are read through shared
    memory when possible and over the X socket otherwise.
    """

    def __init__(self, info: WindowInfo) -> None:
        """Create the source (nothing is opened yet).

        Args:
            info: The window to capture.
        """
        self._info: WindowInfo = info
        self._display: Optional[display.Display] = None
        self._window: Any = None
        self._pixmap: Any = None
        self._size: tuple[int, int] = (0, 0)
        self._shm: Optional[ShmReader] = None
        self._shmFailures: int = 0

    @property
    def usesShm(self) -> bool:
        """True while frames are read through shared memory."""
        return self._shm is not None

    @property
    def label(self) -> str:
        """The window title, or its class."""
        return self._info.title or self._info.wm_class

    def open(self) -> None:
        """Connect to X and redirect the window to an off-screen buffer."""
        self._display = display.Display()
        self._shmFailures = 0
        self._window = self._display.create_resource_object("window", self._info.id)
        self._window.composite_redirect_window(composite.RedirectAutomatic, onerror=CatchError())
        self._display.sync()
        self._shm = ShmReader.create()

    def grab(self) -> Optional[Frame]:
        """Return the window's current picture, or None if it can't be read right now.

        Shared memory is tried first. If it fails while the socket path works, the
        socket path serves the frame; after ``SHM_FAILURE_LIMIT`` such frames in a row
        shared memory is dropped for this source.
        """
        if self._display is None:
            return None
        try:
            if self._window.get_attributes().map_state != X.IsViewable:
                return None
            geometry = self._window.get_geometry()
            size: tuple[int, int] = (geometry.width, geometry.height)
            if size != self._size or self._pixmap is None:
                self._nameBuffer(size)
                self._display.sync()
            if self._shm is not None:
                data: Optional[bytes] = self._shm.read(self._pixmap.id, 0, 0, size[0], size[1], geometry.depth)
                if data is not None:
                    self._shmFailures = 0
                    return Frame(size[0], size[1], data)
            image = self._pixmap.get_image(0, 0, size[0], size[1], X.ZPixmap, ALL_PLANES)
        except _CAPTURE_ERRORS:
            if self._pixmap is not None:
                self._pixmap.free(onerror=CatchError())
            self._pixmap = None
            return None
        if self._shm is not None:
            self._shmFailures += 1
            if self._shmFailures >= SHM_FAILURE_LIMIT:
                self._shm.close()
                self._shm = None
        return Frame(size[0], size[1], bytes(image.data))

    def close(self) -> None:
        """Release the buffer and disconnect."""
        if self._shm is not None:
            self._shm.close()
            self._shm = None
        if self._display is None:
            return
        try:
            if self._pixmap is not None:
                self._pixmap.free(onerror=CatchError())
            self._window.composite_unredirect_window(composite.RedirectAutomatic, onerror=CatchError())
            self._display.sync()
        except _CAPTURE_ERRORS:
            pass
        self._display.close()
        self._display = None
        self._pixmap = None

    def _nameBuffer(self, size: tuple[int, int]) -> None:
        """(Re)bind the off-screen pixmap, which is fixed to the window size at naming time."""
        if self._pixmap is not None:
            self._pixmap.free(onerror=CatchError())
        self._pixmap = self._window.composite_name_window_pixmap()
        self._size = size


class X11DesktopSource(FrameSource):
    """Captures a display: the one the mouse pointer is on (following it between displays), or one fixed display.

    Frames are read through shared memory when possible and over the X socket otherwise.
    """

    def __init__(self, fixed: Optional[DisplayInfo] = None) -> None:
        """Create the source (nothing is opened yet).

        Args:
            fixed: Display to always capture; None follows the mouse pointer.
        """
        self._fixed: Optional[DisplayInfo] = fixed
        self._display: Optional[display.Display] = None
        self._root: Any = None
        self._rect: tuple[int, int, int, int] = (0, 0, 0, 0)
        self._name: str = "Desktop"
        self._count: int = 0
        self._shm: Optional[ShmReader] = None
        self._shmFailures: int = 0

    @property
    def usesShm(self) -> bool:
        """True while frames are read through shared memory."""
        return self._shm is not None

    @property
    def label(self) -> str:
        """``Desktop`` plus the display currently followed."""
        return self._name

    def open(self) -> None:
        """Connect to X."""
        self._display = display.Display()
        self._shmFailures = 0
        self._root = self._display.screen().root
        self._count = 0
        self._shm = ShmReader.create()
        self._follow()

    def grab(self) -> Optional[Frame]:
        """Return the picture of the display the mouse is on."""
        if self._display is None:
            return None
        self._count += 1
        if self._count % POINTER_POLL_FRAMES == 0:
            self._follow()
        x, y, width, height = self._rect
        if self._shm is not None:
            data: Optional[bytes] = self._shm.read(self._root.id, x, y, width, height, self._display.screen().root_depth)
            if data is not None:
                self._shmFailures = 0
                return Frame(width, height, data)
        try:
            image = self._root.get_image(x, y, width, height, X.ZPixmap, ALL_PLANES)
        except _CAPTURE_ERRORS:
            return None
        if self._shm is not None:
            self._shmFailures += 1
            if self._shmFailures >= SHM_FAILURE_LIMIT:
                self._shm.close()
                self._shm = None
        return Frame(width, height, bytes(image.data))

    def close(self) -> None:
        """Disconnect."""
        if self._shm is not None:
            self._shm.close()
            self._shm = None
        if self._display is not None:
            self._display.close()
        self._display = None

    def _follow(self) -> None:
        """Point the capture rectangle at the display containing the mouse."""
        pointer = self._root.query_pointer()
        for name, x, y, width, height in _monitors(self._display, self._root):
            if self._fixed is not None:
                if name == self._fixed.name:
                    self._rect = (x, y, width, height)
                    self._name = f"Display {name}"
                    return
                continue
            if x <= pointer.root_x < x + width and y <= pointer.root_y < y + height:
                self._rect = (x, y, width, height)
                self._name = f"Desktop ({name})"
                return


def _monitors(d: display.Display, root: Any) -> list[tuple[str, int, int, int, int]]:
    """Return ``(name, x, y, width, height)`` per display, or the whole screen if RandR is unavailable."""
    try:
        result: list[tuple[str, int, int, int, int]] = [
            (d.get_atom_name(m.name), m.x, m.y, m.width_in_pixels, m.height_in_pixels)
            for m in root.xrandr_get_monitors().monitors
        ]
        if result:
            return result
    except (AttributeError, XError):
        pass
    geometry = root.get_geometry()
    return [("Screen", 0, 0, geometry.width, geometry.height)]


class X11WindowProvider(WindowProvider):
    """Creates X11 capture sources and lists what can be picked."""

    def createWindowSource(self, window: WindowInfo) -> FrameSource:
        """Create a source for one window."""
        return X11WindowSource(window)

    def createDesktopSource(self) -> FrameSource:
        """Create a source for the display under the mouse."""
        return X11DesktopSource()

    def createDisplaySource(self, display: DisplayInfo) -> FrameSource:
        """Create a source for one fixed display."""
        return X11DesktopSource(display)

    def listWindows(self) -> list[WindowInfo]:
        """Return every managed window with a title or class, topmost first."""
        windows: list[WindowInfo] = [w for w in X11Detection().listWindows() if w.title or w.wm_class]
        windows.reverse()
        return windows

    def listDisplays(self) -> list[DisplayInfo]:
        """Return the displays with their sizes."""
        d: display.Display = display.Display()
        try:
            return [DisplayInfo(name, w, h) for name, _x, _y, w, h in _monitors(d, d.screen().root)]
        finally:
            d.close()
