"""Real ffmpeg: frames and audio -> rolling buffer chunks -> joined clip -> trimmed export."""

import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import av
import pytest

from Tests.support.media import yuvFrame
from src.Media.Audio import decodeAudioStream
from src.Media.ClipInfo import ClipInfo, readInfo
from src.Media.Export import ExportTrack, exportClip
from src.Media.Probe import probe
from src.Recorder import Clipper
from src.Recorder.AudioFeeder import SAMPLE_RATE, AudioFeeder, AudioSource
from src.Recorder.Buffer import Buffer
from src.Recorder.Encoder import AudioSlot, Encoder, buildCommand, canvasSize

pytestmark = [pytest.mark.timing, pytest.mark.posix]

RUN_S = 4.6
TONE = AudioSource(
    "tone",
    ("ffmpeg", "-loglevel", "quiet", "-re", "-f", "lavfi", "-i", f"sine=frequency=700:sample_rate={SAMPLE_RATE}",
     "-ac", "2", "-f", "s16le", "-"),
)


@pytest.fixture(scope="module")
def recorded(tmp_path_factory):
    """Record about 4.6 s into one-second chunks and return ``(settings, buffer)``."""
    from src.Configuration.DataTypes.RecordingSettings import RecordingSettings

    root = tmp_path_factory.mktemp("pipeline")
    settings = RecordingSettings(storage_root=root, height=720, fps=30, chunk_s=1, audio_timing="samples")
    settings.bufferDir.mkdir(parents=True)
    width, height = canvasSize(settings)
    dark, light = yuvFrame(width, height, 40), yuvFrame(width, height, 200)
    session = int(time.time() * 1000)
    read, write = os.pipe()
    feeder = AudioFeeder(write, "Game Audio")
    feeder.setSource(TONE)
    encoder = Encoder(buildCommand(settings, [AudioSlot("Game Audio", read)], session, settings.bufferDir), (read,))
    os.close(read)
    feeder.start()
    start = time.monotonic()
    index = 0
    while time.monotonic() - start < RUN_S:
        assert encoder.write(light if (index // 10) % 2 else dark), encoder.errorText
        index += 1
        time.sleep(max(0.0, start + index / settings.fps - time.monotonic()))
    feeder.stop()
    feeder.join(5)
    encoder.close()
    return settings, Buffer(settings.bufferDir, settings.chunk_s, settings.history_s)


def test_the_encoder_cuts_one_second_chunks_that_start_on_keyframes(recorded) -> None:
    _settings, buffer = recorded
    chunks = buffer.chunks()
    assert 4 <= len(chunks) <= 6
    assert len({c.session for c in chunks}) == 1
    for chunk in chunks[:-1]:
        with av.open(str(chunk.path)) as container:
            first = next(container.demux(container.streams.video[0]))
            assert first.is_keyframe
            assert [s.metadata.get("title") for s in container.streams.audio] == ["Game Audio"]
        assert 0.7 <= probe(str(chunk.path)).durationMs / 1000 <= 1.5


def test_a_clip_joins_the_newest_chunks(recorded, tmp_path: Path) -> None:
    settings, buffer = recorded
    selected = buffer.lastChunks(3, recording=False)
    assert len(selected) == 3
    now = datetime.now(timezone.utc)
    info = ClipInfo(id="PIPE01", name="ClipPIPE01", start=now, created=now + timedelta(seconds=3), duration_s=3.0, game="Test")
    dest = Clipper.assemble(selected, info, Clipper.clipPath(tmp_path / "Apps", "Test", info))
    assert readInfo(dest) == info
    media = probe(str(dest))
    assert 2.5 <= media.durationMs / 1000 <= 3.8 and media.audioNames == ["Game Audio"]
    assert (media.width, media.height) == canvasSize(settings)

    data = decodeAudioStream(str(dest), 0, "Game Audio")
    assert data is not None and data.peakMax.max() > 0.02

    exported = tmp_path / "trim.mp4"
    exportClip(str(dest), str(exported), 500, 1500, [ExportTrack(data, name="Game Audio")])
    with av.open(str(exported)) as movie:
        frames = len(list(movie.decode(video=0)))
    assert 27 <= frames <= 33
    assert probe(str(exported)).audioNames == ["Game Audio"]
