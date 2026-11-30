import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from mastercut.settings import Settings
from mastercut.storage import Storage
from mastercut.capture import ObsCapture
from mastercut.media import MediaService
from mastercut.service import RecordingService, ApplicationMonitor


class FakeObs:
    def __init__(self, storage):
        self.storage = storage
        self.calls = []
        self.buffer = False
        self.recording = False
        self.last = ""
        self.profile = "MasterCut"
        self.params = {"Mode": "Simple", "FilePath": str(storage.recordings),
                       "RecFormat2": "mkv", "AutoRemux": "false", "RecRB": "true", "RecRBTime": "180"}

    def send(self, name, data=None, raw=False):
        self.calls.append(name)
        if name == "GetProfileList": return {"currentProfileName": self.profile}
        if name == "GetSceneCollectionList": return {"currentSceneCollectionName": "MasterCut"}
        if name == "GetProfileParameter": return {"parameterValue": self.params.get(data["parameterName"])}
        if name == "GetSceneList": return {"scenes": [{"sceneName": "MasterCut Desktop"}, {"sceneName": "Game"}]}
        if name == "GetReplayBufferStatus": return {"outputActive": self.buffer}
        if name == "GetRecordStatus": return {"outputActive": self.recording}
        if name == "StartReplayBuffer": self.buffer = True
        if name == "StopReplayBuffer": self.buffer = False
        if name == "StartRecord": self.recording = True
        if name == "GetLastReplayBufferReplay": return {"savedReplayPath": self.last}
        if name == "SaveReplayBuffer":
            path = self.storage.recordings / f"replay{len(self.calls)}.mkv"
            path.write_bytes(b"fake media")
            self.last = str(path)
        if name == "StopRecord":
            self.recording = False
            path = self.storage.recordings / "recording.mkv"
            path.write_bytes(b"fake media")
            return {"outputPath": str(path)}
        return {}


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = Settings(self.temp.name, min_free_mb=0, applications={"game.exe": "Game"})
        self.storage = Storage(self.temp.name, 0)
        self.client = FakeObs(self.storage)
        self.engine = ObsCapture(self.settings, self.storage, self.client, save_timeout=0.01)
        self.service = RecordingService(self.engine, self.storage)

    def test_command_lock_contention_and_release(self):
        with self.storage.command_lock():
            with self.assertRaises(RuntimeError):
                with self.storage.command_lock():
                    pass
        with self.storage.command_lock():
            pass

    def test_settings_round_trip(self):
        path = Path(self.temp.name) / "settings.json"
        self.settings.save(path)
        self.assertEqual(Settings.load(path), self.settings)

    def test_bad_settings(self):
        with self.assertRaises(ValueError): Settings("relative")
        with self.assertRaises(ValueError): Settings(self.temp.name, clip_seconds=0)

    def test_path_escape_rejected(self):
        with self.assertRaises(ValueError): self.storage.inside(Path(self.temp.name) / ".." / "outside.mkv")

    def test_symlink_escape_rejected(self):
        link = Path(self.temp.name) / "escape"
        try: link.symlink_to(Path(self.temp.name).parent, target_is_directory=True)
        except OSError: self.skipTest("Symlink permission unavailable")
        with self.assertRaises(ValueError): self.storage.inside(link / "outside.mkv")

    def test_start_save_stop(self):
        self.service.start_buffer("Game", "game.exe")
        row = self.service.save_clip()
        self.assertTrue(Path(row["path"]).is_file())
        self.assertEqual(row["application"], "game.exe")
        self.assertTrue(self.client.buffer)
        self.service.stop_buffer()
        self.assertFalse(self.client.buffer)

    def test_wrong_profile_blocks_start(self):
        self.client.profile = "Personal"
        with self.assertRaises(RuntimeError): self.service.start_buffer("Game")
        self.assertNotIn("StartReplayBuffer", self.client.calls)

    def test_outside_obs_path_blocks_start(self):
        self.client.params["FilePath"] = str(Path(self.temp.name).parent)
        with self.assertRaises(RuntimeError): self.service.start_buffer("Game")

    def test_clip_requires_active_buffer(self):
        with self.assertRaises(RuntimeError): self.service.save_clip()
        self.assertNotIn("SaveReplayBuffer", self.client.calls)

    def test_scene_change_during_recording_blocked(self):
        self.service.start_recording("Game")
        with self.assertRaises(RuntimeError): self.service.start_buffer("MasterCut Desktop")

    def test_stop_works_when_disk_low(self):
        self.service.start_recording("Game")
        with patch.object(self.storage, "check_space", side_effect=OSError("Full")):
            self.assertEqual(self.service.stop_recording()["kind"], "recording")

    def test_low_space_prevents_start(self):
        with patch.object(self.storage, "check_space", side_effect=OSError("Full")):
            with self.assertRaises(OSError): self.service.start_buffer("Game")
        self.assertNotIn("StartReplayBuffer", self.client.calls)

    def test_register_idempotent_and_filter(self):
        self.service.start_buffer("Game", "game.exe")
        clip = self.service.save_clip()
        self.assertEqual(self.storage.register(clip["path"])["id"], clip["id"])
        self.assertEqual(len(self.storage.list("game.exe")), 1)
        self.assertEqual(self.storage.list("other.exe"), [])

    def test_monitor_owns_only_its_session(self):
        watcher = ApplicationMonitor(self.service, self.settings.applications)
        watcher.tick({"GAME.EXE"})
        self.assertTrue(self.client.buffer)
        watcher.tick(set())
        self.assertFalse(self.client.buffer)
        self.service.start_buffer("MasterCut Desktop")
        watcher.tick({"game.exe"})
        watcher.close()
        self.assertTrue(self.client.buffer)

    def test_timeout_never_registers_stale_replay(self):
        self.service.start_buffer("Game")
        previous = self.service.save_clip()
        original = self.client.send
        def stuck(name, data=None, raw=False):
            if name == "SaveReplayBuffer": return {}
            return original(name, data, raw)
        self.client.send = stuck
        with self.assertRaises(TimeoutError): self.service.save_clip()
        self.assertEqual(len(self.storage.list()), 1)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class MediaIntegrationTests(unittest.TestCase):
    def test_real_trim_remux_and_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Storage(directory, 0)
            media = MediaService(Settings(directory, min_free_mb=0), storage)
            source = storage.recordings / "sample.mkv"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30",
                            "-f", "lavfi", "-i", "sine=frequency=440", "-t", "3", "-c:v", "libx264",
                            "-c:a", "aac", str(source)], check=True, timeout=30)
            whole = media.export(source)
            self.assertTrue(Path(whole["path"]).is_file())
            trim = media.export(source, 0.5, 1.5, [])
            info = media.probe(trim["path"])
            self.assertAlmostEqual(float(info["format"]["duration"]), 1.0, delta=0.12)
            self.assertFalse(any(s["codec_type"] == "audio" for s in info["streams"]))
            for start, end in ((-1, 2), (2, 1), (0, 100), (float("nan"), 2)):
                with self.assertRaises(ValueError): media.export(source, start, end)
            with self.assertRaises(ValueError): media.export(source, audio_tracks=[5])
            original_run = subprocess.run
            def fail_export(args, **kwargs):
                if args[0] == "ffmpeg":
                    Path(args[-1]).write_bytes(b"partial")
                    return subprocess.CompletedProcess(args, 1, "", "simulated encoder failure")
                return original_run(args, **kwargs)
            with patch("mastercut.media.subprocess.run", side_effect=fail_export):
                with self.assertRaisesRegex(RuntimeError, "simulated encoder failure"):
                    media.export(source)
            self.assertEqual(len(storage.list()), 2)
            self.assertEqual(list(storage.exports.glob("*.partial.mp4")), [])
