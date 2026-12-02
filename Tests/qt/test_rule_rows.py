"""Rule rows and their lists: window rules and audio rules."""

import pytest

from src.Configuration.DataTypes.AudioInput import AudioInput
from src.Configuration.DataTypes.AudioOutput import AudioOutput
from src.Configuration.DataTypes.Window import Window
from src.UI.Settings.AudioSetting import AudioSetting
from src.UI.Settings.AudioSettingsList import AudioSettingsList
from src.UI.Settings.WindowSetting import MATCH_TYPES, STATE_MATCHED, STATE_NONE, STATE_RECORDING, WindowSetting
from src.UI.Settings.WindowSettingsList import WindowSettingsList


def _window(name: str = "Game", pattern: str = "game", match_type: str = "class") -> Window:
    return Window(match_type=match_type, pattern=pattern, name=name)


def _mic(name: str = "Mic", pattern: str = "yeti", match_type: str = "substring") -> AudioInput:
    return AudioInput(match_type=match_type, pattern=pattern, name=name)


def _edit(row, **fields) -> None:
    """Type into the row the way a user would, ending with the signal a line edit sends on Enter."""
    if "name" in fields:
        row.Name.setText(fields["name"])
        row.Name.editingFinished.emit()
    if "pattern" in fields:
        row.MatchString.setText(fields["pattern"])
        row.MatchString.editingFinished.emit()
    if "match_type" in fields:
        row.MatchType.setCurrentIndex(MATCH_TYPES.index(fields["match_type"]))
    if "enabled" in fields:
        row.Enabled.setChecked(fields["enabled"])


@pytest.fixture(params=["window", "audio"])
def row(request, qtbot):
    widget = WindowSetting(_window()) if request.param == "window" else AudioSetting(_mic())
    qtbot.addWidget(widget)
    return widget


def test_row_shows_the_rule(row) -> None:
    assert row.Name.text() == row.rule.name
    assert row.MatchString.text() == row.rule.pattern
    assert MATCH_TYPES[row.MatchType.currentIndex()] == row.rule.match_type
    assert row.Enabled.isChecked() is True


def test_edits_change_the_rule_in_place_and_are_announced(row) -> None:
    rule = row.rule
    seen = []
    row.edited.connect(seen.append)
    _edit(row, name="Renamed")
    _edit(row, pattern="new pattern")
    _edit(row, match_type="glob")
    _edit(row, enabled=False)
    assert row.rule is rule
    assert (rule.name, rule.pattern, rule.match_type, rule.enabled) == ("Renamed", "new pattern", "glob", False)
    assert seen == [rule] * 4


def test_unchanged_values_are_not_announced(row) -> None:
    seen = []
    row.edited.connect(seen.append)
    row.Name.editingFinished.emit()
    row.MatchString.editingFinished.emit()
    assert seen == []


@pytest.mark.parametrize("field", ["name", "pattern"])
def test_empty_values_are_rejected_and_the_row_reverts(row, field) -> None:
    before = (row.rule.name, row.rule.pattern)
    seen = []
    row.edited.connect(seen.append)
    _edit(row, **{field: ""})
    assert (row.rule.name, row.rule.pattern) == before and seen == []
    assert (row.Name.text(), row.MatchString.text()) == before


def test_switching_to_regex_with_an_invalid_pattern_reverts_the_combo(row) -> None:
    _edit(row, pattern="(")
    seen = []
    row.edited.connect(seen.append)
    _edit(row, match_type="regex")
    assert row.rule.match_type != "regex" and seen == []
    assert MATCH_TYPES[row.MatchType.currentIndex()] == row.rule.match_type


def test_delete_button_requests_deletion(row) -> None:
    requested = []
    row.deleteRequested.connect(requested.append)
    row.Delete.click()
    assert requested == [row.rule]


def test_window_row_state_is_a_style_property(qtbot) -> None:
    row = WindowSetting(_window())
    qtbot.addWidget(row)
    assert row.property("state") == STATE_NONE
    row.setState(STATE_RECORDING)
    assert row.property("state") == STATE_RECORDING
    row.setState(STATE_RECORDING)
    row.setState(STATE_MATCHED)
    assert row.property("state") == STATE_MATCHED


