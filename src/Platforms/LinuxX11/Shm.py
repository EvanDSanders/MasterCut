"""MIT-SHM image reads through ``ctypes``: the X server writes pixels straight into shared memory.

``python-xlib`` has no SHM support and copies every frame through the X socket.
This module opens its own Xlib connection (resources such as window pixmaps are
visible to every connection) and reads a drawable into a System V shared memory
segment. ``ShmReader.create`` returns None whenever SHM can't be used, so callers
fall back to the socket path.
"""

import ctypes
import ctypes.util
import logging
import os
import threading
from contextlib import contextmanager
from ctypes import POINTER, Structure, byref, c_char_p, c_int, c_ubyte, c_uint, c_ulong, c_void_p
from typing import Iterator, Optional

import numpy as np

log: logging.Logger = logging.getLogger(__name__)

DISABLE_VARIABLE: str = "MASTERCUT_NO_SHM"
"""Set to any value to turn SHM off and use the socket path."""

ZPIXMAP: int = 2
TRUE_COLOR: int = 4
ALL_PLANES: int = 0xFFFFFFFF
IPC_CREAT: int = 0o1000
IPC_RMID: int = 0
BYTES_PER_PIXEL: int = 4


class _XImage(Structure):
    """Xlib ``XImage``."""

    _fields_ = [
        ("width", c_int), ("height", c_int), ("xoffset", c_int), ("format", c_int),
        ("data", c_void_p), ("byte_order", c_int), ("bitmap_unit", c_int), ("bitmap_bit_order", c_int),
        ("bitmap_pad", c_int), ("depth", c_int), ("bytes_per_line", c_int), ("bits_per_pixel", c_int),
        ("red_mask", c_ulong), ("green_mask", c_ulong), ("blue_mask", c_ulong), ("obdata", c_void_p),
        ("create_image", c_void_p), ("destroy_image", c_void_p), ("get_pixel", c_void_p),
        ("put_pixel", c_void_p), ("sub_image", c_void_p), ("add_pixel", c_void_p),
    ]


class _ShmSegmentInfo(Structure):
    """``XShmSegmentInfo``."""

    _fields_ = [("shmseg", c_ulong), ("shmid", c_int), ("shmaddr", c_void_p), ("readOnly", c_int)]


class _XVisualInfo(Structure):
    """``XVisualInfo``."""

    _fields_ = [
        ("visual", c_void_p), ("visualid", c_ulong), ("screen", c_int), ("depth", c_int), ("klass", c_int),
        ("red_mask", c_ulong), ("green_mask", c_ulong), ("blue_mask", c_ulong), ("colormap_size", c_int),
        ("bits_per_rgb", c_int),
    ]


class _XErrorEvent(Structure):
    """``XErrorEvent``."""

    _fields_ = [
        ("type", c_int), ("display", c_void_p), ("resourceid", c_ulong), ("serial", c_ulong),
        ("error_code", c_ubyte), ("request_code", c_ubyte), ("minor_code", c_ubyte),
    ]


_ERROR_HANDLER = ctypes.CFUNCTYPE(c_int, c_void_p, POINTER(_XErrorEvent))
_DESTROY = ctypes.CFUNCTYPE(c_int, POINTER(_XImage))
_trapLock = threading.Lock()
"""Serialize our temporary changes to Xlib's process-wide error handler."""


@contextmanager
def _errorTrap(x11: ctypes.CDLL, display: int) -> Iterator[list[int]]:
    """Catch errors from our connection only, then restore the host's error handler.

    Qt also uses Xlib. Errors on its connections must still reach its handler.
    The callback remains alive until the final XSync has drained our requests.
    """
    with _trapLock:
        errors: list[int] = []
        previous: Optional[int] = None

        def handle(connection: int, event: POINTER(_XErrorEvent)) -> int:
            """Collect our errors and forward unrelated ones to the original handler."""
            if connection == display:
                errors.append(event.contents.error_code)
                return 0
            return _ERROR_HANDLER(previous)(connection, event) if previous else 0

        handler = _ERROR_HANDLER(handle)
        previous = x11.XSetErrorHandler(ctypes.cast(handler, c_void_p))
        try:
            yield errors
        finally:
            x11.XSync(display, 0)
            x11.XSetErrorHandler(previous)

