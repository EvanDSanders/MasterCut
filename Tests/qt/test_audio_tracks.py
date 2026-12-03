"""AudioTrack (waveform, volume, breaks, mute) and the AudioTracks stack."""

import numpy as np
import pytest
from PySide6.QtCore import QEvent, Qt

from Tests.support.qt import double, mouse, move, press, release, wheel
from src.Media.Audio import AudioStreamData
from src.Media.ClipInfo import AudioTrackInfo, TimeSpan
from src.UI.Editor.AudioTrack import DISCONNECTED_VALUE, MIN_VOLUME, TRACK_HEIGHT, AudioTrack, mapRange, volumeColor
from src.UI.Editor.AudioTracks import AudioTracks

X0, SECONDS = 8, 10_000


def _data(index: int = 0, rate: int = 1000, frames: int = 10_000) -> AudioStreamData:
    wave = (np.sin(np.linspace(0, 200 * np.pi, frames)) * 20000).astype(np.int16)
    samples = np.stack([wave, wave], axis=1)
    peaks = np.abs(wave[: (frames // 100) * 100].reshape(-1, 100)).max(axis=1).astype(np.float32) / 32768
    return AudioStreamData(index, f"t{index}", rate, samples, -peaks, peaks)


@pytest.fixture
def track(qtbot):
    widget = AudioTrack(2, "Mic")
    qtbot.addWidget(widget)
    widget.resize(1016, TRACK_HEIGHT)
    widget.setDuration(SECONDS)
    widget.count = []
    widget.changed.connect(lambda: widget.count.append(1))
    return widget


def _x(ms: int) -> float:
    return X0 + ms / 10


def test_map_range() -> None:
    assert mapRange(5, 0, 10, 0, 360) == 180
    assert mapRange(0.5, 0.0, 1.0, 0.1, 0.9) == pytest.approx(0.5)


def test_volume_colours() -> None:
    full = volumeColor(0, 1.0, False)
    assert (round(full.hsvHueF(), 3), round(full.hsvSaturationF(), 2), round(full.valueF(), 2)) == (0.0, 0.9, 1.0)
    assert volumeColor(5, 1.0, False).hueF() == pytest.approx(0.5, abs=0.01)
    assert volumeColor(10, 1.0, False).hueF() == volumeColor(0, 1.0, False).hueF()
    assert volumeColor(1, 0.5, False).saturationF() == pytest.approx(0.5, abs=0.01)
    assert volumeColor(1, 1.0, True).saturationF() == 0.0
    silent = volumeColor(1, MIN_VOLUME, False)
    assert silent.saturationF() == 0.0 and silent.valueF() == pytest.approx(DISCONNECTED_VALUE, abs=0.01)
    assert volumeColor(1, 1.0, False, connected=False).valueF() == pytest.approx(DISCONNECTED_VALUE, abs=0.01)


def test_names(track) -> None:
    assert track.displayName == "Mic"
    assert AudioTrack(2).displayName == "Track 3"


def test_adding_breaks_splits_a_segment_and_keeps_its_volume(track) -> None:
    track._settings.volumes[0] = 0.4
    track.addBreak(5000)
    track.addBreak(2000)
    assert track._settings.breaksMs == [2000, 5000] and track._settings.volumes == [0.4, 0.4, 0.4]
    assert len(track.count) == 2


@pytest.mark.parametrize("ms", [0, -5, SECONDS, SECONDS + 1])
def test_breaks_outside_the_clip_are_ignored(track, ms) -> None:
    track.addBreak(ms)
    assert track._settings.breaksMs == [] and track.count == []


def test_a_duplicate_break_is_ignored(track) -> None:
    track.addBreak(5000)
    track.addBreak(5000)
    assert track._settings.breaksMs == [5000]


def test_removing_a_break_averages_the_volumes(track) -> None:
    track.addBreak(5000)
    track._settings.volumes[:] = [1.0, 0.5]
    track.removeBreak(0)
    assert track._settings.breaksMs == [] and track._settings.volumes == [0.75]


def test_double_click_adds_a_break_and_right_click_removes_it(track) -> None:
    double(track, _x(4000), 10)
    assert track._settings.breaksMs == [4000]
    press(track, _x(7000), 10, Qt.MouseButton.RightButton)
    assert track._settings.breaksMs == [4000]
    press(track, _x(4000) + 3, 10, Qt.MouseButton.RightButton)
    assert track._settings.breaksMs == []


def test_dragging_up_raises_the_volume_of_the_segment_under_the_mouse(track) -> None:
    track.addBreak(5000)
    track._settings.volumes[:] = [0.2, 0.2]
    press(track, _x(7000), 25)
    move(track, _x(7000), 10)
    release(track, _x(7000), 10)
    assert track._settings.volumes[0] == 0.2 and track._settings.volumes[1] == pytest.approx(0.2 + 15 / (TRACK_HEIGHT - 2))


def test_shift_drag_is_fine_and_volume_is_clamped(track) -> None:
    track._settings.volumes[0] = 0.5
    press(track, 100, 25)
    move(track, 100, 10, Qt.KeyboardModifier.ShiftModifier)
    assert track._settings.volumes[0] == pytest.approx(0.5 + 15 / (TRACK_HEIGHT - 2) * 0.2)
    move(track, 100, -500)
    assert track._settings.volumes[0] == 1.0
    move(track, 100, 5000)
    assert track._settings.volumes[0] == 0.0


def test_moving_without_a_button_does_not_change_the_volume(track) -> None:
    move(track, 100, 5)
    assert track._settings.volumes == [1.0] and track.count == []


def test_the_wheel_steps_ten_percent_or_one_with_shift(track) -> None:
    track._settings.volumes[0] = 0.5
    wheel(track, 100, 1)
    assert track._settings.volumes[0] == pytest.approx(0.6)
    wheel(track, 100, -2)
    assert track._settings.volumes[0] == pytest.approx(0.4)
    wheel(track, 100, 1, Qt.KeyboardModifier.ShiftModifier)
    assert track._settings.volumes[0] == pytest.approx(0.41)
    track._settings.volumes[0] = 1.0
    track.count.clear()
    wheel(track, 100, 1)
    assert track._settings.volumes[0] == 1.0 and track.count == []


def test_middle_click_toggles_mute_without_touching_volumes(track) -> None:
    track._settings.volumes[0] = 0.7
    press(track, 100, 10, Qt.MouseButton.MiddleButton)
    assert track.muted and track._settings.volumes == [0.7] and track.count == [1]
    press(track, 100, 10, Qt.MouseButton.MiddleButton)
    assert not track.muted


@pytest.mark.parametrize("muted", [False, True])
def test_double_middle_toggles_boost_without_changing_mute(track, muted) -> None:
    """The initial middle press must not leave the double-click gesture muted."""
    track.setMuted(muted)
    for boosted in (True, False):
        press(track, 100, 10, Qt.MouseButton.MiddleButton)
        release(track, 100, 10, Qt.MouseButton.MiddleButton)
        track.mouseDoubleClickEvent(mouse(QEvent.Type.MouseButtonDblClick, 100, 10, Qt.MouseButton.MiddleButton))
        release(track, 100, 10, Qt.MouseButton.MiddleButton)
        assert track.boosted == boosted and track.muted == muted


def test_boost_range_wheel_drag_and_clamp(track) -> None:
    """Boost permits 300%; disabling it clamps every segment without destroying breaks."""
    track.addBreak(5000)
    track.setBoosted(True)
    wheel(track, 100, 5)
    assert track.segmentVolume(0) == pytest.approx(1.5)
    press(track, _x(7000), 25)
    move(track, _x(7000), -500)
    release(track, _x(7000), -500)
    assert track.segmentVolume(1) == 3.0
    assert track.snapshot().boosted
    track.setBoosted(False)
    assert track._settings.volumes == [1.0, 1.0]
    assert track._settings.breaksMs == [5000]


def test_boost_saturation_accounts_for_full_range() -> None:
    """100%, 200%, 300% remain distinct valid colors in boost mode."""
    colors = [volumeColor(2, gain, False, boosted=True) for gain in (1, 2, 3)]
    assert all(color.isValid() for color in colors)
    assert colors[0].saturationF() < colors[1].saturationF() < colors[2].saturationF()
    assert colors[-1].saturationF() == pytest.approx(0.9, abs=0.01)
    assert volumeColor(2, 3, True, boosted=True).saturationF() == 0
    assert volumeColor(2, 3, False, connected=False, boosted=True).valueF() == pytest.approx(0.6, abs=0.01)


def test_snapshot_is_a_copy(track) -> None:
    track.addBreak(5000)
    copy = track.snapshot()
    copy.breaksMs.append(1)
    copy.volumes[0] = 0.0
    assert track._settings.breaksMs == [5000] and track._settings.volumes[0] == 1.0
    assert track.segmentVolume(1) == 1.0


def test_the_segment_under_a_point(track) -> None:
    track.addBreak(4000)
    track.addBreak(8000)
    assert [track._segmentAt(_x(ms)) for ms in (0, 3999, 4000, 7999, 8000, 10_000)] == [0, 0, 1, 1, 2, 2]


def test_the_label_shows_the_segment_volume_and_mute(track) -> None:
    assert track._labelText() == "Mic  100%"
    track.addBreak(5000)
    track._settings.volumes[:] = [0.25, 0.8]
    move(track, _x(7000), 10)
    assert track._labelText() == "Mic  80%"
    track.setMuted(True)
    assert track._labelText().endswith("(muted)")


def test_leaving_the_track_forgets_the_mouse(track) -> None:
    from PySide6.QtCore import QEvent

    move(track, 300, 10)
    track.leaveEvent(QEvent(QEvent.Type.Leave))
    assert track._mouseX is None


def test_unused_tracks_are_hidden_but_keep_their_index(qtbot) -> None:
    widget = AudioTrack(3, "x")
    qtbot.addWidget(widget)
    widget.show()
    widget.setUnused(True)
    assert widget.unused and widget.isHidden() and widget.index == 3
    widget.setUnused(False)
    assert not widget.isHidden()


def test_pieces_split_at_the_disconnected_sections(track) -> None:
    track.setDisconnected([(6000, 8000), (1000, 2000)])
    pieces = track._pieces(_x(0), _x(SECONDS))
    assert [connected for _a, _b, connected in pieces] == [True, False, True, False, True]
    assert pieces[0][0] == _x(0) and pieces[-1][1] == _x(SECONDS)
    assert track._gaps == [(1000, 2000), (6000, 8000)]


def test_column_peaks_are_cached_per_width(track) -> None:
    track.setData(_data())
    first = track._columnPeaks(200)
    assert track._columnPeaks(200)[0] is first[0]
    assert len(first[0]) == len(first[1]) == 200 and (first[0] <= first[1]).all()
    assert track._columnPeaks(100)[0] is not first[0]
    track.setData(_data())
    assert track._columns is None


@pytest.mark.parametrize("state", ["no data", "waveform", "muted", "gaps", "region", "hovering"])
def test_painting_does_not_fail(track, state: str) -> None:
    if state != "no data":
        track.setData(_data())
    if state == "muted":
        track.setMuted(True)
    if state == "gaps":
        track.setDisconnected([(1000, 3000)])
    if state == "region":
        track.setRegion(2000, 6000)
        track.setPosition(4000)
        track.addBreak(5000)
    if state == "hovering":
        move(track, 900, 10)
    assert not track.grab().toImage().isNull()


def test_a_muted_track_is_drawn_differently(track) -> None:
    track.setData(_data())
    live = track.grab().toImage()
    track.setMuted(True)
    assert track.grab().toImage() != live


def _info(*spans) -> AudioTrackInfo:
    return AudioTrackInfo(name="x", connected=[TimeSpan(start_s=a, end_s=b) for a, b in spans])


@pytest.fixture
def stack(qtbot):
    widget = AudioTracks()
    qtbot.addWidget(widget)
    widget.count = []
    widget.changed.connect(lambda: widget.count.append(1))
    return widget


def test_streams_become_tracks_in_order(stack) -> None:
    stack.setStreams(["Game", "", "Mic"], 4000)
    assert [t.displayName for t in stack.tracks()] == ["Game", "Track 2", "Mic"]
    assert [t.index for t in stack.tracks()] == [0, 1, 2] and stack.visibleTracks() == stack.tracks()
    assert all(t._duration == 4000 for t in stack.tracks())


def test_tracks_that_never_had_a_device_are_hidden_and_gaps_marked(stack) -> None:
    stack.setStreams(["Game", "Mic"], 10_000, [_info((0, 10)), _info()], nominal_s=10.0)
    assert [t.unused for t in stack.tracks()] == [False, True]
    assert stack.visibleTracks() == [stack.tracks()[0]] and len(stack.tracks()) == 2
    stack.setStreams(["Game", "Mic"], 10_000, [_info((2, 6)), _info((0, 10))], nominal_s=10.0)
    assert stack.tracks()[0]._gaps == [(0, 2000), (6000, 10_000)] and stack.tracks()[1]._gaps == []


def test_mismatched_info_is_ignored(stack) -> None:
    stack.setStreams(["a", "b"], 1000, [_info((0, 1))])
    assert all(not t.unused and t._gaps == [] for t in stack.tracks())


def test_stream_data_goes_to_its_track(stack) -> None:
    stack.setStreams(["a", "b"], 10_000)
    stack.setStreamData(_data(1))
    assert stack.tracks()[0].data is None and stack.tracks()[1].data is not None and stack.count == [1]
    stack.setStreamData(_data(5))
    stack.setStreamData(_data(-1))
    assert stack.count == [1]


def test_region_and_position_reach_every_track(stack) -> None:
    stack.setStreams(["a", "b"], 10_000)
    stack.setRegion(1000, 5000)
    stack.setPosition(2500)
    assert all((t._start, t._end, t._position) == (1000, 5000, 2500) for t in stack.tracks())


def test_a_track_change_is_forwarded_and_clear_removes_tracks(stack) -> None:
    stack.setStreams(["a"], 10_000)
    stack.tracks()[0].setMuted(True)
    assert stack.count == [1]
    stack.clear()
    assert stack.tracks() == []
