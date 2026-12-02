"""Media probing."""

import types
from pathlib import Path

import av
import numpy as np
import pytest

from src.Media import Probe as module
from src.Media.Probe import probe


def test_probe_of_a_real_file(sample_video: Path) -> None:
    info = probe(str(sample_video))
    assert abs(info.durationMs - 1000) <= 50
    assert info.fps == 10.0
    assert (info.width, info.height) == (64, 48)
    assert info.audioNames == ["Game", "Mic"]


def test_audio_only_file_has_no_video_stream(tmp_path: Path) -> None:
    path = tmp_path / "audio.wav"
    with av.open(str(path), "w") as out:
        stream = out.add_stream("pcm_s16le", rate=8000, layout="mono")
        frame = av.AudioFrame.from_ndarray(np.zeros((1, 800), dtype=np.int16), format="s16", layout="mono")
        frame.sample_rate = 8000
        out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    with pytest.raises(ValueError, match="no video"):
        probe(str(path))


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises((OSError, av.error.FFmpegError)):
        probe(str(tmp_path / "missing.mkv"))


class _Container:
    def __init__(self, duration, video, audio) -> None:
        self.duration = duration
        self.streams = types.SimpleNamespace(video=[video], audio=audio)

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None


def test_falls_back_to_stream_duration_names_and_default_rate(monkeypatch) -> None:
    video = types.SimpleNamespace(
        duration=3000, time_base=0.001, average_rate=None, codec_context=types.SimpleNamespace(width=8, height=6)
    )
    audio = [
        types.SimpleNamespace(metadata={"handler_name": "Handler"}),
        types.SimpleNamespace(metadata={"title": "Titled", "handler_name": "x"}),
        types.SimpleNamespace(metadata={}),
    ]
    monkeypatch.setattr(module.av, "open", lambda _path: _Container(None, video, audio))
    info = probe("fake")
    assert info.durationMs == 3000
    assert info.fps == 30.0
    assert info.audioNames == ["Handler", "Titled", ""]
