"""FrameComposer: fits any frame size onto the fixed YUV420 canvas."""

import numpy as np
import unittest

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


def test_composer_reuses_its_buffer_and_black_fills_each_new_shape() -> None:
    composer = FrameComposer(320, 180)
    assert composer.frameBytes == 320 * 180 * 3 // 2
    wide = composer.compose(Frame(128, 36, bytes([255] * 4) * 128 * 36))
    assert wide[0] == 16 and wide[90 * 320 + 160] > 200
    tall = composer.compose(Frame(18, 90, bytes([255] * 4) * 18 * 90))
    assert tall[0] == 16 and tall[10 * 320] == 16 and tall[90 * 320 + 160] > 200
    assert tall.obj is wide.obj


def test_composer_survives_tiny_frames() -> None:
    assert len(FrameComposer(64, 36).compose(Frame(1, 1, bytes(4)))) == 64 * 36 * 3 // 2


if __name__ == "__main__":
    unittest.main()
