"""Integration checks with real encoded media and isolated configuration/state folders."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from src.Configuration.Config import Config, ReadWrite
from src.Configuration.Config.Profile import Profile
from src.Media.Export import export_mp4, probe
from src.Recorder.Timeline import Timeline
from src.Storage.ClipRepository import ClipRepository


def wait_frames(timeline, frames):
    end = time.monotonic() + 15
    while timeline.active.buffer.frames < frames:
        if timeline.active.buffer.process.poll() is not None:
            timeline.active.buffer._reader.join()
            if timeline.active.buffer.frames >= frames:
                return
            raise AssertionError(timeline.active.buffer.log.read_text())
        if time.monotonic() > end:
            raise TimeoutError("No capture progress.")
        timeline.service()
        time.sleep(.02)


def pixel_sequence(path):
    data = subprocess.check_output(["ffmpeg", "-v", "error", "-xerror", "-i", str(path), "-an", "-vf",
                                    "scale=1:1", "-pix_fmt", "rgb24", "-fps_mode", "passthrough", "-threads", "1", "-f", "rawvideo", "-"])
    return [tuple(data[n:n+3]) for n in range(0, len(data), 3)]


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools required")
class DesktopPipelineTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.profile = Profile(cache_root=self.root/"cache", media_root=self.root/"media")
        self.repo = ClipRepository(self.root/"state"/"clips.sqlite3")

    def test_mixed_games_tracks_and_precise_export(self):
        timeline = Timeline(self.profile, self.repo)
        jobs = []
        try:
            for name, color, dims in (("A", "red", "128x96"), ("B", "blue", "96x128")):
                tracks = [["-f", "lavfi", "-i", f"sine=frequency={hz}:sample_rate=48000:duration=3"]
                          for hz in (440, 880)]
                timeline.start(name, ["-f", "lavfi", "-i", f"color={color}:s={dims}:r=30:d=3"],
                               extra_audio=tracks, track_names=("Game audio", "Microphone"))
                wait_frames(timeline, 90)
                timeline.seal()
            jobs.append(timeline.save(0, 180))
            jobs.append(timeline.save(30, 150))
            with self.assertRaisesRegex(ValueError, "Two clips"):
                timeline.save()
        finally:
            results = timeline.close()
        self.assertCountEqual(results, jobs)
        for app in ("A", "B"):
            self.assertEqual({r["path"] for r in self.repo.list(app)}, set(map(str, jobs)))
        self.assertEqual([r["id"] for r in self.repo.list("A")], [r["id"] for r in self.repo.list("B")])
        self.assertEqual(self.repo.list(day="1999-01-01"), [])
        pixels = pixel_sequence(jobs[0])
        self.assertEqual(len(pixels), 180)
        self.assertTrue(all(r>b+50 for r, g, b in pixels[:90]))
        self.assertTrue(all(b>r+50 for r, g, b in pixels[90:]))
        self.assertEqual(probe(jobs[0]).audio, ("Game audio", "Microphone"))
        before = hashlib.sha256(jobs[0].read_bytes()).digest()
        mp4 = export_mp4(jobs[0], self.root/"trim.mp4", .5, 5.5, (1,))
        info = probe(mp4)
        self.assertLessEqual(abs(info.duration-5), 1/30)
        self.assertEqual(info.audio, ("Microphone",))
        raw = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(mp4), "-map", "0:a",
                                       "-t", "0.5", "-ac", "1", "-ar", "48000", "-f", "s16le", "-"])
        from array import array
        samples = array("h"); samples.frombytes(raw)
        cycles = sum(a<=0<b for a,b in zip(samples, samples[1:]))
        self.assertAlmostEqual(cycles*48000/len(samples), 880, delta=4)
        self.assertEqual(hashlib.sha256(jobs[0].read_bytes()).digest(), before)
        with self.assertRaisesRegex(ValueError, "new .mp4"):
            export_mp4(jobs[0], mp4, 0, 1, ())

    def test_recovery_after_file_publish_before_index_commit(self):
        timeline = Timeline(self.profile, self.repo)
        timeline.start("A", ["-f", "lavfi", "-i", "color=s=32x32:r=30:d=1"])
        wait_frames(timeline, 30)
        path = timeline.save()
        with patch.object(self.repo, "add", side_effect=OSError("simulated index failure")):
            result = timeline.close()
        self.assertIsInstance(result[0], OSError)
        self.assertTrue(path.is_file())
        self.assertEqual(self.repo.list(), [])
        for _ in range(2):
            self.assertEqual(self.repo.recover(self.profile.media_root), [])
        self.assertEqual(len(self.repo.list("A")), 1)

    def test_full_length_desktop_replays_end_at_their_own_markers(self):
        from Tests.test_replay import decoded_markers, marker_source
        timeline = Timeline(self.profile, self.repo)
        try:
            timeline.start("Game", marker_source(self.root/"numbers.raw", 40*30, readrate=4))
            wait_frames(timeline, 32*30)
            first = timeline.end
            path1 = timeline.save(end=first)
            wait_frames(timeline, first + 60)
            second = timeline.end
            path2 = timeline.save(end=second)
        finally:
            timeline.close()
        for path, trigger in ((path1, first), (path2, second)):
            self.assertEqual(decoded_markers(path, normalized=True), list(range(trigger-900, trigger)))
        self.assertEqual(len(self.repo.list("Game")), 2)

    def test_manual_pause_resume_preserves_earlier_part(self):
        timeline = Timeline(self.profile, self.repo, manual=True)
        for color in ("red", "green"):
            timeline.start("Display 1", ["-f", "lavfi", "-i", f"color={color}:s=32x32:r=30:d=1"])
            wait_frames(timeline, 30)
            timeline.seal()
        result, = timeline.close(save_manual=True)
        self.assertEqual(len(pixel_sequence(result)), 60)
        self.assertEqual(len(self.repo.list("Display 1")), 1)

    def test_accepted_save_survives_process_exit_before_assembly(self):
        from src.Storage.SaveRecovery import recover_saves
        child = """
