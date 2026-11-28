"""Decode and measure a marked A/V event after rolling capture and replay export."""
from array import array
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from src.Recorder.ReplayBuffer import ReplayBuffer


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools required")
class GameAudioTests(unittest.TestCase):
    def test_overlapping_saves_keep_timed_tone_and_silence(self):
        # Input is black and silent until t=4.2, then flashes white and sounds for 0.5 s.
        video = "color=black:s=64x32:r=30:d=7,drawbox=c=white:t=fill:enable='between(t,4.2,4.699)'"
        audio = "aevalsrc=0.5*sin(2*PI*880*t)*between(t\\,4.2\\,4.7):s=48000:d=7"
        with tempfile.TemporaryDirectory() as root:
            r = ReplayBuffer(root, clip_seconds=4)
            r.start_input(["-f", "lavfi", "-i", video], ["-f", "lavfi", "-i", audio])
            r.process.wait(timeout=15)
            r._reader.join()
            full = r.request_save()
            r.clip_seconds = 3
            short = r.request_save()
            reports = r.finish()
            self.assertEqual(r.failed_saves, 0, reports)
            for save in (full, short):
                clip = Path(root) / "clips" / (save.name + ".mkv")
                def decode(track, options):
                    return subprocess.check_output(["ffmpeg", "-v", "error", "-xerror",
                                                    "-i", str(clip), "-map", track, *options, "-"])
                samples = array("h")
                samples.frombytes(decode("0:a", ["-f", "s16le", "-ac", "1", "-ar", "48000"]))
                frames = decode("0:v", ["-vf", "scale=1:1", "-pix_fmt", "gray", "-f", "rawvideo"])
                onset = next(i for i, v in enumerate(samples) if abs(v) > 800) / 48000
                flash = next(i for i, v in enumerate(frames) if v > 200) / 30
                self.assertAlmostEqual(flash, 4.2 - save.first / 30, delta=1/30)
                self.assertAlmostEqual(onset, flash, delta=0.045)
                self.assertLess(max(abs(v) for v in samples[-12000:]), 50)
                signal = samples[int((onset + .1) * 48000):int((onset + .3) * 48000)]
                cycles = sum(x <= 0 < y for x, y in zip(signal, signal[1:]))
                self.assertAlmostEqual(cycles / .2, 880, delta=10)
