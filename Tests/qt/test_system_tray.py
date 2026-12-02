"""The tray icon and its menu."""

from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QMainWindow, QPushButton, QSystemTrayIcon, QWidget

from src.UI.Common.Theme import loadIcon
from src.UI.SystemTray import SystemTray


CLICKS: list[str] = []


@pytest.fixture
def parts(qtbot):
    CLICKS.clear()
    window = QMainWindow()
    actions = QWidget()
    qtbot.addWidget(window)
    qtbot.addWidget(actions)
    buttons = {name: QPushButton(name, actions) for name in ("Take Clip", "Record Desktop", "Hidden Away", "Back To Tray")}
    buttons["Hidden Away"].setEnabled(False)
    for name, button in buttons.items():
        button.clicked.connect(lambda _checked=False, n=name: CLICKS.append(n))
    tray = SystemTray(window, actions, loadIcon(), skip=(buttons["Back To Tray"],))
    return window, actions, buttons, tray


def _entries(tray: SystemTray) -> list[str]:
    return [a.text() for a in tray._menu.actions() if a.text()]


def test_menu_has_status_open_and_the_enabled_buttons(parts) -> None:
    _window, _actions, _buttons, tray = parts
    assert _entries(tray) == ["Not Recording", "Open Window", "Take Clip", "Record Desktop"]
    assert not tray._menu.actions()[0].isEnabled()


def test_menu_entries_click_the_matching_buttons(parts) -> None:
    _window, _actions, _buttons, tray = parts
    for action in tray._menu.actions():
        if action.text() in ("Take Clip", "Record Desktop"):
            action.trigger()
    assert CLICKS == ["Take Clip", "Record Desktop"]


def test_menu_is_rebuilt_when_it_opens(parts) -> None:
    _window, _actions, buttons, tray = parts
    buttons["Take Clip"].setText("Save Clip")
    buttons["Hidden Away"].setEnabled(True)
    tray.setStatus("Recording: Game")
    tray._menu.aboutToShow.emit()
    assert _entries(tray) == ["Recording: Game", "Open Window", "Save Clip", "Record Desktop", "Hidden Away"]


def test_status_goes_to_the_tooltip(parts) -> None:
    tray = parts[3]
    assert tray.toolTip() == "MasterCut"
    tray.setStatus("Recording: Game")
    assert tray.toolTip() == "MasterCut - Recording: Game"


def test_icon_follows_the_recording_state(parts) -> None:
    tray = parts[3]
    idle, recording = loadIcon().cacheKey(), loadIcon(True).cacheKey()
    assert idle != recording
    tray.setRecording(True)
    assert tray.icon().cacheKey() == tray._recordingIcon.cacheKey()
    tray.setRecording(False)
    assert tray.icon().cacheKey() == tray._icon.cacheKey()


def test_open_window_shows_restores_and_focuses(parts) -> None:
    window, _actions, _buttons, tray = parts
    window.showNormal, window.raise_, window.activateWindow = Mock(), Mock(), Mock()
    tray.openWindow()
    window.showNormal.assert_called_once()
    window.raise_.assert_called_once()
    window.activateWindow.assert_called_once()


def test_only_a_plain_click_opens_the_window(parts) -> None:
    window, _actions, _buttons, tray = parts
    window.showNormal = Mock()
    for reason in (QSystemTrayIcon.ActivationReason.Context, QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.MiddleClick):
        tray.activated.emit(reason)
    window.showNormal.assert_not_called()
    tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    window.showNormal.assert_called_once()
