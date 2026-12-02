"""The Configure Apps panel: recent windows, adding and deleting rules, audio sources."""

import json
import os
import re
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QToolTip

from src.BackgroundDetection.AudioDetection import AudioInfo
from src.BackgroundDetection.Detection import WindowInfo
from src.Configuration.Config import Config
from src.Configuration.DataTypes.AudioInput import AudioInput
from src.Configuration.DataTypes.AudioOutput import AudioOutput
from src.Configuration.DataTypes.Window import Window
from src.UI.Settings import AppConfigure as module
from src.UI.Settings.AppConfigure import AppConfigure
from src.UI.Settings.WindowSetting import MATCH_TYPES, STATE_MATCHED, STATE_RECORDING

GAME = WindowInfo(1, "Space Game 1.2", "spacegame", "space.exe", 1001)
EDITOR = WindowInfo(2, "notes.txt - Editor", "editor", "edit.exe", 1002)
MIC = AudioInfo("alsa_input.yeti", "Yeti Microphone", "In")
SPEAKERS = AudioInfo("alsa_output.pci.monitor", "Monitor of Speakers", "Out")


@pytest.fixture
def panel(qtbot, monkeypatch):
    widget = AppConfigure()
    qtbot.addWidget(widget)
    widget.tips = []
    monkeypatch.setattr(QToolTip, "showText", lambda _pos, text, *rest: widget.tips.append(text))
    widget.events = []
    widget.windowsChanged.connect(lambda: widget.events.append("windows"))
    widget.audioChanged.connect(lambda: widget.events.append("audio"))
    widget.events.clear()
    return widget


def _saved(tmp_path: Path) -> dict:
    return json.loads((tmp_path / "settings.json").read_text())


def _select_recent(panel, info) -> None:
    for i in range(panel.RecentWindows.count()):
        if panel.RecentWindows.item(i).data(Qt.ItemDataRole.UserRole) == info:
            panel.RecentWindows.itemClicked.emit(panel.RecentWindows.item(i))
            return
    raise AssertionError("window not in the recent list")


def _recent(panel) -> list[WindowInfo]:
    return [panel.RecentWindows.item(i).data(Qt.ItemDataRole.UserRole) for i in range(panel.RecentWindows.count())]


def test_recent_windows_are_newest_first_and_unique_by_class_and_executable(panel) -> None:
    panel.addRecent(GAME)
    panel.addRecent(EDITOR)
    assert _recent(panel) == [EDITOR, GAME]
    renamed = WindowInfo(5, "Space Game 1.3", "spacegame", "space.exe", 1005)
    panel.addRecent(renamed)
    assert _recent(panel) == [renamed, EDITOR]
    assert panel.RecentWindows.item(0).text() == "Space Game 1.3"


@pytest.mark.parametrize(
    "info",
    [None, WindowInfo(9, "Mine", "mine", "mine", os.getpid()), WindowInfo(9, "", "", "x", 5)],
)
def test_some_windows_are_never_listed(panel, info) -> None:
    panel.addRecent(info)
    assert panel.RecentWindows.count() == 0


def test_the_recent_list_is_capped(panel) -> None:
    for i in range(module.MAX_RECENT + 5):
        panel.addRecent(WindowInfo(i, f"Window {i}", f"class{i}", f"exe{i}", 5000 + i))
    assert panel.RecentWindows.count() == module.MAX_RECENT
    assert panel.RecentWindows.item(0).text() == f"Window {module.MAX_RECENT + 4}"


@pytest.mark.parametrize(
    ("match_type", "expected"),
    [("class", "spacegame"), ("substring", "Space Game 1.2"), ("glob", "space.exe"), ("regex", re.escape("space.exe"))],
)
def test_clicking_a_recent_window_fills_the_pattern_for_the_match_type(panel, match_type, expected) -> None:
    panel.addRecent(GAME)
    panel.NewWindowClass.setCurrentIndex(MATCH_TYPES.index(match_type))
    _select_recent(panel, GAME)
    assert panel.NewWindowPatern.text() == expected


def test_changing_the_match_type_refills_the_pattern(panel) -> None:
    panel.addRecent(GAME)
    _select_recent(panel, GAME)
    assert panel.NewWindowPatern.text() == "spacegame"
    panel.NewWindowClass.setCurrentIndex(MATCH_TYPES.index("glob"))
    assert panel.NewWindowPatern.text() == "space.exe"