import os, sys
from pathlib import Path
from src.Configuration.Config.Profile import Profile
from src.Recorder.Timeline import Timeline
from src.Storage.ClipRepository import ClipRepository
from Tests.test_desktop_pipeline import wait_frames
root = Path(sys.argv[1])
profile = Profile(cache_root=root/'cache', media_root=root/'media')
timeline = Timeline(profile, ClipRepository(root/'state/clips.sqlite3'))
timeline.start('Recovered game', ['-f','lavfi','-i','color=red:s=64x64:r=30:d=1'])
wait_frames(timeline, 30)
timeline.seal()
timeline.save()
os._exit(77)
"""
        run = subprocess.run([sys.executable, "-c", child, str(self.root)], timeout=30)
        self.assertEqual(run.returncode, 77)
        self.assertEqual(self.repo.list(), [])
        cache, = self.profile.cache_root.glob("mastercut-*")
        unrelated = cache / "keep-me.txt"
        unrelated.write_text("user file")
        messages = recover_saves(self.profile, self.repo)
        self.assertEqual(len(messages), 1)
        self.assertTrue(messages[0].startswith("Recovered "), messages)
        clip, = self.repo.list("Recovered game")
        self.assertEqual(len(pixel_sequence(clip["path"])), 30)
        self.assertEqual(recover_saves(self.profile, self.repo), [])
        self.assertEqual(list(cache.iterdir()), [unrelated])

    def test_session_rejects_redirected_cache(self):
        self.profile.media_root.mkdir()
        try:
            self.profile.cache_root.symlink_to(self.profile.media_root, target_is_directory=True)
        except OSError:
            self.skipTest("Cannot create a directory symlink on this installation")
        with self.assertRaisesRegex(ValueError, "redirected"):
            Timeline(self.profile, self.repo)
        self.assertEqual(list(self.profile.media_root.iterdir()), [])

    def test_legacy_rules_load_and_profile_roundtrip(self):
        state = Config.CONFIG.copy()
        self.addCleanup(Config.CONFIG.update, state)
        cfg = self.root/"settings.json"
        cfg.write_text('{"version":1,"windows":[{"match_type":"glob","pattern":"*.exe","name":"Old game"}]}')
        self.assertTrue(ReadWrite.load(cfg))
        self.assertEqual(Config.CONFIG["profile"].clip_seconds, 30)
        Config.CONFIG["profile"] = self.profile.model_copy(update={"history_minutes":120,"clip_seconds":15})
        self.assertTrue(ReadWrite.save(cfg))
        self.assertTrue(ReadWrite.load(cfg))
        self.assertEqual(Config.CONFIG["profile"].history_minutes, 120)
        self.assertEqual(Config.CONFIG["profile"].clip_seconds, 15)
        self.assertEqual(Config.getEnabledWindows()[0].name,"Old game")
