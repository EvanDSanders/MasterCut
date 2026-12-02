"""RunningConflict and PickWindow dialogs."""

import os

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QDialogButtonBox

from Tests.support.fakes import FakeProvider
from src.BackgroundDetection.Detection import WindowInfo
from src.Recorder.WindowProvider import DisplayInfo
from src.UI.PickWindow import PickResult, PickWindow
from src.UI.RunningConflict import Choice, RunningConflict


@pytest.mark.parametrize(
    ("button", "choice"), [("Kill", Choice.KILL), ("Exit", Choice.EXIT), ("OpenExit", Choice.OPEN_EXIT)]
)
def test_each_button_returns_its_choice(qtbot, button, choice) -> None:
    dialog = RunningConflict()
    qtbot.addWidget(dialog)
    QTimer.singleShot(0, getattr(dialog, button).click)
    assert dialog.ask() is choice


def test_closing_the_dialog_means_exit(qtbot) -> None:
    dialog = RunningConflict()
    qtbot.addWidget(dialog)
    QTimer.singleShot(0, dialog.reject)
    assert dialog.ask() is Choice.EXIT
    assert dialog.windowTitle() == "MasterCut"


GAME = WindowInfo(1, "Space Game", "spacegame", "space.exe", 11)
NOTES = WindowInfo(2, "notes.txt", "editor", "edit.exe", 12)
OWN = WindowInfo(3, "MasterCut", "mastercut", "python", os.getpid())
BARE = WindowInfo(4, "", "barewindow", "", 14)
DISPLAY = DisplayInfo("eDP-1", 2560, 1440)


@pytest.fixture
def picker(qtbot):
    provider = FakeProvider([GAME, NOTES, OWN, BARE], [DISPLAY])
    dialog = PickWindow(provider)
    qtbot.addWidget(dialog)
    return dialog, provider


def _texts(dialog: PickWindow, visible: bool = False) -> list[str]:
    items = [dialog.Entries.item(i) for i in range(dialog.Entries.count())]
    return [i.text() for i in items if not (visible and i.isHidden())]


def _ok(dialog: PickWindow):
    return dialog.Buttons.button(QDialogButtonBox.StandardButton.Ok)


def test_lists_displays_then_windows_without_our_own(picker) -> None:
    dialog, _provider = picker
    assert _texts(dialog) == [
        "Displays", "Display: eDP-1 (2560x1440)", "Windows", "[space.exe] Space Game", "[edit.exe] notes.txt", "[barewindow] barewindow",
    ]


def test_headings_cannot_be_selected(picker) -> None:
    dialog, _provider = picker
    assert dialog.Entries.item(0).flags() == Qt.ItemFlag.NoItemFlags
    assert dialog.Entries.item(2).flags() == Qt.ItemFlag.NoItemFlags
    dialog.Entries.setCurrentRow(0)
    assert dialog.chosen() is None and not _ok(dialog).isEnabled()


def test_ok_needs_a_selection_and_chosen_returns_it(picker) -> None:
    dialog, _provider = picker
    assert dialog.chosen() is None and not _ok(dialog).isEnabled()
    dialog.Entries.setCurrentRow(1)
    assert dialog.chosen() == PickResult(display=DISPLAY) and _ok(dialog).isEnabled()
    dialog.Entries.setCurrentRow(3)
    assert dialog.chosen() == PickResult(window=GAME)


def test_the_filter_hides_entries_but_keeps_headings(picker) -> None:
    dialog, _provider = picker
    dialog.Filter.setText("SPACE")
    assert _texts(dialog, visible=True) == ["Displays", "Windows", "[space.exe] Space Game"]
    dialog.Filter.setText("")
    assert len(_texts(dialog, visible=True)) == 6


def test_refresh_rereads_the_lists_and_keeps_the_filter(picker) -> None:
    dialog, provider = picker
    dialog.Filter.setText("notes")
    provider.windows = [WindowInfo(9, "notes v2", "editor", "edit.exe", 9)]
    dialog.Refresh.click()
    assert _texts(dialog, visible=True) == ["Displays", "Windows", "[edit.exe] notes v2"]


def test_double_click_accepts_the_selection(picker) -> None:
    dialog, _provider = picker
    dialog.show()
    dialog.Entries.setCurrentRow(4)
    dialog.Entries.itemDoubleClicked.emit(dialog.Entries.item(4))
    assert dialog.result() == QDialog.DialogCode.Accepted and dialog.chosen().window == NOTES


def test_accept_without_a_selection_does_nothing(picker) -> None:
    dialog, _provider = picker
    dialog.show()
    dialog._accept()
    assert dialog.isVisible() and dialog.result() != QDialog.DialogCode.Accepted
    dialog.Buttons.rejected.emit()
    assert dialog.result() == QDialog.DialogCode.Rejected
