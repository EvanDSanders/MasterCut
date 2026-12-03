"""The live audio mix, and the video player wrapper."""

import numpy as np
import pytest
from PySide6.QtMultimedia import QtAudio

from src.Media.Audio import SAMPLE_RATE, AudioStreamData
from src.UI.Editor import AudioMixer as module
from src.UI.Editor.AudioMixer import AudioMixer, MixerDevice
from src.UI.Editor.AudioTrack import AudioTrack
from src.UI.Editor.VideoPlayer import VideoPlayer


def _track(qtbot, value: int, frames: int = 2000, index: int = 0) -> AudioTrack:
    track = AudioTrack(index, f"t{index}")
    qtbot.addWidget(track)
    track.setDuration(1000)
    samples = np.full((frames, 2), value, dtype=np.int16)
    track.setData(AudioStreamData(index, "x", SAMPLE_RATE, samples))
    return track


def _mix(device: MixerDevice, frames: int) -> np.ndarray:
    return np.frombuffer(device.mix(frames), dtype=np.int16).reshape(-1, 2)


def test_no_tracks_is_silence(qtbot) -> None:
    device = MixerDevice()
    out = _mix(device, 100)
    assert out.shape == (100, 2) and not out.any() and device.cursor == 100


def test_one_track_passes_through_at_full_volume(qtbot) -> None:
    device = MixerDevice()
    device.setTracks([_track(qtbot, 1000)])
    assert (_mix(device, 50) == 1000).all()


def test_volume_and_breaks_scale_the_samples(qtbot) -> None:
    track = _track(qtbot, 1000)
    track._settings.breaksMs, track._settings.volumes = [10], [0.0, 0.5]
    device = MixerDevice()
    device.setTracks([track])
    out = _mix(device, 882)
    boundary = SAMPLE_RATE * 10 // 1000
    assert (out[: boundary - 1] == 0).all() and (out[boundary + 1 :] == 500).all()


def test_muted_tracks_and_tracks_without_data_are_skipped(qtbot) -> None:
    muted, empty = _track(qtbot, 1000), AudioTrack(1, "no data")
    qtbot.addWidget(empty)
    muted.setMuted(True)
    device = MixerDevice()
    device.setTracks([muted, empty, _track(qtbot, 7, index=2)])
    assert (_mix(device, 10) == 7).all()


def test_tracks_are_summed_and_clipped(qtbot) -> None:
    device = MixerDevice()
    device.setTracks([_track(qtbot, 20000), _track(qtbot, 20000, index=1), _track(qtbot, -300, index=2)])
    assert (_mix(device, 5) == 32767).all()
    device.setTracks([_track(qtbot, -20000), _track(qtbot, -20000, index=1)])
    device.setCursor(0)
    assert (_mix(device, 5) == -32768).all()


def test_boost_is_audible_and_clips_safely(qtbot) -> None:
    """Preview applies boosted gain instead of wrapping int16 samples."""
    track = _track(qtbot, 5000)
    track.setBoosted(True)
    track._adjust(0, 2.0)
    device = MixerDevice()
    device.setTracks([track])
    assert (_mix(device, 20) == 15000).all()
    track.data.samples[:] = 20000
    assert (_mix(device, 20) == 32767).all()


def test_reading_past_the_end_gives_silence_after_the_audio(qtbot) -> None:
    device = MixerDevice()
    device.setTracks([_track(qtbot, 500, frames=100)])
    device.setCursor(90)
    out = _mix(device, 30)
    assert (out[:10] == 500).all() and not out[10:].any()
    assert not _mix(device, 20).any()


def test_the_cursor_advances_and_cannot_go_negative(qtbot) -> None:
    device = MixerDevice()
    _mix(device, 40)
    _mix(device, 2)
    assert device.cursor == 42
    device.setCursor(-5)
    assert device.cursor == 0


def test_the_io_device_contract(qtbot) -> None:
    device = MixerDevice()
    assert device.isSequential() and device.bytesAvailable() > 0 and device.writeData(b"abc") == 0
    device.setTracks([_track(qtbot, 3)])
    assert len(device.readData(400)) == 400


class _Sink:
    def __init__(self, state) -> None:
        self.current, self.calls = state, []

    def state(self):
        return self.current

    def start(self, device) -> None:
        self.calls.append("start")

    def resume(self) -> None:
        self.calls.append("resume")

    def suspend(self) -> None:
        self.calls.append("suspend")


