"""Headless control wiring tests; not evidence of Windows capture/hotkey support."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_AUDIO_BACKEND','pulseaudio')
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    from mastercut.gui import Window
    HAS_QT=True
except ImportError:
    HAS_QT=False
from mastercut.config import Config,Application


@unittest.skipUnless(HAS_QT,'PySide6 required')
class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt=QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.path=self.root/'config.json'
        Config(str(self.root),str(self.root),min_free_mb=0).save(self.path)
        self.patch=patch.object(Window,'connect_engine');self.patch.start();self.addCleanup(self.patch.stop)
        self.window=Window(self.path);self.window.timer.stop();self.qt.processEvents()
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.window.timer.stop();self.window.tray.hide()
        self.window.pool.shutdown(wait=True);self.window.media_pool.shutdown(wait=True)
        self.window.deleteLater();self.qt.processEvents()

    def test_required_controls_present(self):
        self.assertEqual(self.window.centralWidget().count(),4)
        self.assertTrue(self.window.auto.isChecked())
        self.assertEqual(self.window.shortcut.keySequence().toString(),'Ctrl+Alt+S')

    def test_add_disable_remove_application_persists(self):
        with patch('mastercut.gui.QInputDialog.getItem',return_value=('Window capture',True)):
            self.window.add_path(str(self.root/'game.exe'))
        self.assertEqual(len(Config.load(self.path).applications),1)
        self.window.apps.item(0).setCheckState(Qt.Unchecked)
        self.assertFalse(Config.load(self.path).applications[0].enabled)
        self.window.apps.setCurrentRow(0);self.window.remove_app()
        self.assertEqual(Config.load(self.path).applications,[])

    def test_auto_monitor_setting_persists(self):
        self.window.auto.setChecked(False)
        self.assertFalse(Config.load(self.path).auto_monitor)

    def test_application_priority_reorders(self):
        self.window.config.applications=[Application(str(self.root/'a.exe'),'A'),Application(str(self.root/'b.exe'),'B')]
        self.window.persist_apps();self.window.apps.setCurrentRow(1);self.window.move_up()
        self.assertEqual(Config.load(self.path).applications[0].name,'B')

    def test_library_filter(self):
        file=self.root/'recordings'/'test.mkv';file.write_bytes(b'media')
        self.window.storage.register(file,'ExampleGame')
        self.window.refresh_library();self.assertEqual(self.window.clips.count(),1)
        self.window.filter.setText('other');self.assertEqual(self.window.clips.count(),0)
        self.window.filter.setText('example');self.assertEqual(self.window.clips.count(),1)

    def test_shortcut_applies_without_engine_restart(self):
        self.window.shortcut.setKeySequence('Ctrl+Shift+K')
        with patch.object(self.window.shortcuts,'bind') as bind, patch.object(self.window,'create_engine') as engine:
            self.window.apply_hotkey()
            self.window.future[0].result(timeout=5)
            self.window.poll()
            bind.assert_called_once_with('Ctrl+Shift+K')
            engine.assert_not_called()
        self.assertEqual(Config.load(self.path).hotkey,'Ctrl+Shift+K')
