import io
import threading
import unittest

from src.Recorder.GameAudio import BufferedPipe, stream_pcm


def pressure_trial(stream, packets):
    """Model a device with three unread packet slots during a blocked pipe write."""
    from collections import deque
    samples = deque(maxlen=3)
    condition = threading.Condition()
    stop = threading.Event()
    blocked = threading.Event()
    unblock = threading.Event()
    faults = []

    class Source:
        def read_frame(self, timeout_ms):
            with condition:
                condition.wait_for(lambda: samples or stop.is_set(), timeout_ms / 1000)
                if samples:
                    data = samples.popleft()
                    condition.notify_all()
                    return data

    class Sink(io.BytesIO):
        def write(self, data):
            if not blocked.is_set():
                blocked.set()
                if not unblock.wait(3):
                    raise RuntimeError("Test pipe timed out.")
            return super().write(data)

    sink = Sink()
    def run():
        try:
            stream(Source(), sink, stop)
        except Exception as exc:
            faults.append(exc)

    def deliver(packet):
        with condition:
            samples.append(packet)
            condition.notify_all()

    capture = threading.Thread(target=run)
    capture.start()
    try:
        deliver(packets[0])
        if not blocked.wait(2):
            raise RuntimeError("No initial write.")
        for packet in packets[1:]:
            deliver(packet)
            with condition:
                condition.wait_for(lambda: not samples, .010)
        unblock.set()
        with condition:
            if not condition.wait_for(lambda: not samples, 2):
                raise RuntimeError("Source did not drain.")
    finally:
        unblock.set()
        stop.set()
        capture.join(4)
    if faults:
        raise faults[0]
    if capture.is_alive():
        raise RuntimeError("Capture thread leaked.")
    return sink.getvalue()


class AudioPipeTests(unittest.TestCase):
    def test_reads_continue_while_writer_is_blocked(self):
        packets = [bytes([i]) * 1920 for i in range(12)]
        self.assertEqual(pressure_trial(stream_pcm, packets), b"".join(packets))

    def test_error_propagation(self):
        class BrokenSink:
            def write(self, data):
                raise BrokenPipeError()
        writer = BufferedPipe(BrokenSink(), None)
        writer.put(bytes(16))
        with self.assertRaisesRegex(RuntimeError, "writer failed"):
            writer.close()