@pytest.fixture
def mixer(qtbot):
    instance = AudioMixer()
    instance._sink = None
    return instance


def test_the_expected_cursor_leads_the_video(mixer) -> None:
    assert mixer._expected(0) == module.LEAD_MS * SAMPLE_RATE // 1000
    assert mixer._expected(1000) == int((1000 + module.LEAD_MS) * SAMPLE_RATE / 1000)


def test_play_without_an_output_device_still_places_the_cursor(mixer) -> None:
    mixer.play(500)
    mixer.pause()
    assert mixer._device.cursor == mixer._expected(500)


@pytest.mark.parametrize(
    ("state", "expected"),
    [(QtAudio.State.StoppedState, ["start"]), (QtAudio.State.IdleState, ["start"]), (QtAudio.State.SuspendedState, ["resume"]), (QtAudio.State.ActiveState, [])],
)
def test_play_starts_or_resumes_the_sink(mixer, state, expected) -> None:
    mixer._sink = _Sink(state)
    mixer.play(0)
    assert mixer._sink.calls == expected


def test_pause_only_suspends_an_active_sink(mixer) -> None:
    mixer._sink = _Sink(QtAudio.State.SuspendedState)
    mixer.pause()
    assert mixer._sink.calls == []
    mixer._sink.current = QtAudio.State.ActiveState
    mixer.pause()
    assert mixer._sink.calls == ["suspend"]


def test_sync_realigns_only_after_a_drift_or_when_forced(mixer) -> None:
    mixer.play(1000)
    expected = mixer._expected(1000)
    mixer._device.setCursor(expected + module.DRIFT_MS * SAMPLE_RATE // 1000 - 10)
    mixer.sync(1000)
    assert mixer._device.cursor != expected
    mixer._device.setCursor(expected + module.DRIFT_MS * SAMPLE_RATE // 1000 + 10)
    mixer.sync(1000)
    assert mixer._device.cursor == expected
    mixer._device.setCursor(expected + 5)
    mixer.sync(1000, force=True)
    assert mixer._device.cursor == expected


def test_the_mixer_hands_tracks_to_its_device(qtbot, mixer) -> None:
    track = _track(qtbot, 9)
    mixer.setTracks([track])
    assert (_mix(mixer._device, 4) == 9).all()


class _FakePlayer:
    def __init__(self) -> None:
        self.state, self.calls, self.at = None, [], 0

    def playbackState(self):
        return self.state

    def play(self) -> None:
        self.calls.append("play")

    def pause(self) -> None:
        self.calls.append("pause")

    def stop(self) -> None:
        self.calls.append("stop")

    def setSource(self, url) -> None:
        self.calls.append(("source", url.toLocalFile()))

    def setPosition(self, ms: int) -> None:
        self.calls.append(("position", ms))

    def position(self) -> int:
        return self.at


@pytest.fixture
def player(qtbot):
    widget = VideoPlayer()
    qtbot.addWidget(widget)
    widget._real = widget._player
    widget._player = _FakePlayer()
    return widget


def test_player_toggles_between_play_and_pause(player) -> None:
    from PySide6.QtMultimedia import QMediaPlayer

    player._player.state = QMediaPlayer.PlaybackState.PausedState
    assert not player.isPlaying
    player.toggle()
    player._player.state = QMediaPlayer.PlaybackState.PlayingState
    assert player.isPlaying
    player.toggle()
    assert player._player.calls == ["play", "pause"]


def test_player_load_clear_and_seek(player) -> None:
    player.load("/videos/a.mkv")
    player.seek(1500)
    player.seek(-20)
    player.clear()
    assert player._player.calls == [("source", "/videos/a.mkv"), "pause", ("position", 1500), ("position", 0), "stop", ("source", "")]
    player._player.at = 321
    assert player.position == 321


def test_player_reports_state_position_and_duration(player, qtbot) -> None:
    from PySide6.QtMultimedia import QMediaPlayer

    seen = []
    player.playingChanged.connect(lambda playing: seen.append(("playing", playing)))
    player.positionChanged.connect(lambda ms: seen.append(("position", ms)))
    player.durationChanged.connect(lambda ms: seen.append(("duration", ms)))
    player._onState(QMediaPlayer.PlaybackState.PlayingState)
    player._onState(QMediaPlayer.PlaybackState.StoppedState)
    player._real.positionChanged.emit(250)
    player._real.durationChanged.emit(9000)
    assert seen == [("playing", True), ("playing", False), ("position", 250), ("duration", 9000)]
