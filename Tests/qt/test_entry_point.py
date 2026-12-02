"""MasterCut.py: platform factories, command line options and the start-up wiring of main()."""

import types
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox, QSystemTrayIcon

from Tests.support.fakes import FakeAudioDetection, FakeDetection, FakeProvider
from src import MasterCut as module
from src import Monitor
from src.BackgroundDetection.Detection import WindowInfo
from src.Configuration.DataTypes.Window import Window
from src.Platforms.LinuxX11.AudioDetection import PulseAudioDetection
from src.Platforms.LinuxX11.Detection import X11Detection
from src.Platforms.LinuxX11.WindowProvider import X11WindowProvider
from src.SingleInstance import SingleInstance
from src.UI.MainWindow import MainWindow
from src.UI.RunningConflict import Choice


def _platform(monkeypatch, name: str) -> None:
    monkeypatch.setattr(module, "sys", types.SimpleNamespace(platform=name, argv=["mastercut"]))


@pytest.mark.posix
def test_linux_gets_the_x11_and_pulse_backends(monkeypatch) -> None:
    _platform(monkeypatch, "linux")
    assert isinstance(module.createDetection(), X11Detection)
    assert isinstance(module.createAudioDetection(), PulseAudioDetection)
    assert isinstance(module.createProvider(), X11WindowProvider)


def test_windows_gets_the_windows_backends(monkeypatch) -> None:
    _platform(monkeypatch, "win32")
    for target, factory in (
        ("src.Platforms.Windows.Detection.WindowsDetection", module.createDetection),
        ("src.Platforms.Windows.AudioDetection.WindowsAudioDetection", module.createAudioDetection),
        ("src.Platforms.Windows.WindowProvider.WindowsWindowProvider", module.createProvider),
    ):
        made = Mock(return_value="backend")
        monkeypatch.setattr(target, made)
        assert factory() == "backend"
        made.assert_called_once_with()


def test_other_platforms_get_nothing(monkeypatch) -> None:
    _platform(monkeypatch, "darwin")
    assert module.createDetection() is None and module.createAudioDetection() is None and module.createProvider() is None


def _run(monkeypatch, *arguments: str) -> int:
    monkeypatch.setattr(module.sys, "argv", ["mastercut", *arguments])
    return module.main()


def test_doctor_reports_the_media_tools(monkeypatch, capsys) -> None:
    assert _run(monkeypatch, "--doctor") == 0
    out = capsys.readouterr().out
    assert "PyAV" in out and "H.264 and AAC" in out and "FFmpeg for saving clips:" in out


def test_doctor_fails_without_ffmpeg(monkeypatch, capsys) -> None:
    monkeypatch.setattr("shutil.which", lambda _name: None)
    assert _run(monkeypatch, "--doctor") == 1
    assert "missing" in capsys.readouterr().out


def test_check_window_is_windows_only(monkeypatch) -> None:
    with pytest.raises(SystemExit) as stop:
        _run(monkeypatch, "--check-window")
    assert stop.value.code == 2


def test_unknown_options_and_match_types_are_refused(monkeypatch) -> None:
    for arguments in (("--nonsense",), ("--match", "fuzzy", "--target", "x")):
        with pytest.raises(SystemExit) as stop:
            _run(monkeypatch, *arguments)
        assert stop.value.code == 2


def test_target_runs_the_monitor_with_the_rules(monkeypatch) -> None:
    monitor = Mock(return_value=7)
    monkeypatch.setattr(Monitor, "monitor", monitor)
    assert _run(monkeypatch, "--match", "regex", "--target", "a", "--target", "b") == 7
    monitor.assert_called_once_with(module.createDetection, "regex", ["a", "b"])


