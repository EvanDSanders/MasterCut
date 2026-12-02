"""The main window: panels, Quick Actions, recording wiring, hotkey and error handling."""

import types
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QMessageBox, QSystemTrayIcon

from Tests.support.fakes import FakeAudioDetection, FakeCapture, FakeDetection, FakeProvider
from src.BackgroundDetection.AudioDetection import AudioInfo
from src.BackgroundDetection.Detection import WindowInfo
from src.Configuration.Config import Config
from src.Configuration.DataTypes.AudioInput import AudioInput
from src.Configuration.DataTypes.Window import Window
from src.Media.ClipInfo import ClipInfo
from src.Recorder import RecordingService as service_module
from src.Recorder.RecordingService import RecordingService
from src.Recorder.WindowProvider import DisplayInfo
from src.System.Hotkey import Hotkey
from src.UI import MainWindow as module
from src.UI.Common import Theme
from src.UI.MainWindow import MainWindow
from src.UI.PickWindow import PickResult

RULE = Window(match_type="class", pattern="game", name="Game")
G = WindowInfo(1, "Game window", "game", "game.exe", 101)
DISPLAY = DisplayInfo("HDMI-1", 1920, 1080)
MIC = AudioInfo("alsa_input.yeti", "Yeti Microphone", "In")


class Setup:
    def __init__(self) -> None:
        self.detection = FakeDetection()
        self.provider = FakeProvider([G], [DISPLAY])
        self.audio = FakeAudioDetection()
        self.service = RecordingService(self.detection, self.provider, self.audio)
        self.hotkey = Hotkey()
        self.hotkey.register = Mock(return_value=None)
        self.window: MainWindow | None = None


@pytest.fixture
def parts(monkeypatch):
    FakeCapture.instances = []
    monkeypatch.setattr(service_module, "CaptureThread", FakeCapture)
    setup = Setup()
    yield setup
    setup.service.shutdown()
    QCoreApplication.processEvents()


@pytest.fixture
def make(parts, hold):
    def build(**overrides) -> MainWindow:
        arguments = dict(detection=parts.detection, service=parts.service, audio=parts.audio, hotkey=parts.hotkey)
        arguments.update(overrides)
        parts.window = hold(MainWindow(**arguments))
        return parts.window

    return build


@pytest.fixture
def warnings(monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: shown.append(args[2]))
    return shown


def test_without_a_service_the_recording_buttons_are_disabled(hold) -> None:
    window = hold(MainWindow())
    for button in (window.QuickClip, window.RecordDesktop, window.RecordPick, window.MasterCutEnabled):
        assert not button.isEnabled()


def test_home_shows_every_panel_and_blocks_their_mouse_input(make) -> None:
    window = make()
    assert window.expandedPanel is None and window.BackMenu.isHidden()
    for panel, label, content in window._panels:
        assert not panel.isHidden() and not label.isHidden()
        assert content.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_expanding_a_panel_hides_the_rest(make) -> None:
    window = make()
    window.expand(window.SettingsPanel)
    assert window.expandedPanel is window.SettingsPanel and not window.BackMenu.isHidden() and window.QuickActions.isHidden()
    for panel, label, content in window._panels:
        isThis = panel is window.SettingsPanel
        assert panel.isHidden() is not isThis and label.isHidden()
        assert content.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents) is not isThis
    window.BackMenu.click()
    assert window.expandedPanel is None and not window.QuickActions.isHidden() and window.BackMenu.isHidden()


def test_clicking_a_panel_at_home_expands_it_and_escape_goes_back(make) -> None:
    window = make()
    window.show()
    QTest.mouseClick(window.AppConfigurePanel, Qt.MouseButton.LeftButton)
    assert window.expandedPanel is window.AppConfigurePanel
    (escape,) = [s for s in window.findChildren(QShortcut) if s.key() == QKeySequence(Qt.Key.Key_Escape)]
    escape.activated.emit()
    assert window.expandedPanel is None


def test_opening_the_library_scans_the_clip_folders(make, monkeypatch) -> None:
    window = make()
    discover = Mock()
    monkeypatch.setattr(window.LibraryWidget, "discover", discover)
    window.expand(window.LibraryPanel)
    discover.assert_called_once()


def test_opening_a_clip_loads_it_in_the_editor(make, monkeypatch) -> None:
    window = make()
    load = Mock()
    monkeypatch.setattr(window.EditorWidget, "loadFile", load)
    window.LibraryWidget.openRequested.emit("/some/clip.mkv")
    assert window.expandedPanel is window.EditorPanel
    load.assert_called_once_with("/some/clip.mkv")


def test_to_tray_hides_the_window(make) -> None:
    window = make()
    window.show()
    window.ToTray.click()
    assert not window.isVisible()


def test_bring_to_front(make) -> None:
    window = make()
    window.showNormal, window.raise_, window.activateWindow = Mock(), Mock(), Mock()
    window.bringToFront()
    window.showNormal.assert_called_once()
    window.raise_.assert_called_once()
    window.activateWindow.assert_called_once()


