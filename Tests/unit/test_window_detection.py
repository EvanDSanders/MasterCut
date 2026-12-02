"""Window detection policy: matches, the recorded window and the signals, driven through a fake backend."""

from typing import Any

from Tests.support.fakes import FakeDetection
from src.BackgroundDetection.Detection import WindowInfo
from src.Configuration.DataTypes.Window import Window

GAME = Window(match_type="class", pattern="game", name="Game")
OTHER = Window(match_type="class", pattern="other", name="Other")
G = WindowInfo(1, "Game window", "game", "game.exe", 11)
O = WindowInfo(2, "Other window", "other", "other.exe", 22)
X = WindowInfo(3, "Unrelated", "x", "x.exe", 33)


def _detector(*opened: WindowInfo) -> tuple[FakeDetection, list[tuple[str, Any]]]:
    detection = FakeDetection([GAME, OTHER])
    detection.open_windows = list(opened)
    log: list[tuple[str, Any]] = []
    detection.focusChanged.connect(lambda i: log.append(("focus", i)))
    detection.windowFocused.connect(lambda r, i: log.append(("entered", r.name)))
    detection.windowUnfocused.connect(lambda r: log.append(("left", r.name)))
    detection.targetChanged.connect(lambda r, i: log.append(("target", r.name if r else None)))
    detection.matchesChanged.connect(lambda: log.append(("matches", None)))
    return detection, log


def test_start_and_stop_are_idempotent() -> None:
    detection, _log = _detector()
    detection.start()
    detection.start()
    assert detection.isHooked and detection.hooks == 1
    detection.stop()
    detection.stop()
    assert not detection.isHooked and detection.unhooks == 1


def test_first_matching_rule_wins_and_none_matches_nothing() -> None:
    detection = FakeDetection([OTHER, Window(match_type="glob", pattern="*", name="Anything")])
    assert detection.match(O).name == "Other"
    assert detection.match(G).name == "Anything"
    assert detection.match(None) is None
    assert FakeDetection([GAME]).match(X) is None


def test_with_no_focus_the_topmost_matching_window_is_recorded() -> None:
    detection, log = _detector(G, X, O)
    detection.start()
    assert detection.recordedWindow == O and detection.recordedRule is OTHER
    assert [name for name, _ in log if name == "target"] == ["target"]


def test_focusing_a_matching_window_fires_the_signals_in_order() -> None:
    detection, log = _detector(G, O, X)
    detection.start()
    log.clear()
    detection.focus(G)
    assert log == [("focus", G), ("entered", "Game"), ("target", "Game"), ("matches", None)]
    assert detection.activeMatch is GAME and detection.focusedWindow == G
    assert detection.isWindowFocused(GAME) and not detection.isWindowFocused(OTHER)


def test_focusing_an_unrelated_window_keeps_the_recorded_window() -> None:
    detection, log = _detector(G, O, X)
    detection.start()
    detection.focus(G)
    log.clear()
    detection.focus(X)
    assert log == [("focus", X), ("left", "Game")]
    assert detection.recordedWindow == G and detection.activeMatch is None


def test_the_recorded_window_follows_the_most_recent_focus() -> None:
    detection, log = _detector(G, O, X)
    detection.start()
    detection.focus(G)
    detection.focus(O)
    assert detection.recordedRule is OTHER
    detection.focus(X)
    detection.focus(G)
    assert detection.recordedRule is GAME


def test_closing_the_recorded_window_falls_back_to_the_last_focused_survivor() -> None:
    g2 = WindowInfo(4, "Second game", "game", "game.exe", 44)
    detection, log = _detector(G, g2, O, X)
    detection.start()
    detection.focus(G)
    detection.focus(O)
    detection.focus(X)
    log.clear()
    detection.open(G, g2, X)
    assert detection.recordedWindow == G
    assert ("target", "Game") in log


def test_without_focus_history_the_topmost_survivor_is_recorded() -> None:
    detection, _log = _detector(G, O, X)
    detection.start()
    detection.focus(G)
    detection.focus(X)
    detection.open(O, X)
    assert detection.recordedWindow == O


def test_closing_every_matching_window_clears_the_target() -> None:
    detection, log = _detector(G, X)
    detection.start()
    log.clear()
    detection.open(X)
    assert detection.recordedRule is None and detection.recordedWindow is None
    assert ("target", None) in log and ("matches", None) in log
    assert detection.matchedRules == []


def test_matched_rules_are_in_rule_order_not_window_order() -> None:
    detection, _log = _detector(O, G)
    detection.start()
    assert detection.matchedRules == [GAME, OTHER]


def test_two_windows_of_one_rule_list_the_rule_once() -> None:
    detection, _log = _detector(G, WindowInfo(9, "Game 2", "game"))
    detection.start()
    assert detection.matchedRules == [GAME]


def test_matches_changed_is_silent_when_nothing_changes() -> None:
    detection, log = _detector(G, X)
    detection.start()
    log.clear()
    detection.refresh()
    detection.focus(X)
    assert ("matches", None) not in log and ("target", "Game") not in log


def test_replacing_the_rules_reevaluates() -> None:
    detection, log = _detector(G, O)
    detection.start()
    log.clear()
    detection.setWindows([OTHER])
    assert detection.recordedRule is OTHER and detection.matchedRules == [OTHER]
    assert detection.windows == [OTHER] and detection.windows is not detection._windows
    detection.setWindows([])
    assert detection.recordedRule is None


def test_check_focus_reads_the_window_manager() -> None:
    detection, _log = _detector(G)
    detection.focused = G
    assert detection.checkFocus() == G
    assert detection.activeMatch is GAME


def test_the_poll_timer_notices_windows_opening_without_an_event(qtbot) -> None:
    detection, _log = _detector(X)
    detection._timer.setInterval(10)
    detection.start()
    assert detection.recordedRule is None
    detection.open_windows = [X, G]
    with qtbot.waitSignal(detection.targetChanged, timeout=2000):
        pass
    assert detection.recordedWindow == G
    detection.stop()
    assert not detection._timer.isActive()