class _App(QObject):
    """Stands in for QApplication so main() can run inside the test process."""

    aboutToQuit = Signal()

    def __init__(self, exitCode: int = 0) -> None:
        super().__init__()
        self.exitCode = exitCode
        self.quit = Mock()
        self.setApplicationName, self.setDesktopFileName = Mock(), Mock()
        self.setWindowIcon, self.setQuitOnLastWindowClosed = Mock(), Mock()
        self.ran = False

    def exec(self) -> int:
        self.ran = True
        return self.exitCode


class _Instance(SingleInstance):
    def __init__(self, acquired: bool = True, killed: bool = True) -> None:
        super().__init__("MCTestMain")
        self._acquired, self._killed = acquired, killed
        self.opened, self.released = False, False

    def acquire(self) -> bool:
        return self._acquired

    def openOther(self) -> bool:
        self.opened = True
        return True

    def killOther(self, timeout: float = 5.0) -> bool:
        return self._killed

    def release(self) -> None:
        self.released = True


class World:
    def __init__(self, monkeypatch, hold) -> None:
        self.app = _App(exitCode=5)
        self.instance = _Instance()
        self.detection, self.audio, self.provider = FakeDetection(), FakeAudioDetection(), FakeProvider()
        monkeypatch.setattr(module, "QApplication", lambda argv: self.app)
        monkeypatch.setattr(module, "signal", types.SimpleNamespace(signal=Mock(), SIGINT=2))
        monkeypatch.setattr(module, "SingleInstance", lambda: self.instance)
        monkeypatch.setattr(module, "createDetection", lambda: self.detection)
        monkeypatch.setattr(module, "createAudioDetection", lambda: self.audio)
        monkeypatch.setattr(module, "createProvider", lambda: self.provider)
        monkeypatch.setattr(module, "MainWindow", self._window)
        self.hold = hold
        monkeypatch.setattr(module.Hotkey, "register", Mock(return_value=None))
        monkeypatch.setattr(module.ReadWrite, "load", Mock(return_value=True))
        monkeypatch.setattr(module, "RecordingService", self._service)
        self.services = []

    def _window(self, *args, **kwargs):
        self.window = self.hold(MainWindow(*args, **kwargs))
        return self.window

    def _service(self, *args):
        from src.Recorder.RecordingService import RecordingService

        service = RecordingService(*args)
        self.services.append(service)
        return service


@pytest.fixture
def world(monkeypatch, hold):
    arrangement = World(monkeypatch, hold)
    monkeypatch.setattr(module.sys, "argv", ["mastercut"])
    yield arrangement
    for service in arrangement.services:
        service.shutdown()


def test_start_wires_everything_runs_the_loop_and_cleans_up(world) -> None:
    assert module.main() == 5
    assert world.app.ran and world.instance.released
    assert world.detection.isHooked and world.audio._timer.isActive()
    (service,) = world.services
    assert service._maintenance.isActive()
    world.app.aboutToQuit.emit()
    assert not world.detection.isHooked and not world.audio._timer.isActive() and not service._maintenance.isActive()


def test_the_main_window_is_shown_and_follows_open_requests(world, monkeypatch) -> None:
    shown = []
    monkeypatch.setattr(MainWindow, "show", lambda self: shown.append(self))
    bring = Mock()
    monkeypatch.setattr(MainWindow, "bringToFront", bring)
    module.main()
    assert len(shown) == 1
    world.instance.openRequested.emit()
    bring.assert_called_once()
    world.instance.quitRequested.emit()
    world.app.quit.assert_called_once()


def test_the_hotkey_is_released_on_quit(world, monkeypatch) -> None:
    unregister = Mock()
    monkeypatch.setattr(module.Hotkey, "unregister", unregister)
    module.main()
    world.app.aboutToQuit.emit()
    unregister.assert_called_once()


def test_unsupported_platforms_still_open_the_window(world, monkeypatch) -> None:
    monkeypatch.setattr(module, "createDetection", lambda: None)
    monkeypatch.setattr(module, "createAudioDetection", lambda: None)
    monkeypatch.setattr(module, "createProvider", lambda: None)
    assert module.main() == 5 and world.services == []


