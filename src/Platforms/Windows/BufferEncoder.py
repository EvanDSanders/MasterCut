"""Encode the shared recorder's frames and fixed audio slots without POSIX file descriptors."""
from fractions import Fraction
from pathlib import Path
import subprocess
import threading
import time

import av
import numpy as np

from src.Recorder.Encoder import SAMPLE_RATE, canvasSize

FRAME_BYTES = 4  # signed 16-bit stereo
MAX_PCM = SAMPLE_RATE * FRAME_BYTES // 4


class PCMInput:
    """Read a PCM helper on a background thread. The video clock consumes bounded blocks."""
    def __init__(self, onState):
        self._lock = threading.Lock()
        self._wanted = self._current = None
        self._process = self._thread = None
        self._data = bytearray()
        self._seen = self._connected = False
        self._retry = 0.
        self._onState = onState

    def setSource(self, source):
        with self._lock:
            self._wanted = source

    def _read(self, pipe):
        with pipe:
            while block := pipe.read1(32768):
                with self._lock:
                    self._data.extend(block)
                    excess = len(self._data) - MAX_PCM
                    if excess > 0:
                        del self._data[:((excess + FRAME_BYTES - 1) // FRAME_BYTES) * FRAME_BYTES]
                    self._seen = True

    def close(self):
        if self._process is not None:
            if self._process.poll() is None:
                self._process.kill()
            self._process.wait()
            self._thread.join()
            self._process = self._thread = None
        with self._lock:
            self._data.clear()
            self._seen = False
        self._state(False)

    def _state(self, connected):
        if connected != self._connected:
            self._connected = connected
            self._onState(connected, time.time())

    def take(self, frames):
        with self._lock:
            wanted = self._wanted
        now = time.monotonic()
        if wanted != self._current:
            self.close()
            self._current = wanted
            self._retry = 0.
        elif self._process and self._process.poll() is not None:
            self.close()
        if wanted is not None and self._process is None and now >= self._retry:
            self._retry = now + 2
            try:
                self._process = subprocess.Popen(wanted.command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                 stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                pass
            else:
                self._thread = threading.Thread(target=self._read, args=(self._process.stdout,), daemon=True)
                self._thread.start()
        size = frames * FRAME_BYTES
        with self._lock:
            count = min(size, len(self._data) // FRAME_BYTES * FRAME_BYTES)
            data = bytes(self._data[:count])
            del self._data[:count]
            connected = self._seen
        self._state(connected)
        return data.ljust(size, b"\0")


class BufferEncoder:
    """Feed libav's segment muxer continuously so codec state survives chunk boundaries."""
    pid = 0  # Encoding runs in the GUI process's capture thread.
    alive = True
    errorText = ""

    def __init__(self, settings, names, sessionMs, directory: Path, audioState):
        self.width, self.height = canvasSize(settings)
        self.fps = settings.fps
        self.index = 0
        self.samples = 0
        self.inputs = [PCMInput(lambda present, when, i=i: audioState(i, present, when)) for i in range(len(names))]
        self.output = av.open(str(directory / f"buf_{sessionMs}_%06d.mkv"), "w", format="segment",
                              options={"segment_format": "matroska", "segment_time": str(settings.chunk_s),
                                       "reset_timestamps": "1"})
        try:
            self.video = self.output.add_stream("libx264", rate=self.fps)
            self.video.width, self.video.height = self.width, self.height
            self.video.pix_fmt = "yuv420p"
            self.video.bit_rate = settings.bitrate_mbps * 1_000_000
            self.video.codec_context.gop_size = self.fps * settings.chunk_s
            self.video.codec_context.max_b_frames = 0
            self.video.options = {"preset": "veryfast", "tune": "zerolatency", "x264-params": "scenecut=0"}
            self.audio = []
            for name in names:
                stream = self.output.add_stream("aac", rate=SAMPLE_RATE, layout="stereo")
                stream.bit_rate = 160000
                stream.metadata["title"] = name
                self.audio.append((stream, av.AudioResampler(format="fltp", layout="stereo", rate=SAMPLE_RATE)))
        except Exception:
            self.output.close()
            raise

    def write(self, data):
        planes = np.frombuffer(data, dtype=np.uint8).reshape(self.height * 3 // 2, self.width)
        frame = av.VideoFrame.from_ndarray(planes, format="yuv420p")
        frame.pts, frame.time_base = self.index, Fraction(1, self.fps)
        self.output.mux(self.video.encode(frame))
        count = SAMPLE_RATE // self.fps
        for source, (stream, resampler) in zip(self.inputs, self.audio):
            pcm = np.frombuffer(source.take(count), dtype="<i2").reshape(1, -1)
            sound = av.AudioFrame.from_ndarray(pcm, format="s16", layout="stereo")
            sound.pts, sound.sample_rate, sound.time_base = self.samples, SAMPLE_RATE, Fraction(1, SAMPLE_RATE)
            for block in resampler.resample(sound):
                self.output.mux(stream.encode(block))
        self.samples += count
        self.index += 1
        return True

    def close(self):
        try:
            for source in self.inputs:
                source.close()
            if self.index:
                self.output.mux(self.video.encode(None))
                for stream, resampler in self.audio:
                    for block in resampler.resample(None):
                        self.output.mux(stream.encode(block))
                    self.output.mux(stream.encode(None))
        finally:
            self.output.close()
