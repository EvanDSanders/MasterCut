"""Regression tests for opening recorder media in the PyAV editor."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import av
import numpy as np

from src.Media.Audio import TrackSettings, decodeAudioStream
from src.Media.Export import ExportTrack, FORMATS, exportClip
from src.Media.Probe import probe


def make_fixture(path):
    rate = 44100
    with av.open(str(path), "w") as out:
        video = out.add_stream("mpeg4", rate=10)
        video.width, video.height = 64, 48
        streams = []
        for name in ("Game", "Mic"):
            stream = out.add_stream("pcm_s16le", rate=rate, layout="stereo")
            stream.metadata["title"] = name
            streams.append(stream)
        for index in range(10):
            image = np.full((48, 64, 3), 12 + index * 19, dtype=np.uint8)
            out.mux(video.encode(av.VideoFrame.from_ndarray(image, format="rgb24")))
            t = (np.arange(4410) + index * 4410) / rate
            for stream, freq in zip(streams, (440, 880)):
                mono = (6000 * np.sin(2 * np.pi * freq * t)).astype(np.int16)
                frame = av.AudioFrame.from_ndarray(np.repeat(mono, 2)[None, :], format="s16", layout="stereo")
                frame.sample_rate = rate
                out.mux(stream.encode(frame))
        for stream in [video, *streams]:
            out.mux(stream.encode(None))


class PyAVEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        cls.source = cls.root / "capture.mkv"
        make_fixture(cls.source)

    def test_four_formats_with_no_external_media_tools(self):
        with patch.dict(os.environ, {"PATH": ""}):
            data = decodeAudioStream(str(self.source), 1)
            audio = ExportTrack(data, TrackSettings([500], [.1, 1.]), "Mic")
            for ext in FORMATS:
                with self.subTest(ext=ext):
                    output = self.root / ("trim" + ext)
                    exportClip(str(self.source), str(output), 200, 800, [audio])
                    with av.open(str(output)) as movie:
                        self.assertEqual(len(list(movie.decode(video=0))), 6)
                    self.assertEqual(probe(str(output)).audioNames, [] if ext == ".gif" else ["Mic"])
                    if ext != ".gif":
                        samples = decodeAudioStream(str(output), 0).samples.astype(float)
                        quiet = np.abs(samples[2500:8000]).mean()
                        loud = np.abs(samples[17500:22500]).mean()
                        self.assertGreater(loud, quiet * 6)

    def test_original_and_previous_export_survive_invalid_export(self):
        before = self.source.read_bytes()
        with self.assertRaisesRegex(ValueError, "preserve the source"):
            exportClip(str(self.source), str(self.source), 0, 500, [])
        self.assertEqual(self.source.read_bytes(), before)
        dest = self.root / "existing.mp4"
        dest.write_bytes(b"previous export")
        with self.assertRaisesRegex(ValueError, "no video frames"):
            exportClip(str(self.source), str(dest), 4000, 5000, [])
        self.assertEqual(dest.read_bytes(), b"previous export")

    def test_import_library_waveforms_and_muted_track_export(self):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        subprocess.run([sys.executable, "-m", "Tests.test_pyav_editor", "widgets", str(self.source), str(self.root)],
                       env=env, check=True, timeout=45)


def exercise_widgets(source, root):
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
    from src.Storage.ClipRepository import ClipRepository
    from src.UI.MainWindow import MainWindow

    check = unittest.TestCase()
    app = QApplication([])
    library = ClipRepository(root / "index.sqlite3")
    window = MainWindow()
    window.LibraryWidget.repository = library
    editor = window.EditorWidget
    output = root / "mic-only.mp4"

    def until(condition):
        deadline = time.monotonic() + 15
        while not condition():
            if time.monotonic() >= deadline:
                raise AssertionError("Editor operation timed out")
            app.processEvents()
            time.sleep(.01)

    try:
        with (patch.object(QFileDialog, "getOpenFileName", return_value=(source, "")),
              patch.object(QMessageBox, "warning") as warning):
            window.expand(window.EditorPanel)
            editor.Import.click()
            check.assertEqual(library.list()[0]["path"], source)
            check.assertFalse(editor.Export.isEnabled())
            until(editor.Export.isEnabled)
            tracks = editor.AudioTracks.tracks()
            check.assertEqual([t.displayName for t in tracks], ["Game", "Mic"])
            check.assertTrue(all(t.data.peakMax.max() > 0 for t in tracks))
            tracks[0].setMuted(True)
            with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "MP4 (*.mp4)")),
                  patch.object(QMessageBox, "information") as success):
                editor.Export.click()
                until(lambda: editor._exporter is None)
                success.assert_called_once()
                check.assertEqual(probe(str(output)).audioNames, ["Mic"])
            window.LibraryWidget.table.cellDoubleClicked.emit(0, 0)
            until(editor.Export.isEnabled)
            check.assertEqual({row["path"] for row in library.list()}, {source, str(output)})
            check.assertFalse(warning.called, warning.call_args)
    finally:
        editor.shutdown()


if __name__ == "__main__":
    if sys.argv[1:2] == ["widgets"]:
        exercise_widgets(sys.argv[2], Path(sys.argv[3]))
    else:
        unittest.main()
