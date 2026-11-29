"""Headless checks for configuration display modes and the recording logo."""

import os
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, PropertyMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QMessageBox, QSpinBox
from pydantic import ValidationError

from src.Configuration.Config import Config, ReadWrite
from src.Configuration.DataTypes.RecordingSettings import RecordingSettings
from src.Configuration.DataTypes.Window import Window
from src.Recorder.RecordingService import RecordingService
from src.UI.Common.Theme import loadIcon, loadStyleSheet
from src.UI.MainWindow import MainWindow
from src.UI.Settings.AppConfigure import AppConfigure


class DisplayTests(unittest.TestCase):
    """Exercise mode switching without recording or changing saved configuration."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create the Qt application once."""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        """Isolate configuration mutations and disk writes from the user's settings."""
        original = dict(Config.CONFIG)
        Config.CONFIG.update(deepcopy(original))
        self.addCleanup(self._restoreConfig, original)
        folder = tempfile.TemporaryDirectory(dir="/tmp/opencode")
        self.addCleanup(folder.cleanup)
        self.configPath = Path(folder.name) / "settings.json"
        location = patch.object(ReadWrite, "getConfigPath", return_value=self.configPath)
        location.start()
        self.addCleanup(location.stop)

    @staticmethod
    def _restoreConfig(original: dict[str, object]) -> None:
        """Restore the original in-memory configuration after a test."""
        Config.CONFIG.clear()
        Config.CONFIG.update(original)

    def test_display_mode_persists(self) -> None:
        """Selection survives a config round-trip and rebuilding the panel."""
        panel = AppConfigure()
        panel.DisplayMode.setCurrentIndex(3)
        self.assertEqual(Config.getSettings().display_mode, 3)
        self.assertTrue(self.configPath.exists())
        Config.getSettings().display_mode = 0
        self.assertTrue(ReadWrite.load())
        with patch.object(ReadWrite, "save") as save:
            restored = AppConfigure()
            self.assertEqual(restored.DisplayMode.currentIndex(), 3)
            self.assertIs(restored.DeviceSwitch.currentWidget(), restored._modePages[3])
            save.assert_not_called()
        panel.deleteLater()
        restored.deleteLater()

    def test_exit_confirmation(self) -> None:
        """Active capture requires Yes; Shift or idle capture exits without prompting."""
        service = RecordingService(None, Mock())
        window = MainWindow(service=service)
        cases = (
            (True, Qt.KeyboardModifier.NoModifier, QMessageBox.StandardButton.No, False, True),
            (True, Qt.KeyboardModifier.NoModifier, QMessageBox.StandardButton.Yes, True, True),
            (True, Qt.KeyboardModifier.ShiftModifier, QMessageBox.StandardButton.No, True, False),
            (False, Qt.KeyboardModifier.NoModifier, QMessageBox.StandardButton.No, True, False),
        )
        for recording, modifiers, answer, exits, prompts in cases:
            with self.subTest(recording=recording, modifiers=modifiers, answer=answer):
                with (
                    patch.object(RecordingService, "isRecording", new_callable=PropertyMock, return_value=recording),
                    patch.object(QApplication, "queryKeyboardModifiers", return_value=modifiers),
                    patch.object(QApplication, "quit") as quitApp,
                    patch.object(QMessageBox, "question", return_value=answer) as question,
                ):
                    window.Exit.click()
                    self.assertEqual(quitApp.called, exits)
                    self.assertEqual(question.called, prompts)
                    if prompts:
                        self.assertEqual(question.call_args.args[-1], QMessageBox.StandardButton.No)
        window.deleteLater()

    def test_styled_spin_boxes_remain_editable(self) -> None:
        """The theme includes spin-box styling without breaking keyboard stepping."""
        stylesheet: str = loadStyleSheet()
        self.assertIn("QAbstractSpinBox", stylesheet)
        for spin in (QSpinBox(), QDoubleSpinBox()):
            spin.setStyleSheet(stylesheet)
            spin.setValue(5)
            spin.show()
            spin.setFocus()
            self.app.processEvents()
            QTest.keyClick(spin, Qt.Key.Key_Up)
            self.assertEqual(spin.value(), 6)
            QTest.keyClick(spin, Qt.Key.Key_Down)
            self.assertEqual(spin.value(), 5)
            spin.close()
            spin.deleteLater()

    def test_display_mode_validation_and_default(self) -> None:
        """Older settings default to Windows; unsupported display modes are rejected."""
        self.assertEqual(RecordingSettings.model_validate({}).display_mode, 0)
        with self.assertRaises(ValidationError):
            RecordingSettings(display_mode=4)

    def test_shared_save_and_load_buttons(self) -> None:
        """Both panels save the full config and refresh both panels after loading."""
        window = MainWindow()
        for controls in (window.AppConfigureWidget, window.SettingsWidget):
            Config.getSettings().display_mode = 2
            Config.getSettings().fps = 60
            controls.Save.click()
            self.assertTrue(self.configPath.exists())
            Config.getSettings().display_mode = 1
            Config.getSettings().fps = 30
            with patch.object(ReadWrite, "save") as save:
                controls.Load.click()
                save.assert_not_called()
            self.assertEqual(window.AppConfigureWidget.DisplayMode.currentIndex(), 2)
            self.assertEqual(window.SettingsWidget.Recording.Fps.currentData(), 60)
        window.deleteLater()

    def test_modes_preserve_widgets(self) -> None:
        """All four modes preserve the same section widgets, edits and highlights."""
        panel = AppConfigure()
        panel.resize(1400, 700)
        panel.show()
        rule = Window(name="Test", pattern="test", match_type="class")
        row = panel.WindowSettingsList.addWindow(rule)
        panel.WindowSettingsList.setStates(rule, [rule])
        panel.NewWindowPatern.setText("unfinished edit")
        for mode in (0, 1, 2, 3, 2, 0, 3, 1):
            panel.DisplayMode.setCurrentIndex(mode)
            self.app.processEvents()
            self.assertIs(panel.DeviceSwitch.currentWidget(), panel._modePages[mode])
            self.assertEqual(panel.WindowSettingsList.isVisible(), mode != 1)
            self.assertEqual(panel.AudioSettingsList.isVisible(), mode != 0)
            self.assertIs(row.rule, rule)
            self.assertEqual(row.property("state"), "recording")
            self.assertEqual(panel.NewWindowPatern.text(), "unfinished edit")
            if mode == 2:
                self.assertLess(panel.DeviceSwitchPage1.x(), panel.DeviceSwitchPage2.x())
            if mode == 3:
                self.assertLess(panel.DeviceSwitchPage1.y(), panel.DeviceSwitchPage2.y())
        panel.close()
        panel.deleteLater()

    def test_scroll_view_expands_lists(self) -> None:
        """Long lists use the outer scrollbar; leaving Scroll View removes imposed height."""
        panel = AppConfigure()
        panel.resize(1100, 500)
        for index in range(20):
            panel.WindowSettingsList.addWindow(Window(name=f"App {index}", pattern="x", match_type="class"))
        panel.DisplayMode.setCurrentIndex(3)
        panel.show()
        self.app.processEvents()
        self.app.processEvents()
        self.assertGreater(panel.SettingsScroll.verticalScrollBar().maximum(), 0)
        self.assertEqual(panel.WindowSettingsList.Scroll.verticalScrollBar().maximum(), 0)
        panel.DisplayMode.setCurrentIndex(0)
        self.assertEqual(panel.WindowSettingsList.Scroll.minimumHeight(), 0)
        panel.close()
        panel.deleteLater()

    def test_logo_tracks_recording_signal(self) -> None:
        """Recording state switches AppLogo's image and returns to the idle image."""
        service = RecordingService(None, Mock())
        window = MainWindow(service=service)
        window.show()
        self.app.processEvents()
        for recording in (False, True, False):
            service.recordingChanged.emit(recording)
            self.app.processEvents()
            actual = window.AppLogo.pixmap()
            expected = loadIcon(recording).pixmap(window.AppLogo.contentsRect().size())
            self.assertFalse(actual.isNull())
            self.assertEqual(actual.toImage(), expected.toImage())
            self.assertLessEqual(actual.width(), window.AppLogo.width())
            self.assertLessEqual(actual.height(), window.AppLogo.height())
        window.close()
        window.deleteLater()


if __name__ == "__main__":
    unittest.main()
