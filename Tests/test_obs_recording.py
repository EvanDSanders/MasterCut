import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

try:
    import av
    import pylibobs
except ImportError as exc:
    raise unittest.SkipTest("Install requirements-obs.txt for the optional libobs comparison") from exc

from src.BackgroundDetection.Detection import WindowInfo
from src.Recorder import OBS


class RecordingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "clip.mkv"
        self.recording = OBS.WindowRecording(self.path)
        self.info = WindowInfo(42, "Notes: #1", "Notepad", "Notepad.exe", 11)
        self.recording.context = Mock()
        self.read_window = Mock(return_value=self.info)
        self.source = self.patch("Source").create.return_value
        self.source.width, self.source.height = 0, 0
        for name in ("Scene", "load_capture_modules", "get_lib", "VideoEncoder", "AudioEncoder"):
            self.patch(name)
        self.output = self.patch("Output").create.return_value
        self.output.start.return_value = True
        self.output.last_error = None
        self.output.total_frames = 3
        self.output.stop.side_effect = lambda **kw: self.recording.stopped.set()

    def patch(self, name):
        ctx = patch.object(OBS, name)
        self.addCleanup(ctx.stop)
        return ctx.start()

    def start(self):
        self.recording.select(self.info, self.read_window)
        self.source.width, self.source.height = 640, 480
        self.recording.poll()

    def test_latches_first_window_and_waits_for_capture(self):
        self.recording.select(self.info, self.read_window)
        OBS.Source.create.assert_called_once()
        settings = OBS.Source.create.call_args.args[2]
        self.assertEqual(settings["window"], "Notes#3A #221:Notepad:Notepad.exe")
        self.recording.poll()
        self.assertIsNone(self.recording.partial)
        self.recording.select(WindowInfo(103, "Chrome", "Browser", "chrome.exe", 22), self.read_window)
        self.source.width, self.source.height = 640, 480
        self.recording.poll()
        self.recording.poll()
        self.output.start.assert_called_once()
        OBS.Source.create.assert_called_once()
        self.assertEqual(self.read_window.call_args.args, (42,))
        self.read_window.return_value = None
        self.assertTrue(self.recording.poll())

    def test_cancel_before_match_creates_no_file(self):
        self.recording.close(publish=True)
        self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_capture_timeout(self):
        self.recording.select(self.info, self.read_window)
        self.recording.deadline = 0
        with self.assertRaisesRegex(RuntimeError, "no window frames"):
            self.recording.poll()
        self.assertIsNone(self.recording.partial)

    def test_existing_recording_is_protected(self):
        self.path.write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            OBS.WindowRecording(self.path)
        self.assertEqual(self.path.read_bytes(), b"original")

    def test_corrupt_output_is_retained_as_partial(self):
        self.start()
        self.recording.partial.write_bytes(b"invalid video")
        with self.assertRaises(av.error.InvalidDataError):
            self.recording.close(publish=True)
        self.assertFalse(self.path.exists())
        self.assertTrue(self.recording.partial.exists())

    def test_saves_decodable_mkv_after_stop(self):
        self.start()
        with av.open(str(self.recording.partial), "w", format="matroska") as media:
            stream = media.add_stream("libx264", rate=30)
            stream.width = stream.height = 64
            stream.pix_fmt = "yuv420p"
            for _ in range(3):
                media.mux(stream.encode(av.VideoFrame(64, 64, "yuv420p")))
            media.mux(stream.encode())
        self.recording.close(publish=True)
        self.output.stop.assert_called_once()
        self.assertFalse(self.recording.partial.exists())
        with av.open(str(self.path)) as media:
            self.assertEqual(len(list(media.decode(video=0))), 3)
