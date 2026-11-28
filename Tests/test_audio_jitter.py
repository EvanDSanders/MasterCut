import io
import struct
import unittest

from src.Recorder.GameAudio import stream_pcm


class AudioJitterTests(unittest.TestCase):
    def test_bursty_pcm_and_short_writes(self):
        tone = struct.pack("<hh", 5000, -5000) * 480
        timeline = [(0.01, tone), (0.025, None), (0.050, None), (0.065, tone * 5)]
        class Source:
            def read_frame(self, timeout_ms):
                self.now, data = timeline.pop(0)
                return data
            def is_set(self):
                return not timeline
            def wait(self, seconds):
                pass
            now = 0.0
        class PartialPipe(io.BytesIO):
            def write(self, data):
                return super().write(data[:731])
        src, sink = Source(), PartialPipe()
        stream_pcm(src, sink, src, clock=lambda: src.now)
        self.assertEqual(sink.getvalue(), tone * 6)
