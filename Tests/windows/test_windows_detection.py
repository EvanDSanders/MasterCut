import ctypes
import unittest
from unittest.mock import MagicMock, patch

from PySide6.QtCore import QCoreApplication

from src.Configuration.DataTypes.Window import Window
from src.Platforms.Windows.Detection import WindowsDetection


class WindowsDetectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.user = MagicMock()
        self.kernel = MagicMock()
        with patch("sys.platform", "win32"), patch.object(
            ctypes, "WinDLL", side_effect=[self.user, self.kernel], create=True
        ):
            self.detector = WindowsDetection()
        self.addCleanup(self.detector.stop)
        self.user.GetForegroundWindow.return_value = 123
        self.user.GetWindowTextW.side_effect = lambda _, buf, n: setattr(buf, "value", "My Drawing")
        self.user.GetClassNameW.side_effect = lambda _, buf, n: setattr(buf, "value", "PaintClass")
        self.user.GetWindowThreadProcessId.side_effect = lambda _, pid: setattr(pid._obj, "value", 42)
        self.kernel.OpenProcess.return_value = 99

        def image(handle, flags, path, size):
            path.value = r"C:\Apps\Paint.EXE"
            return True
        self.kernel.QueryFullProcessImageNameW.side_effect = image

    def test_all_match_modes_and_native_fields(self):
        info = self.detector.checkFocus()
        self.assertEqual((info.id, info.title, info.wm_class, info.executable, info.pid),
                         (123, "My Drawing", "PaintClass", "Paint.EXE", 42))
        for mode, pattern in [("class", "paintclass"), ("substring", "DRAW"),
                              ("glob", "pa*.exe"), ("regex", r"(?i)paint\.exe$")]:
            with self.subTest(mode=mode):
                target = Window(name="Paint", match_type=mode, pattern=pattern)
                self.detector.setWindows([target])
                self.assertEqual(self.detector.activeMatch, target)
        self.kernel.CloseHandle.assert_called_once_with(99)

    def test_repeated_samples_and_focus_loss(self):
        events = []
        self.detector.setWindows([Window(name="Paint", match_type="glob", pattern="*.exe")])
        self.detector.windowFocused.connect(lambda *_: events.append("enter"))
        self.detector.windowUnfocused.connect(lambda *_: events.append("leave"))
        with patch.object(self.detector, "listWindows", return_value=[]):
            self.detector.start()
        self.detector.checkFocus()
        self.user.GetForegroundWindow.return_value = 0
        self.assertIsNone(self.detector.checkFocus())
        self.detector.stop()
        self.assertEqual(events, ["enter", "leave"])
        self.assertFalse(self.detector.isHooked)

    def test_denied_process_access_preserves_title_and_class(self):
        self.kernel.OpenProcess.return_value = 0
        info = self.detector.checkFocus()
        self.assertEqual((info.title, info.wm_class, info.executable),
                         ("My Drawing", "PaintClass", ""))
        self.kernel.CloseHandle.assert_not_called()