def test_audio_row_shows_its_kind_and_detection(qtbot) -> None:
    mic, desk = AudioSetting(_mic()), AudioSetting(AudioOutput(match_type="class", pattern="x.monitor", name="Desktop"))
    qtbot.addWidget(mic)
    qtbot.addWidget(desk)
    assert (mic.SourceType.text(), desk.SourceType.text()) == ("In", "Out")
    assert mic.property("detected") is False
    mic.setDetected(True)
    assert mic.property("detected") is True
    mic.setDetected(True)
    mic.setDetected(False)
    assert mic.property("detected") is False


def test_audio_row_keeps_the_rule_type_when_edited(qtbot) -> None:
    desk = AudioSetting(AudioOutput(match_type="class", pattern="x.monitor", name="Desktop"))
    qtbot.addWidget(desk)
    _edit(desk, name="Speakers")
    assert isinstance(desk.rule, AudioOutput) and desk.rule.name == "Speakers"


def _rows(lst) -> list:
    return [lst._rows[i].rule for i in range(len(lst._rows))]


def test_window_list_adds_removes_and_clears_by_identity(qtbot) -> None:
    lst = WindowSettingsList()
    qtbot.addWidget(lst)
    one, twin, other = _window(), _window(), _window("Other", "other")
    for rule in (one, twin, other):
        lst.addWindow(rule)
    assert _rows(lst) == [one, twin, other]
    assert lst.removeWindow(twin) is True
    assert len(_rows(lst)) == 2 and _rows(lst)[0] is one and _rows(lst)[1] is other
    assert lst.removeWindow(twin) is False
    lst.clear()
    assert _rows(lst) == []
    lst.setWindows([one, other])
    lst.setWindows([other])
    assert _rows(lst) == [other]


def test_window_list_tints_recorded_and_matched_rows(qtbot) -> None:
    lst = WindowSettingsList()
    qtbot.addWidget(lst)
    a, b, c = _window("a", "a"), _window("b", "b"), _window("c", "c")
    lst.setWindows([a, b, c])
    lst.setStates(b, [a, b])
    assert [row.property("state") for row in lst._rows] == [STATE_MATCHED, STATE_RECORDING, STATE_NONE]
    assert lst.recorded is b
    lst.setStates(None, [])
    assert [row.property("state") for row in lst._rows] == [STATE_NONE] * 3


def test_a_row_added_later_gets_the_current_tint(qtbot) -> None:
    lst = WindowSettingsList()
    qtbot.addWidget(lst)
    rule = _window()
    lst.setStates(rule, [rule])
    assert lst.addWindow(rule).property("state") == STATE_RECORDING


def test_window_list_forwards_row_signals(qtbot) -> None:
    lst = WindowSettingsList()
    qtbot.addWidget(lst)
    rule = _window()
    row = lst.addWindow(rule)
    edited, deleted = [], []
    lst.windowEdited.connect(edited.append)
    lst.windowDeleteRequested.connect(deleted.append)
    _edit(row, name="Changed")
    row.Delete.click()
    assert edited == [rule] and deleted == [rule]


def test_audio_list_keeps_order_and_detection(qtbot) -> None:
    lst = AudioSettingsList()
    qtbot.addWidget(lst)
    first, second, third = _mic("a", "a"), _mic("b", "b"), AudioOutput(match_type="class", pattern="c", name="c")
    lst.setDevices([first, second])
    lst.setDetected([second])
    assert [row.property("detected") for row in lst._rows] == [False, True]
    lst.addDevice(third)
    assert _rows(lst) == [first, second, third]
    lst.setDetected([third])
    assert [row.property("detected") for row in lst._rows] == [False, False, True]
    row = lst.addDevice(_mic("late", "late"))
    assert row.property("detected") is False


def test_audio_list_remove_clear_and_signals(qtbot) -> None:
    lst = AudioSettingsList()
    qtbot.addWidget(lst)
    one, twin = _mic(), _mic()
    lst.setDevices([one, twin])
    edited, deleted = [], []
    lst.deviceEdited.connect(edited.append)
    lst.deviceDeleteRequested.connect(deleted.append)
    _edit(lst._rows[0], name="Renamed")
    lst._rows[1].Delete.click()
    assert edited == [one] and deleted == [twin]
    assert lst.removeDevice(twin) is True and lst.removeDevice(twin) is False
    assert _rows(lst) == [one]
    lst.clear()
    assert _rows(lst) == []
