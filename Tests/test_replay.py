import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from src.Recorder.ReplayBuffer import FPS, ReplayBuffer


def marker_source(path, count, readrate=1):
    """Each frame is 12 vertical bits, least significant on the left."""
    with path.open("wb") as raw:
        for frame in range(count):
            row = b"".join(bytes([220 if frame & (1 << bit) else 32]) * 8 for bit in range(12))
            raw.write(row * 32)
    return ["-readrate", str(readrate), "-f", "rawvideo", "-pixel_format", "gray", "-video_size", "96x32",
            "-framerate", str(FPS), "-i", str(path)]


def decoded_markers(path, normalized=False):
    # Sample the middle row in normalized, letterboxed desktop output.
    resize = ["-vf", "crop=iw:2:0:ih/2,scale=96:32"] if normalized else []
    raw = subprocess.check_output([
        "ffmpeg", "-loglevel", "error", "-xerror", "-i", str(path), "-an", *resize, "-pix_fmt", "gray",
        "-f", "rawvideo", "-threads", "1", "-"])
    return [sum(1 << bit for bit in range(12) if raw[start + bit * 8 + 4] > 128)
            for start in range(0, len(raw), 96 * 32)]


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools required")
class ReplayTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def wait_for(self, condition, buffer):
        deadline = time.monotonic() + 15
        while not condition():
            buffer.service()
            if time.monotonic() >= deadline:
                self.fail(f"Timed out at frame {buffer.frames}")
            time.sleep(0.015)

    def test_recorded_frame_ranges_pins_eviction_and_stop(self):
        buffer = ReplayBuffer(self.root / "recordings with spaces", clip_seconds=2, history_seconds=3)
        # Hold the first assembly while capture continues past its eviction time.
        original = buffer._assemble
        gate = threading.Event()
        def slow_save(interval):
            if not gate.wait(15):
                raise TimeoutError("test gate")
            return original(interval)

        with patch.object(buffer, "_assemble", slow_save):
            buffer.start_input(marker_source(self.root / "markers.raw", 255))
            try:
                self.wait_for(lambda: buffer.frames >= 20, buffer)
                cold = buffer.request_save()
                self.wait_for(lambda: buffer.frames >= 85, buffer)
                first = buffer.request_save()
                self.wait_for(lambda: buffer.frames >= 104, buffer)
                second = buffer.request_save()
                self.wait_for(lambda: buffer.frames >= 160, buffer)
                buffer.service()
                self.assertTrue(buffer._part(0).exists())
                gate.set()
                self.wait_for(lambda: not buffer._part(0).exists(), buffer)
                tail = buffer.request_save()
            finally:
                gate.set()
                buffer.finish()
        self.assertEqual(buffer.failed_saves, 0)
        self.assertEqual(cold.first, 0)
        self.assertLess(cold.end, 60)
        self.assertTrue(first.first < second.first < first.end < second.end)
        for interval in (cold, first, second, tail):
            clip = buffer.root / "clips" / (interval.name + ".mkv")
            self.assertEqual(decoded_markers(clip), list(range(interval.first, interval.end)))
        self.assertFalse(buffer.cache.exists())

    def test_two_full_length_replays(self):
        buffer = ReplayBuffer(self.root / "replays")
        buffer.start_input(marker_source(self.root / "timeline.raw", 39 * FPS, readrate=5))
        try:
            self.wait_for(lambda: buffer.frames >= 32 * FPS, buffer)
            first = buffer.request_save()
            self.wait_for(lambda: buffer.frames >= first.end + 2 * FPS, buffer)
            second = buffer.request_save()
        finally:
            buffer.finish()
        self.assertEqual(buffer.failed_saves, 0)
        self.assertNotEqual(first.name, second.name)
        self.assertLess(second.first, first.end)
        for interval in (first, second):
            self.assertEqual(interval.end - interval.first, 30 * FPS)
            path = buffer.root / "clips" / (interval.name + ".mkv")
            self.assertEqual(decoded_markers(path), list(range(interval.first, interval.end)))

    def test_controller_pipe_loss_closes_capture(self):
        buffer = ReplayBuffer(self.root, clip_seconds=1)
        buffer.start_input(["-re", "-f", "lavfi", "-i", "testsrc2=size=64x32:rate=30"])
        try:
            self.wait_for(lambda: buffer.frames >= 15, buffer)
            interval = buffer.request_save()
            buffer.process.stdin.close()
            self.assertEqual(buffer.process.wait(timeout=8), 0)
        finally:
            buffer.finish()
        self.assertTrue((self.root / "clips" / (interval.name + ".mkv")).is_file())

    def test_capture_failure_preserves_previous_clip(self):
        clips = self.root / "clips"
        clips.mkdir()
        prior = clips / "prior.mkv"
        prior.write_bytes(b"prior clip")
        buffer = ReplayBuffer(self.root)
        buffer.start_input(["-i", str(self.root / "missing")])
        with self.assertRaisesRegex(RuntimeError, "capture.log"):
            buffer.finish()
        self.assertEqual(prior.read_bytes(), b"prior clip")
        self.assertTrue(buffer.log.read_bytes().strip())
        self.assertEqual(list(clips.iterdir()), [prior])

    def test_failed_assembly_retains_cache_and_reports_failure(self):
        buffer = ReplayBuffer(self.root, clip_seconds=1)
        buffer.start_input(["-f", "lavfi", "-i", "testsrc2=size=64x32:rate=30:duration=1"])
        buffer.process.wait(timeout=10)
        buffer._reader.join()
        buffer.request_save()
        with patch.object(buffer, "_assemble", side_effect=OSError("disk full")):
            messages = buffer.finish()
        self.assertEqual(buffer.failed_saves, 1)
        self.assertIn("disk full", messages[0])
        self.assertTrue(buffer.cache.exists())

    def test_waiting_limits_and_low_space(self):
        buffer = ReplayBuffer(self.root)
        with self.assertRaisesRegex(ValueError, "first recorded frame"):
            buffer.request_save()
        with self.assertRaises(ValueError):
            ReplayBuffer(self.root, clip_seconds=180, history_seconds=60)
        with patch("shutil.disk_usage") as space:
            space.return_value.free = 100
            with self.assertRaisesRegex(RuntimeError, "512 MiB"):
                buffer.start_input([])
        self.assertEqual(list(self.root.iterdir()), [])