_libs: Optional[tuple[ctypes.CDLL, ctypes.CDLL, ctypes.CDLL]] = None


def _load() -> Optional[tuple[ctypes.CDLL, ctypes.CDLL, ctypes.CDLL]]:
    """Load libX11, libXext and libc once and declare the functions used.

    Returns:
        ``(x11, xext, libc)``, or None if a library is missing.
    """
    global _libs
    if _libs is not None:
        return _libs
    x11Name, extName = ctypes.util.find_library("X11"), ctypes.util.find_library("Xext")
    if not x11Name or not extName:
        return None
    try:
        x11, xext, libc = ctypes.CDLL(x11Name), ctypes.CDLL(extName), ctypes.CDLL(None)
    except OSError:
        return None
    x11.XOpenDisplay.restype = c_void_p
    x11.XOpenDisplay.argtypes = [c_char_p]
    x11.XCloseDisplay.argtypes = [c_void_p]
    x11.XDefaultScreen.argtypes = [c_void_p]
    x11.XSync.argtypes = [c_void_p, c_int]
    x11.XSetErrorHandler.argtypes = [c_void_p]
    x11.XSetErrorHandler.restype = c_void_p
    x11.XMatchVisualInfo.argtypes = [c_void_p, c_int, c_int, c_int, POINTER(_XVisualInfo)]
    xext.XShmQueryExtension.argtypes = [c_void_p]
    xext.XShmCreateImage.restype = POINTER(_XImage)
    xext.XShmCreateImage.argtypes = [c_void_p, c_void_p, c_uint, c_int, c_void_p, POINTER(_ShmSegmentInfo), c_uint, c_uint]
    xext.XShmAttach.argtypes = [c_void_p, POINTER(_ShmSegmentInfo)]
    xext.XShmDetach.argtypes = [c_void_p, POINTER(_ShmSegmentInfo)]
    xext.XShmGetImage.argtypes = [c_void_p, c_ulong, POINTER(_XImage), c_int, c_int, c_ulong]
    libc.shmget.argtypes = [c_int, ctypes.c_size_t, c_int]
    libc.shmat.restype = c_void_p
    libc.shmat.argtypes = [c_int, c_void_p, c_int]
    libc.shmdt.argtypes = [c_void_p]
    libc.shmctl.argtypes = [c_int, c_int, c_void_p]
    _libs = (x11, xext, libc)
    return _libs


