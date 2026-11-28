"""Accelerated rollover of real MKV segments at both supported history bounds."""
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest

from src.Recorder.ReplayBuffer import FPS, ReplayBuffer, SEGMENT_SECONDS


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools required")
class RetentionTests(unittest.TestCase):
    def test_history_rollover(self):
        for seconds in (3600, 7200):
            with self.subTest(seconds=seconds), TemporaryDirectory() as root:
                recorder = ReplayBuffer(root, 30, seconds)
                duration = seconds + 8
                recorder.start_input(["-f", "lavfi", "-i", f"color=size=16x16:rate=30:duration={duration}"])
                try:
                    deadline = time.monotonic() + 180
                    while recorder.process.poll() is None:
                        recorder.service()
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(0.025)
                    recorder._reader.join()
                    recorder.service()
                    parts = sorted(recorder.cache.glob("part-*.mkv"))
                    self.assertEqual(recorder.frames, duration * FPS)
                    self.assertEqual(len(parts), seconds // SEGMENT_SECONDS)
                    self.assertEqual(parts[0].name, "part-00000004.mkv")
                    interval = recorder.request_save()
                finally:
                    recorder.finish()
                clip = Path(root) / "clips" / (interval.name + ".mkv")
                subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(clip),
                                "-f", "null", "-"], check=True)
