import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.Recorder.WindowRecorder import WindowRecorder, window_input


class WindowInputTests(unittest.TestCase):
    def test_native_handles(self):
        self.assertEqual(window_input(37, "win32")[-1], "hwnd=37")
        self.assertEqual(window_input(37, "linux", ":4")[-4:], ["-window_id", "37", "-i", ":4"])

    def test_graphics_capture_uses_only_the_selected_window(self):
        self.assertEqual(window_input(987654, "win32", backend="wgc"),
                         ["-f", "lavfi", "-i", "gfxcapture=hwnd=987654:capture_cursor=0:"
                          "max_framerate=30,hwdownload,format=bgra,format=yuv420p"])
        with self.assertRaises(ValueError):
            window_input(0, "win32", backend="wgc")
        with self.assertRaises(ValueError):
            window_input(17, "linux", ":0", backend="wgc")

    def test_missing_source(self):
        for args in [(0, "win32"), (37, "linux", None)]:
            with self.assertRaises(ValueError):
                window_input(*args)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools required")
class MediaTests(unittest.TestCase):
    def test_playable_recording(self):
        with tempfile.TemporaryDirectory() as root:
            recorder = WindowRecorder(root)
            recorder.start_input(["-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=2"])
            recorder.process.wait(timeout=15)
            output = recorder.finish()
            frames = subprocess.check_output([
                "ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(output)])
            self.assertEqual(int(frames), 60)
            subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(output),
                            "-f", "null", "-"], check=True)

    def test_bad_input_never_published(self):
        with tempfile.TemporaryDirectory() as root:
            recorder = WindowRecorder(root)
            recorder.start_input(["-i", str(Path(root) / "missing.mkv")])
            with self.assertRaises(RuntimeError):
                recorder.finish()
            self.assertFalse(any(Path(root).rglob("recording.mkv")))