class ShmReader:
    """Reads rectangles of a window, pixmap or root window into shared memory and returns them as BGRA bytes.

    One reader owns one X connection and must be used from one thread. Its buffer
    follows the size and depth of the requested rectangle.
    """

    def __init__(self, libs: tuple[ctypes.CDLL, ctypes.CDLL, ctypes.CDLL], display: int) -> None:
        """Wrap an open connection. Use ``create`` instead.

        Args:
            libs: Loaded libraries.
            display: Xlib ``Display *``.
        """
        self._x11, self._xext, self._libc = libs
        self._display: int = display
        self._screen: int = self._x11.XDefaultScreen(display)
        self._info: Optional[_ShmSegmentInfo] = None
        self._image: Optional[ctypes._Pointer[_XImage]] = None
        self._key: tuple[int, int, int] = (0, 0, 0)

    @classmethod
    def create(cls) -> Optional["ShmReader"]:
        """Open a connection and check that SHM works.

        Returns:
            A reader, or None if SHM is disabled, unavailable (missing libraries, remote
            display, no extension). The first read checks buffer attachment.
        """
        if os.environ.get(DISABLE_VARIABLE):
            return None
        libs = _load()
        if libs is None:
            return None
        display: Optional[int] = libs[0].XOpenDisplay(None)
        if not display or not libs[1].XShmQueryExtension(display):
            if display:
                libs[0].XCloseDisplay(display)
            return None
        return cls(libs, display)

    def read(self, drawable: int, x: int, y: int, width: int, height: int, depth: int) -> Optional[bytes]:
        """Copy a rectangle of ``drawable`` out of shared memory.

        Args:
            drawable: XID of a window, pixmap or the root window.
            x: Left edge of the rectangle in the drawable.
            y: Top edge.
            width: Rectangle width in pixels.
            height: Rectangle height in pixels.
            depth: Depth of the drawable.

        Returns:
            ``width * height * 4`` BGRA bytes, or None if the server refused (the drawable is
            gone, unmapped, or of another depth) or SHM can't be set up for this size.
        """
        if not self._display or width <= 0 or height <= 0:
            return None
        with _errorTrap(self._x11, self._display) as errors:
            return self._read(drawable, x, y, width, height, depth, errors)

    def _read(self, drawable: int, x: int, y: int, width: int, height: int, depth: int, errors: list[int]) -> Optional[bytes]:
        """Read with the error trap installed, returning None on native failure."""
        if not self._ensure(width, height, depth, errors):
            return None
        assert self._image is not None and self._info is not None
        before: int = len(errors)
        ok: int = self._xext.XShmGetImage(self._display, drawable, self._image, x, y, ALL_PLANES)
        self._x11.XSync(self._display, 0)
        if not ok or len(errors) != before:
            return None
        image: _XImage = self._image.contents
        stride: int = image.bytes_per_line
        if (image.bits_per_pixel != 32 or image.byte_order != 0
                or stride < width * BYTES_PER_PIXEL):
            return None
        raw: bytes = ctypes.string_at(self._info.shmaddr, stride * height)
        if stride == width * BYTES_PER_PIXEL:
            return raw
        rows: np.ndarray = np.frombuffer(raw, dtype=np.uint8).reshape(height, stride)
        return rows[:, : width * BYTES_PER_PIXEL].tobytes()

    def close(self) -> None:
        """Release the shared memory and the connection."""
        if self._display:
            with _errorTrap(self._x11, self._display):
                self._release()
            self._x11.XCloseDisplay(self._display)
            self._display = 0

    def _ensure(self, width: int, height: int, depth: int, errors: list[int]) -> bool:
        """Make the shared buffer match a rectangle size and depth, creating it if needed.

        Returns:
            True if the buffer is ready.
        """
        if self._image is not None and self._key == (width, height, depth):
            return True
        self._release()
        visual = _XVisualInfo()
        if not self._x11.XMatchVisualInfo(self._display, self._screen, depth, TRUE_COLOR, byref(visual)):
            return False
        # XShmGetImage clears image masks for pixmaps. Check the visual instead.
        if (visual.red_mask, visual.green_mask, visual.blue_mask) != (0xFF0000, 0xFF00, 0xFF):
            return False
        info: _ShmSegmentInfo = _ShmSegmentInfo()
        image = self._xext.XShmCreateImage(self._display, visual.visual, depth, ZPIXMAP, None, byref(info), width, height)
        if not image:
            return False
        size: int = image.contents.bytes_per_line * image.contents.height
        if size <= 0 or image.contents.bits_per_pixel != 32:
            _DESTROY(image.contents.destroy_image)(image)
            return False
        shmid: int = self._libc.shmget(0, size, IPC_CREAT | 0o600)
        if shmid < 0:
            _DESTROY(image.contents.destroy_image)(image)
            return False
        address: Optional[int] = self._libc.shmat(shmid, None, 0)
        if address is None or address == c_void_p(-1).value:
            self._libc.shmctl(shmid, IPC_RMID, None)
            _DESTROY(image.contents.destroy_image)(image)
            return False
        info.shmid, info.shmaddr, info.readOnly = shmid, address, 0
        before: int = len(errors)
        image.contents.data = address
        attached: int = self._xext.XShmAttach(self._display, byref(info))
        self._x11.XSync(self._display, 0)
        self._libc.shmctl(shmid, IPC_RMID, None)
        if not attached or len(errors) != before:
            image.contents.data = None
            _DESTROY(image.contents.destroy_image)(image)
            self._libc.shmdt(address)
            return False
        self._info, self._image, self._key = info, image, (width, height, depth)
        return True

    def _release(self) -> None:
        """Detach and free the current shared buffer, if any."""
        if self._image is None or self._info is None:
            return
        self._xext.XShmDetach(self._display, byref(self._info))
        self._x11.XSync(self._display, 0)
        address: int = self._info.shmaddr
        self._image.contents.data = None
        _DESTROY(self._image.contents.destroy_image)(self._image)
        self._libc.shmdt(address)
        self._image, self._info, self._key = None, None, (0, 0, 0)
