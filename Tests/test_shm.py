"""SHM and fallback checks using only synthetic test pixels, not the user's desktop.

Run ``python -m unittest Tests.test_shm`` in an X11 session for native checks.
Native checks skip when DISPLAY or MIT-SHM is unavailable.
"""

import os
import unittest
from unittest.mock import patch

import numpy as np

from src.Platforms.LinuxX11.Shm import ShmReader
from src.Recorder.Capture import FrameComposer
from src.Recorder.WindowProvider import Frame


class ComposerTests(unittest.TestCase):
    """Check the shared encoder format for both capture paths."""

    def test_yuv_size_and_letterbox(self) -> None:
        """Both input sizes produce exactly one fixed-size YUV420 frame."""
        composer = FrameComposer(320, 180)
        for width, height in ((64, 64), (128, 72), (66, 38)):
            pixels = np.full((height, width, 4), 255, dtype=np.uint8)
            result = composer.compose(Frame(width, height, pixels.tobytes()))
            self.assertEqual(len(result), 320 * 180 * 3 // 2)
            self.assertGreater(result[90 * 320 + 160], 200)
        square = composer.compose(Frame(64, 64, bytes([255]) * (64 * 64 * 4)))
        self.assertEqual(square[90 * 320], 16)

    def test_disabled(self) -> None:
        """The diagnostic override avoids loading native SHM libraries."""
        with patch.dict(os.environ, {"MASTERCUT_NO_SHM": "1"}):
            self.assertIsNone(ShmReader.create())


@unittest.skipUnless(os.environ.get("DISPLAY"), "Requires an X11 session")
class NativeShmTests(unittest.TestCase):
    """Exercise native reads, resize and failure with private X11 pixmaps."""

    def setUp(self) -> None:
        """Create a native reader and an independent X connection."""
        from Xlib import display

        self.reader = ShmReader.create()
        if self.reader is None:
            self.skipTest("MIT-SHM unavailable")
        self.addCleanup(self.reader.close)
        self.connection = display.Display()
        self.addCleanup(self.connection.close)
        self.root = self.connection.screen().root

    def test_resize_and_pixel_equivalence(self) -> None:
        """SHM reads match socket bytes, including after buffer reallocation."""
        from Xlib import X

        depth = self.connection.screen().root_depth
        for width, height in ((64, 32), (123, 75), (32, 16)):
            pixmap = self.root.create_pixmap(width, height, depth)
            gc = pixmap.create_gc(foreground=0x123456)
            try:
                pixmap.fill_rectangle(gc, 0, 0, width, height)
                self.connection.sync()
                shm = self.reader.read(pixmap.id, 0, 0, width, height, depth)
                if shm is None:
                    self.skipTest("Server rejected SHM or uses an unsupported pixel format")
                socket = pixmap.get_image(0, 0, width, height, X.ZPixmap, 0xFFFFFFFF)
                self.assertEqual(len(shm), width * height * 4)
                self.assertEqual(shm, bytes(socket.data))
            finally:
                gc.free()
                pixmap.free()
                self.connection.sync()

    def test_invalid_drawable_and_double_close(self) -> None:
        """Native errors return None rather than terminating the host process."""
        depth = self.connection.screen().root_depth
        self.assertIsNone(self.reader.read(0, 0, 0, 64, 32, depth))
        self.reader.close()
        self.reader.close()
        self.assertIsNone(self.reader.read(self.root.id, 0, 0, 64, 32, depth))

    def test_window_fallback_and_resize(self) -> None:
        """A failed SHM path serves socket frames and disables itself after three failures."""
        from Xlib import X
        from src.BackgroundDetection.Detection import WindowInfo
        from src.Platforms.LinuxX11.WindowProvider import X11WindowSource

        window = self.root.create_window(
            0, 0, 64, 32, 0, self.connection.screen().root_depth,
            X.InputOutput, X.CopyFromParent, override_redirect=True, background_pixel=0x123456,
        )
        self.addCleanup(window.destroy)
        window.map()
        self.connection.sync()
        source = X11WindowSource(WindowInfo(window.id))
        source.open()
        try:
            self.assertIsNotNone(source.grab())
            if source._shm is None:
                self.skipTest("SHM unavailable for window source")
            with patch.object(source._shm, "read", return_value=None):
                for _ in range(3):
                    self.assertIsNotNone(source.grab())
            self.assertFalse(source.usesShm)
            window.configure(width=96, height=48)
            self.connection.sync()
            frame = source.grab()
            self.assertIsNotNone(frame)
            self.assertEqual((frame.width, frame.height), (96, 48))
        finally:
            source.close()

    def test_desktop_fallback(self) -> None:
        """Exercise the desktop grab path against a private pixmap, without reading the desktop."""
        from src.Platforms.LinuxX11.WindowProvider import X11DesktopSource

        pixmap = self.root.create_pixmap(64, 32, self.connection.screen().root_depth)
        self.connection.sync()
        source = X11DesktopSource()
        source._display = self.connection
        source._root = pixmap
        source._rect = (0, 0, 64, 32)
        source._shm = self.reader
        try:
            with patch.object(self.reader, "read", return_value=None):
                for _ in range(3):
                    frame = source.grab()
                    self.assertIsNotNone(frame)
                    self.assertEqual(len(frame.data), 64 * 32 * 4)
            self.assertFalse(source.usesShm)
        finally:
            pixmap.free()


if __name__ == "__main__":
    unittest.main()
