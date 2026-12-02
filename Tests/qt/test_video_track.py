"""The trim bar: tabs, playhead, conversions and painting."""

import pytest
from PySide6.QtGui import QPainter, QPixmap

from Tests.support.qt import move, press, release
from src.UI.Editor.VideoTrack import VideoTrack, paintHatch

# 1016 px wide with 8 px margins: 1000 px of axis, so 10 s of video is 10 ms per px.
X0, SECONDS = 8, 10_000


@pytest.fixture
def track(qtbot):
    widget = VideoTrack()
    qtbot.addWidget(widget)
    widget.resize(1016, 60)
    widget.setDuration(SECONDS)
    widget.events = []
    widget.seekRequested.connect(lambda ms: widget.events.append(("seek", ms)))
    widget.startChanged.connect(lambda ms: widget.events.append(("start", ms)))
    widget.endChanged.connect(lambda ms: widget.events.append(("end", ms)))
    return widget


def _x(ms: int) -> float:
    return X0 + ms / 10


def test_set_duration_resets_everything(track) -> None:
    track._start, track._position = 1000, 500
    track.setDuration(4000)
    assert (track.duration, track.position, track.start, track.end) == (4000, 0, 0, 4000)
    track.setDuration(-5)
    assert track.duration == 0 and track.end == 0


def test_set_position_clamps_and_stays_silent(track) -> None:
    track.setPosition(5000)
    track.setPosition(99_999)
    assert track.position == SECONDS
    track.setPosition(-3)
    assert track.position == 0 and track.events == []


def test_conversions_round_trip_and_clamp(track) -> None:
    assert track._toX(0) == X0 and track._toX(SECONDS) == X0 + 1000
    for ms in (0, 1, 1234, 9999, SECONDS):
        assert abs(track._toMs(track._toX(ms)) - ms) <= 1
    assert track._toMs(-50) == 0 and track._toMs(5000) == SECONDS


def test_without_a_video_conversions_are_neutral(track) -> None:
    track.setDuration(0)
    assert track._toX(500) == X0 and track._toMs(400) == 0
    press(track, 100, 40)
    assert track.events == []


def test_clicking_the_bar_moves_the_playhead(track) -> None:
    press(track, _x(5000), 40)
    release(track, _x(5000), 40)
    assert track.events == [("seek", 5000)] and track.position == 5000


def test_dragging_the_playhead_follows_the_mouse(track) -> None:
    press(track, _x(1000), 40)
    move(track, _x(2000), 40)
    move(track, _x(3000), 40)
    release(track, _x(3000), 40)
    assert [e[1] for e in track.events] == [1000, 2000, 3000]
    assert track.position == 3000
    track.setPosition(0)
    assert track.position == 0


def test_the_playhead_cannot_be_set_from_outside_while_dragged(track) -> None:
    press(track, _x(2000), 40)
    track.setPosition(9000)
    assert track.position == 2000


def test_dragging_the_start_tab(track) -> None:
    press(track, X0, 30)
    move(track, _x(2000), 30)
    move(track, _x(2500), 30)
    release(track, _x(2500), 30)
    assert track.events == [("start", 2000), ("start", 2500)] and track.start == 2500 and track.end == SECONDS


def test_the_start_tab_stops_at_the_end_tab(track) -> None:
    track._end = 4000
    press(track, X0, 30)
    move(track, _x(9000), 30)
    assert track.start == 4000


def test_dragging_the_end_tab_and_its_limit(track) -> None:
    press(track, _x(SECONDS), 30)
    move(track, _x(6000), 30)
    assert track.end == 6000 and ("end", 6000) in track.events
    track._start = 3000
    move(track, _x(100), 30)
    assert track.end == 3000


def test_other_buttons_do_nothing(track) -> None:
    from PySide6.QtCore import Qt

    press(track, 300, 40, Qt.MouseButton.RightButton)
    assert track.events == [] and track._drag == track._NONE


def test_hit_testing_the_tabs(track) -> None:
    track._start, track._end = 2000, 8000
    assert track._hitTab(_x(2000) + 3, 30) == track._START
    assert track._hitTab(_x(8000) - 3, 30) == track._END
    assert track._hitTab(_x(5000), 30) == track._NONE
    assert track._hitTab(_x(500), 60) == track._START
    assert track._hitTab(_x(9500), 60) == track._END
    assert track._hitTab(_x(5000), 60) == track._NONE
    assert track._hitTab(_x(2000) - 10, 66) == track._START


def test_when_both_tabs_meet_the_side_of_the_click_decides(track) -> None:
    track._start = track._end = 5000
    assert track._hitTab(_x(5000) - 2, 30) == track._START
    assert track._hitTab(_x(5000) + 2, 30) == track._END


def test_the_clamped_playhead_stays_inside_the_clip(track) -> None:
    track._start, track._end = 2000, 6000
    track.setClampPlayhead(True)
    assert track.position == 2000 and track.events == [("seek", 2000)]
    track.events.clear()
    press(track, _x(9000), 40)
    assert track.position == 6000
    move(track, _x(100), 40)
    assert track.position == 2000


def test_moving_a_tab_pushes_a_clamped_playhead(track) -> None:
    track.setPosition(1000)
    track.setClampPlayhead(True)
    track.events.clear()
    press(track, X0, 30)
    move(track, _x(3000), 30)
    assert track.position == 3000 and ("seek", 3000) in track.events


def test_unclamped_head_can_leave_the_region(track) -> None:
    track._start, track._end = 2000, 6000
    track.setClampPlayhead(False)
    press(track, _x(9000), 40)
    assert track.position == 9000


@pytest.mark.parametrize("state", ["empty", "full", "trimmed", "tiny"])
def test_painting_does_not_fail(track, state: str) -> None:
    if state == "empty":
        track.setDuration(0)
    elif state == "trimmed":
        track._start, track._end, track._position = 2000, 7000, 4000
    elif state == "tiny":
        track.resize(30, 60)
    image = track.grab().toImage()
    assert not image.isNull() and image.width() == track.width()


def test_a_trimmed_bar_shows_the_hatched_outside(track) -> None:
    track._start, track._end = 3000, 7000
    image = track.grab().toImage()
    outside, inside = image.pixelColor(int(_x(1000)), 40), image.pixelColor(int(_x(5000)), 40)
    assert outside != inside


def test_hatch_helper_draws_inside_its_rectangle() -> None:
    pixmap = QPixmap(100, 50)
    pixmap.fill("white")
    painter = QPainter(pixmap)
    paintHatch(painter, 10, 90, 5, 45, 10)
    painter.end()
    image = pixmap.toImage()
    assert any(image.pixelColor(x, 25) != image.pixelColor(0, 0) for x in range(10, 90))
    assert all(image.pixelColor(x, 2) == image.pixelColor(0, 0) for x in range(100))