def test_detection_string_falls_back_to_the_title_when_other_fields_are_empty(panel) -> None:
    bare = WindowInfo(3, "Only a title")
    expected = {"class": "Only a title", "substring": "Only a title", "glob": "Only a title", "regex": re.escape("Only a title")}
    for match_type, text in expected.items():
        panel.NewWindowClass.setCurrentIndex(MATCH_TYPES.index(match_type))
        assert panel._detectionString(bare) == text


def test_adding_a_rule_from_a_recent_window(panel, tmp_path: Path) -> None:
    panel.addRecent(GAME)
    _select_recent(panel, GAME)
    panel.NewWindowAdd.click()
    (rule,) = Config.getWindows()
    assert (rule.match_type, rule.pattern, rule.name) == ("class", "spacegame", "Space Game 1.2")
    assert [row.rule for row in panel.WindowSettingsList._rows] == [rule]
    assert panel.NewWindowPatern.text() == "" and panel.events == ["windows"]
    assert _saved(tmp_path)["windows"][0]["pattern"] == "spacegame"


def test_a_typed_pattern_names_the_rule_after_itself(panel) -> None:
    panel.addRecent(GAME)
    _select_recent(panel, GAME)
    panel.NewWindowPatern.setText("something else")
    panel.NewWindowAdd.click()
    assert Config.getWindows()[0].name == "something else"


def test_pressing_enter_adds_the_rule_too(panel) -> None:
    panel.NewWindowPatern.setText("*.exe")
    panel.NewWindowClass.setCurrentIndex(MATCH_TYPES.index("glob"))
    panel.NewWindowPatern.returnPressed.emit()
    assert [(w.match_type, w.pattern) for w in Config.getWindows()] == [("glob", "*.exe")]


@pytest.mark.parametrize(("match_type", "pattern"), [("regex", "("), ("class", "")])
def test_invalid_input_shows_a_tooltip_and_adds_nothing(panel, match_type, pattern) -> None:
    panel.NewWindowClass.setCurrentIndex(MATCH_TYPES.index(match_type))
    panel.NewWindowPatern.setText(pattern)
    panel.NewWindowAdd.click()
    assert Config.getWindows() == [] and panel.tips and panel.events == []


def test_deleting_and_editing_rules_is_saved(panel, tmp_path: Path) -> None:
    keep, drop = Window(match_type="class", pattern="a", name="A"), Window(match_type="class", pattern="b", name="B")
    Config.CONFIG["windows"] = [keep, drop]
    panel.reload()
    panel.events.clear()
    panel.WindowSettingsList._rows[0].Name.setText("Renamed")
    panel.WindowSettingsList._rows[0].Name.editingFinished.emit()
    assert [w["name"] for w in _saved(tmp_path)["windows"]] == ["Renamed", "B"]
    panel.WindowSettingsList._rows[1].Delete.click()
    assert Config.getWindows() == [keep] and [w["name"] for w in _saved(tmp_path)["windows"]] == ["Renamed"]
    assert panel.events == ["windows", "windows"]


def test_reload_shows_the_stored_rules_without_saving(panel, monkeypatch) -> None:
    Config.CONFIG["windows"] = [Window(match_type="class", pattern="a", name="A")]
    Config.CONFIG["audio"] = [AudioInput(match_type="class", pattern="m", name="M")]
    saves = []
    monkeypatch.setattr(module.ReadWrite, "save", lambda *a: saves.append(1))
    panel.reload()
    assert len(panel.WindowSettingsList._rows) == 1 and len(panel.AudioSettingsList._rows) == 1
    assert saves == [] and panel.events == ["windows", "audio"]


def test_match_highlights_reach_the_list(panel) -> None:
    a, b = Window(match_type="class", pattern="a", name="A"), Window(match_type="class", pattern="b", name="B")
    Config.CONFIG["windows"] = [a, b]
    panel.reload()
    panel.onMatchesChanged(a, [a, b])
    assert [row.property("state") for row in panel.WindowSettingsList._rows] == [STATE_RECORDING, STATE_MATCHED]


def test_detected_audio_rules_reach_the_list(panel) -> None:
    mic = AudioInput(match_type="class", pattern="m", name="M")
    Config.CONFIG["audio"] = [mic]
    panel.reload()
    panel.onAudioDetected([mic])
    assert panel.AudioSettingsList._rows[0].property("detected") is True


def _audio_items(panel) -> list[AudioInfo]:
    return [panel.AudioSources.item(i).data(Qt.ItemDataRole.UserRole) for i in range(panel.AudioSources.count())]