def test_the_checkbox_arms_the_service_and_is_remembered(make, parts, tmp_path: Path) -> None:
    window = make()
    window.MasterCutEnabled.setChecked(True)
    assert parts.service.enabled and Config.getSettings().monitoring_enabled
    assert '"monitoring_enabled": true' in (tmp_path / "settings.json").read_text()
    window.MasterCutEnabled.setChecked(False)
    assert not parts.service.enabled and not Config.getSettings().monitoring_enabled


def test_a_stored_enabled_flag_arms_the_service_on_start(make, parts) -> None:
    Config.getSettings().monitoring_enabled = True
    window = make()
    assert window.MasterCutEnabled.isChecked() and parts.service.enabled


def test_quick_clip_takes_a_clip(make, monkeypatch) -> None:
    take = Mock()
    monkeypatch.setattr(RecordingService, "takeClip", take)
    window = make()
    window.QuickClip.click()
    take.assert_called_once()


def test_the_status_label_follows_the_service(make, parts) -> None:
    window = make()
    assert window.Status.text() == "Not Recording"
    parts.service.statusChanged.emit("Recording: Game")
    assert window.Status.text() == "Recording: Game"


def test_record_desktop_asks_once_then_starts_and_stops(make, parts, monkeypatch) -> None:
    window = make()
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kw: (asked.append(1), QMessageBox.StandardButton.Yes)[1])
    start = window.RecordDesktop.text()
    window.RecordDesktop.click()
    assert parts.service.isManual and asked == [1]
    assert window.RecordDesktop.text() == "Stop Recording" and not window.RecordPick.isEnabled()
    assert FakeCapture.instances[-1].source.label == "Desktop"
    window.RecordDesktop.click()
    assert not parts.service.isManual and window.RecordDesktop.text() == start and window.RecordPick.isEnabled()
    window.RecordDesktop.click()
    assert parts.service.isManual and asked == [1]


def test_declining_the_desktop_warning_records_nothing_and_asks_again(make, parts, monkeypatch) -> None:
    window = make()
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kw: (asked.append(1), QMessageBox.StandardButton.No)[1])
    window.RecordDesktop.click()
    window.RecordDesktop.click()
    assert not parts.service.isManual and asked == [1, 1]


class _Picker:
    choice: PickResult | None = None
    outcome = QDialog.DialogCode.Accepted

    def __init__(self, provider, parent=None) -> None:
        self.provider = provider

    def exec(self):
        return _Picker.outcome

    def chosen(self):
        return _Picker.choice


@pytest.fixture
def picker(monkeypatch):
    _Picker.outcome = QDialog.DialogCode.Accepted
    monkeypatch.setattr(module, "PickWindow", _Picker)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    return _Picker


def test_picking_a_window_records_it_under_its_rules_name(make, parts, picker) -> None:
    Config.addWindow(RULE)
    window = make()
    picker.choice = PickResult(window=G)
    window.RecordPick.click()
    assert parts.service.isManual and parts.service._kind == "window"
    assert FakeCapture.instances[-1].source.label == "Game window"
    assert parts.service._lastGame == "Game" and window.RecordPick.text() == "Stop Recording" and not window.RecordDesktop.isEnabled()
    window.RecordPick.click()
    assert not parts.service.isManual and window.RecordDesktop.isEnabled()


def test_a_picked_window_without_a_rule_is_named_after_its_class(make, parts, picker) -> None:
    window = make()
    picker.choice = PickResult(window=WindowInfo(8, "Whatever", "weird", "w.exe", 8))
    window.RecordPick.click()
    assert parts.service._lastGame == "weird"


def test_picking_a_display_records_it_as_the_desktop(make, parts, picker) -> None:
    window = make()
    picker.choice = PickResult(display=DISPLAY)
    window.RecordPick.click()
    assert FakeCapture.instances[-1].source.label == DISPLAY.label and parts.service._lastGame == service_module.DESKTOP_GAME


def test_cancelling_or_choosing_nothing_records_nothing(make, parts, picker) -> None:
    window = make()
    picker.outcome = QDialog.DialogCode.Rejected
    picker.choice = PickResult(window=G)
    window.RecordPick.click()
    picker.outcome = QDialog.DialogCode.Accepted
    picker.choice = None
    window.RecordPick.click()
    assert not parts.service.isManual


def test_the_hotkey_is_registered_and_takes_clips(make, parts, monkeypatch) -> None:
    take = Mock()
    monkeypatch.setattr(RecordingService, "takeClip", take)
    make()
    parts.hotkey.register.assert_called_once_with("<ctrl>+<alt>+c")
    parts.hotkey.triggered.emit()
    take.assert_called_once()


def test_a_hotkey_that_cannot_be_registered_is_reported(make, parts, warnings) -> None:
    parts.hotkey.register = Mock(return_value="Could not register the shortcut")
    make()
    QCoreApplication.processEvents()
    assert warnings == ["Could not register the shortcut"]


