"""Opening recorder media with PyAV: decode, probe and export in every supported format."""
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import av
import numpy as np

from Tests.support.media import makeVideo
from src.Media.Audio import TrackSettings, decodeAudioStream
from src.Media.Export import ExportTrack, FORMATS, exportClip
from src.Media.Probe import probe


class PyAVExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile

        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        cls.source = makeVideo(cls.root / "capture.mkv")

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


if __name__ == "__main__":
    unittest.main()