def _click_device(panel, info) -> None:
    panel.AudioSources.itemClicked.emit(panel.AudioSources.item(_audio_items(panel).index(info)))


def test_audio_sources_are_listed_with_labels_and_keep_their_selection(panel) -> None:
    panel.setAudioDevices([MIC, SPEAKERS])
    assert [panel.AudioSources.item(i).text() for i in range(2)] == ["[In] Yeti Microphone", "[Out] Monitor of Speakers"]
    _click_device(panel, SPEAKERS)
    panel.setAudioDevices([MIC, SPEAKERS])
    assert panel.AudioSources.item(1).isSelected() and not panel.AudioSources.item(0).isSelected()


@pytest.mark.parametrize(
    ("match_type", "expected"),
    [("class", "alsa_input.yeti"), ("substring", "Yeti Microphone"), ("glob", "alsa_input.yeti"), ("regex", re.escape("alsa_input.yeti"))],
)
def test_clicking_a_device_fills_the_pattern(panel, match_type, expected) -> None:
    panel.setAudioDevices([MIC])
    panel.NewAudioClass.setCurrentIndex(MATCH_TYPES.index(match_type))
    _click_device(panel, MIC)
    assert panel.NewAudioPatern.text() == expected


def test_adding_an_audio_rule_from_a_selected_device_takes_its_kind(panel, tmp_path: Path) -> None:
    panel.setAudioDevices([MIC, SPEAKERS])
    _click_device(panel, SPEAKERS)
    panel.NewAudioAdd.click()
    (rule,) = Config.getAudioDevices()
    assert isinstance(rule, AudioOutput) and rule.name == "Monitor of Speakers" and rule.pattern == "alsa_output.pci.monitor"
    assert panel.NewAudioPatern.text() == "" and panel.AudioSources.selectedItems() == []
    assert panel.events == ["audio"] and _saved(tmp_path)["audio"][0]["type"] == "Out"


def test_a_typed_pattern_takes_the_kind_of_the_first_matching_device(panel) -> None:
    panel.setAudioDevices([SPEAKERS, MIC])
    panel.NewAudioClass.setCurrentIndex(MATCH_TYPES.index("substring"))
    panel.NewAudioPatern.setText("yeti")
    panel.NewAudioAdd.click()
    (rule,) = Config.getAudioDevices()
    assert isinstance(rule, AudioInput) and rule.name == "yeti"


def test_an_edited_pattern_ignores_the_selected_device(panel) -> None:
    panel.setAudioDevices([MIC, SPEAKERS])
    _click_device(panel, MIC)
    panel.NewAudioPatern.setText("monitor")
    panel.NewAudioClass.blockSignals(True)
    panel.NewAudioClass.setCurrentIndex(MATCH_TYPES.index("substring"))
    panel.NewAudioClass.blockSignals(False)
    panel.NewAudioAdd.click()
    (rule,) = Config.getAudioDevices()
    assert isinstance(rule, AudioOutput) and rule.name == "monitor"


def test_a_pattern_no_present_device_matches_is_refused(panel) -> None:
    panel.setAudioDevices([MIC])
    panel.NewAudioPatern.setText("nothing here")
    panel.NewAudioAdd.click()
    assert Config.getAudioDevices() == [] and panel.tips == ["No present device matches. Pick one from the list."]


def test_an_invalid_audio_pattern_shows_the_validation_message(panel) -> None:
    panel.setAudioDevices([MIC])
    panel.NewAudioClass.setCurrentIndex(MATCH_TYPES.index("regex"))
    panel.NewAudioPatern.setText("(")
    panel.NewAudioAdd.click()
    assert Config.getAudioDevices() == [] and panel.tips and "regex" in panel.tips[0].lower()


def test_audio_rules_can_be_edited_and_deleted(panel, tmp_path: Path) -> None:
    mic, desk = AudioInput(match_type="class", pattern="m", name="M"), AudioOutput(match_type="class", pattern="d", name="D")
    Config.CONFIG["audio"] = [mic, desk]
    panel.reload()
    panel.events.clear()
    panel.AudioSettingsList._rows[0].Name.setText("Voice")
    panel.AudioSettingsList._rows[0].Name.editingFinished.emit()
    panel.AudioSettingsList._rows[1].Delete.click()
    assert Config.getAudioDevices() == [mic] and mic.name == "Voice"
    assert [r["name"] for r in _saved(tmp_path)["audio"]] == ["Voice"] and panel.events == ["audio", "audio"]