def test_a_rejected_new_hotkey_is_restored_and_explained(make, parts, warnings, tmp_path: Path) -> None:
    window = make()
    parts.hotkey.register = Mock(return_value="Could not register the shortcut '<ctrl>+x'")
    parts.hotkey._current = "<ctrl>+<alt>+c"
    Config.getSettings().hotkey = "<ctrl>+x"
    window.SettingsWidget.settingsChanged.emit()
    assert Config.getSettings().hotkey == "<ctrl>+<alt>+c" and warnings == ["Could not register the shortcut '<ctrl>+x'"]
    assert window.SettingsWidget.Recording.Hotkey.keySequence().toString() == "Ctrl+Alt+C"
    assert "<ctrl>+<alt>+c" in (tmp_path / "settings.json").read_text()


def test_errors_are_shown_when_visible_and_silenced_with_a_tray(make, parts, warnings, monkeypatch) -> None:
    window = make()
    window._onError("first")
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    window._onError("second")
    window.show()
    window._onError("third")
    assert warnings == ["first", "third"]


def test_service_errors_reach_the_user(make, parts, warnings) -> None:
    make()
    parts.service.errorOccurred.emit("Disk full")
    assert warnings == ["Disk full"]


def _info(**changes) -> ClipInfo:
    now = datetime(2026, 3, 5, tzinfo=timezone.utc)
    fields = dict(id="ABC123", name="ClipABC123", start=now, created=now, duration_s=1.0, game="G")
    fields.update(changes)
    return ClipInfo(**fields)


def test_a_saved_clip_is_announced_then_the_status_returns(make, parts, monkeypatch) -> None:
    window = make()
    later = []
    monkeypatch.setattr(module, "QTimer", types.SimpleNamespace(singleShot=lambda ms, fn: later.append((ms, fn))))
    window._onClipSaved("/x/ClipABC123.mkv", _info())
    assert window.Status.text() == "Clip saved: ClipABC123" and later[0][0] == 4000
    later[0][1]()
    assert window.Status.text() == parts.service.status


def test_a_saved_clip_is_indexed_and_its_thumbnail_plays_in_the_logo(make, parts, monkeypatch, tmp_path: Path) -> None:
    window = make()
    index, play = Mock(), Mock()
    monkeypatch.setattr(window.LibraryWidget, "indexFile", index)
    window.AppLogo.play = play
    clip = tmp_path / "ClipABC123.mkv"
    (tmp_path / "ClipABC123.jpg").write_bytes(b"jpg")
    info = _info(thumbnail="ClipABC123.jpg")
    window._onClipThumbnail(str(clip), info)
    play.assert_called_once_with(image=tmp_path / "ClipABC123.jpg")
    play.reset_mock()
    window._onClipThumbnail(str(clip), _info())
    window._onClipThumbnail(str(clip), "not an info")
    play.assert_not_called()


def test_recording_starts_the_red_theme(make, parts) -> None:
    window = make()
    parts.service.recordingChanged.emit(True)
    assert window.AppLogo._mode == "Recording"
    assert Theme.QApplication.instance().styleSheet() == Theme.bakeStyleSheets()[1]
    parts.service.recordingChanged.emit(False)
    assert Theme.QApplication.instance().styleSheet() == Theme.bakeStyleSheets()[0]


def test_detection_feeds_the_recent_list_and_the_highlight(make, parts) -> None:
    Config.addWindow(RULE)
    window = make()
    parts.detection.open_windows = [G]
    parts.detection.start()
    parts.detection.focus(G)
    recent = window.AppConfigureWidget.RecentWindows
    assert recent.count() == 1 and recent.item(0).text() == "Game window"
    window.AppConfigureWidget.reload()
    parts.detection.refresh()
    window._onMatchesChanged()
    assert window.AppConfigureWidget.WindowSettingsList._rows[0].property("state") == "recording"


def test_changing_the_window_rules_updates_detection(make, parts) -> None:
    window = make()
    assert parts.detection.windows == []
    Config.addWindow(RULE)
    Config.addWindow(Window(match_type="class", pattern="off", name="Off", enabled=False))
    window.AppConfigureWidget.windowsChanged.emit()
    assert parts.detection.windows == [RULE]


def test_audio_rules_reach_the_detector_and_the_recorder(make, parts, monkeypatch) -> None:
    layout = Mock()
    monkeypatch.setattr(RecordingService, "applyAudioLayout", layout)
    window = make()
    layout.reset_mock()
    parts.audio.fake_devices = [MIC]
    rule = AudioInput(match_type="substring", pattern="yeti", name="Mic")
    Config.addAudioDevice(rule)
    window.AppConfigureWidget.audioChanged.emit()
    assert parts.audio.detectedRules == [rule] and layout.called
    assert window.AppConfigureWidget.AudioSources.count() == 1


def test_loading_the_config_refreshes_the_configure_panel(make, tmp_path: Path) -> None:
    window = make()
    Config.addWindow(RULE)
    window.SettingsWidget.saveConfig()
    Config.CONFIG["windows"] = []
    window.SettingsWidget.loadConfig()
    assert len(window.AppConfigureWidget.WindowSettingsList._rows) == 1