def test_gui_flag_opens_the_app(world, monkeypatch) -> None:
    monkeypatch.setattr(module.sys, "argv", ["mastercut", "--gui"])
    assert module.main() == 5


def test_a_tray_shows_status_and_notifications(world, monkeypatch, hold) -> None:
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    messages, warnings = [], []
    monkeypatch.setattr(QSystemTrayIcon, "showMessage", lambda self, title, text, icon=None, *a: messages.append(text))
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text, *a: warnings.append(text))
    module.main()
    world.app.setQuitOnLastWindowClosed.assert_called_once_with(False)
    (service,) = world.services
    service.statusChanged.emit("Recording: Game")
    service.errorOccurred.emit("Disk full")
    from datetime import datetime, timezone

    from src.Media.ClipInfo import ClipInfo

    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    service.clipSaved.emit("/x.mkv", ClipInfo(id="A", name="ClipA", start=now, created=now, duration_s=1, game="G"))
    assert messages == ["Clip saved: ClipA"] and warnings == ["Disk full"]  # the window is visible, so the error is a dialog, not a tray message
    world.window.hide()
    service.errorOccurred.emit("Again")
    assert messages[-1] == "Again" and warnings == ["Disk full"]


def test_a_running_instance_can_be_left_alone(world, monkeypatch) -> None:
    world.instance._acquired = False
    monkeypatch.setattr(module.RunningConflict, "ask", lambda self: Choice.EXIT)
    assert module.main() == 0 and not world.app.ran and not world.instance.opened


def test_a_running_instance_can_be_asked_to_open(world, monkeypatch) -> None:
    world.instance._acquired = False
    monkeypatch.setattr(module.RunningConflict, "ask", lambda self: Choice.OPEN_EXIT)
    assert module.main() == 0 and world.instance.opened and not world.app.ran


def test_a_running_instance_can_be_replaced(world, monkeypatch) -> None:
    world.instance._acquired = False
    monkeypatch.setattr(module.RunningConflict, "ask", lambda self: Choice.KILL)
    assert module.main() == 5 and world.app.ran


def test_an_instance_that_cannot_be_stopped_is_reported(world, monkeypatch) -> None:
    world.instance._acquired, world.instance._killed = False, False
    monkeypatch.setattr(module.RunningConflict, "ask", lambda self: Choice.KILL)
    critical = Mock()
    monkeypatch.setattr(QMessageBox, "critical", critical)
    assert module.main() == 1 and critical.called and not world.app.ran


class _Loop(QObject):
    exitCode = 0

    def __init__(self, argv) -> None:
        super().__init__()
        self.quit = Mock()

    def exec(self) -> int:
        _Loop.script()
        return 0


def test_the_monitor_prints_focus_changes_and_unhooks(monkeypatch, capsys) -> None:
    detection = FakeDetection()
    game = WindowInfo(1, "Game window", "game", "game.exe", 5)
    detection.open_windows = [game]
    _Loop.script = lambda: (detection.focus(game), detection.focus(WindowInfo(2, "Other", "other")), detection.focus(None))
    monkeypatch.setattr(Monitor, "QCoreApplication", _Loop)
    monkeypatch.setattr(Monitor.signal, "signal", Mock())
    assert Monitor.monitor(lambda: detection, "class", ["game"]) == 0
    out = capsys.readouterr().out
    assert "Monitoring foreground windows" in out
    assert "Focus: 'Game window'  [game]  game.exe" in out
    assert "Entered target: game" in out and "Left target: game" in out
    assert detection.unhooks == 1 and detection.windows == [Window(match_type="class", pattern="game", name="game")]


def test_the_monitor_needs_a_supported_platform(monkeypatch) -> None:
    monkeypatch.setattr(Monitor, "QCoreApplication", _Loop)
    with pytest.raises(RuntimeError, match="Windows or an X11"):
        Monitor.monitor(lambda: None, "class", ["x"])
