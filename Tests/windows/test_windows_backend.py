"""Exercise Windows provider contracts and the Windows encoder with real decoders."""
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import av
import numpy as np
from src.BackgroundDetection.Detection import WindowInfo
from src.BackgroundDetection.AudioDetection import AudioStream
from src.Configuration.DataTypes.RecordingSettings import RecordingSettings
from src.Media.ClipInfo import AppSpan, ClipInfo, readInfo
from src.Media.Probe import probe
from src.Platforms.Windows.AudioDetection import WindowsAudioDetection
from src.Platforms.Windows.AudioInput import processAudio
from src.Platforms.Windows.BufferEncoder import BufferEncoder
from src.Platforms.Windows.WindowProvider import WindowSource
from src.Recorder.Buffer import Buffer
from src.Recorder.Clipper import assemble
from src.Storage.ClipRepository import ClipRepository

pytestmark = pytest.mark.ffmpeg


class WindowsBackendTests(unittest.TestCase):
    def test_hwnd_bound_callbacks_survive_resize_and_stop(self):
        events = {}
        capture = MagicMock()
        capture.event.side_effect = lambda f: events.setdefault(f.__name__, f)
        factory = MagicMock(return_value=capture)
        w = WindowSource(WindowInfo(99, "Game", pid=901))
        with patch.dict(sys.modules, {"windows_capture": types.SimpleNamespace(WindowsCapture=factory)}), \
             patch("src.Platforms.Windows.WindowProvider.processOf", return_value=901):
            w.open()
            factory.assert_called_once_with(window_hwnd=99, cursor_capture=False)
            for height in (20, 32):
                pixels = np.full((height, 52, 4), 120, np.uint8)[:, :45]
                events["on_frame_arrived"](types.SimpleNamespace(width=45, height=height, frame_buffer=pixels), None)
                pixels[:] = 0
                frame = w.grab()
                self.assertEqual((frame.width, frame.height, len(frame.data)), (45, height, 45 * height * 4))
                self.assertTrue(all(x == 120 for x in frame.data))
                self.assertIsNone(w.grab())
            events["on_closed"]()
            self.assertIsNone(w.grab())
            w.close()
            w.close()
            capture.start_free_threaded.return_value.stop.assert_called_once()
        w = WindowSource(WindowInfo(99, "Game", pid=901))
        with patch.dict(sys.modules, {"windows_capture": types.SimpleNamespace(WindowsCapture=factory)}), \
             patch("src.Platforms.Windows.WindowProvider.processOf", return_value=902):
            with self.assertRaisesRegex(RuntimeError, "closed"):
                w.open()
        self.assertEqual(factory.call_count, 1)

    def test_same_executable_other_pid_cannot_supply_game_audio(self):
        fake = types.SimpleNamespace(streams=[AudioStream(90, "Game", "game.exe", 90)])
        self.assertIsNone(WindowsAudioDetection.streamFor(fake, WindowInfo(4, executable="game.exe", pid=91)))
        self.assertEqual(WindowsAudioDetection.streamFor(fake, WindowInfo(4, executable="game.exe", pid=90)).pid, 90)
        capture = MagicMock()
        capture.return_value.__enter__.return_value.target_pid = 90
        sink = MagicMock()
        with patch.dict(sys.modules, {"winaudio": types.SimpleNamespace(Capture=capture)}):
            with self.assertRaisesRegex(RuntimeError, "different process"):
                processAudio(91, "game.exe", sink)
        sink.write.assert_not_called()

    def test_pcm_reader_switches_sources_and_disconnects(self):
        import time
        from src.Platforms.Windows.BufferEncoder import PCMInput
        from src.Recorder.AudioFeeder import AudioSource
        states = []
        reader = PCMInput(lambda present, when: states.append(present))
        def source(sample):
            code = f"""import sys, time
payload = {sample!r} * 960
while True:
    sys.stdout.buffer.write(payload)
    sys.stdout.buffer.flush()
    time.sleep(.02)
"""
            return AudioSource(str(sample), (sys.executable, "-u", "-c", code))
        def waitFor(sample):
            end = time.monotonic() + 4
            while time.monotonic() < end:
                block = reader.take(960)
                if sample in block:
                    return block
                time.sleep(.01)
            self.fail("PCM source did not supply its marker")
        a, b = bytes((5, 0, 5, 0)), bytes((9, 0, 9, 0))
        try:
            reader.setSource(source(a))
            waitFor(a)
            reader.setSource(source(b))
            self.assertNotIn(a, waitFor(b))
            reader.setSource(None)
            self.assertEqual(reader.take(960), bytes(960 * 4))
            self.assertEqual(states, [True, False, True, False])
        finally:
            reader.close()

    def test_buffer_clip_library_and_selected_track(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            settings = RecordingSettings(storage_root=root, chunk_s=1, height=720, fps=30)
            settings.bufferDir.mkdir()
            encoder = BufferEncoder(settings, ["Game Audio", "Mic"], 1_700_000_000_000, settings.bufferDir, lambda *args: None)
            count = 48000 // settings.fps
            wave = (np.sin(2 * np.pi * np.arange(count) * 900 / 48000) * 6000).astype("<i2")
            mono = np.repeat(wave, 2).tobytes()
            luminance = np.full((720 * 3 // 2, 1280), 128, np.uint8)
            try:
                with patch.object(encoder.inputs[1], "take", return_value=mono):
                    for i in range(90):
                        luminance[:720] = 40 if i < 30 else 190
                        encoder.write(memoryview(luminance))
            finally:
                encoder.close()
            buffer = Buffer(settings.bufferDir, 1, 3600)
            chunks = buffer.chunks()
            self.assertEqual(len(chunks), 3)
            self.assertEqual(len(buffer.complete(True)), 2)
            now = datetime.now(timezone.utc)
            info = ClipInfo(id="ABC123", name="Two Games", game="B", created=now, start=now, duration_s=2,
                            spans=[AppSpan(game="A", start_s=0, end_s=1), AppSpan(game="B", start_s=1, end_s=2)])
            saved = assemble(chunks[:2], info, settings.appClipsDir / "B" / "ClipABC123.mkv")
            with av.open(str(saved)) as clip:
                shades = [f.to_ndarray(format="gray").mean() for f in clip.decode(video=0)]
            self.assertEqual(len(shades), 60)
            self.assertGreater(min(shades[30:]) - max(shades[:30]), 100)
            self.assertEqual(readInfo(saved).game, "B")
            self.assertEqual(probe(str(saved)).audioNames, ["Game Audio", "Mic"])
            with av.open(str(saved)) as clip:
                samples = np.concatenate([f.to_ndarray()[0] for f in clip.decode(audio=1)])
            self.assertGreater(np.abs(samples).mean(), .05)
            index = ClipRepository(root / "clips.sqlite3")
            index.index(saved)
            self.assertEqual(index.list("A")[0]["name"], "Two Games")
            self.assertEqual(index.list("A")[0]["path"], index.list("B")[0]["path"])

    def test_take_clip_from_the_main_window_opens_in_the_editor(self):
        import time
        from PySide6.QtWidgets import QApplication, QMessageBox
        from src.Configuration.Config import Config
        from src.Recorder.RecordingService import RecordingService
        from src.Recorder.WindowProvider import Frame
        from src.UI.MainWindow import MainWindow

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        frame = Frame(96, 64, bytes((15, 40, 200, 255)) * 96 * 64)
        source = MagicMock(label="Test Game")
        source.grab.return_value = frame

        def until(predicate):
            end = time.monotonic() + 12
            while not predicate():
                if time.monotonic() > end:
                    self.fail("Timed out waiting for Capture → Take Clip → Library")
                app.processEvents()
                time.sleep(.01)

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            settings = RecordingSettings(storage_root=root, chunk_s=1, height=720)
            with (patch.dict(Config.CONFIG, {"settings": settings, "audio": [], "windows": []}),
                  patch("src.Recorder.Capture.sys", types.SimpleNamespace(platform="win32")),
                  patch.object(QMessageBox, "warning") as warnings):
                service = RecordingService(None, MagicMock(), None)
                window = MainWindow(None, service)
                window.LibraryWidget.repository = ClipRepository(root / "library.sqlite3")
                try:
                    service.start()
                    service.startManual(source, "Test Game", "window")
                    until(lambda: len(service.buffer.complete(True)) >= 1)
                    window.QuickClip.click()
                    until(lambda: window.LibraryWidget.table.rowCount() == 1)
                    service.stopManual()
                    window.expand(window.LibraryPanel)
                    window.LibraryWidget.table.cellDoubleClicked.emit(0, 0)
                    self.assertIs(window.expandedPanel, window.EditorPanel)
                    self.assertTrue(window.EditorWidget.Export.isEnabled())
                    record, = window.LibraryWidget.repository.list("Test Game")
                    self.assertTrue(Path(record["path"]).is_file())
                    self.assertEqual(readInfo(Path(record["path"])).game, "Test Game")
                    self.assertFalse(warnings.called, warnings.call_args)
                finally:
                    service.shutdown()
                    window.EditorWidget.shutdown()
                    window.deleteLater()
                    app.processEvents()
