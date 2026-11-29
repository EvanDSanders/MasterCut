"""MasterCut entry point. Run from the repo root with ``python -m src.MasterCut``."""

import signal
import sys
from typing import Optional

from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from src.BackgroundDetection.AudioDetection import AudioDetection
from src.BackgroundDetection.Detection import Detection
from src.Configuration.Config import ReadWrite
from src.UI.Common.Theme import loadIcon, loadStyleSheet
from src.SingleInstance import SingleInstance
from src.Recorder.RecordingService import RecordingService
from src.Recorder.WindowProvider import WindowProvider
from src.System.Hotkey import Hotkey
from src.UI.MainWindow import MainWindow
from src.UI.RunningConflict import Choice, RunningConflict
from src.UI.SystemTray import SystemTray


def createDetection() -> Optional[Detection]:
    """Create the window detector for this platform.

    Returns:
        The platform detector, or None if the platform is not supported yet.
    """
    if sys.platform.startswith("linux"):
        from src.Platforms.LinuxX11.Detection import X11Detection

        return X11Detection()
    return None


def createAudioDetection() -> Optional[AudioDetection]:
    """Create the audio detector for this platform.

    Returns:
        The platform detector, or None if the platform is not supported yet.
    """
    if sys.platform.startswith("linux"):
        from src.Platforms.LinuxX11.AudioDetection import PulseAudioDetection

        return PulseAudioDetection()
    return None


def createProvider() -> Optional[WindowProvider]:
    """Create the capture source factory for this platform.

    Returns:
        The platform provider, or None if the platform is not supported yet.
    """
    if sys.platform.startswith("linux"):
        from src.Platforms.LinuxX11.WindowProvider import X11WindowProvider

        return X11WindowProvider()
    return None


def main() -> int:
    """Load the config, build the window and run the Qt event loop.

    Returns:
        The process exit code.
    """
    app: QApplication = QApplication(sys.argv)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    app.setApplicationName("MasterCut")
    app.setDesktopFileName("MasterCut")
    app.setWindowIcon(loadIcon())
    app.setStyleSheet(loadStyleSheet())
    instance: SingleInstance = SingleInstance()
    if not instance.acquire():
        choice: Choice = RunningConflict().ask()
        if choice == Choice.OPEN_EXIT:
            instance.openOther()
            return 0
        if choice == Choice.EXIT:
            return 0
        if not instance.killOther():
            QMessageBox.critical(None, "MasterCut", "Could not stop the other instance.")
            return 1
    app.aboutToQuit.connect(instance.release)
    ReadWrite.load()
    detection: Optional[Detection] = createDetection()
    provider: Optional[WindowProvider] = createProvider()
    audio: Optional[AudioDetection] = createAudioDetection()
    service: Optional[RecordingService] = RecordingService(detection, provider, audio) if provider is not None else None
    hotkey: Hotkey = Hotkey()
    app.aboutToQuit.connect(hotkey.unregister)
    window: MainWindow = MainWindow(detection, service, audio, hotkey)
    instance.openRequested.connect(window.bringToFront)
    if detection is not None:
        detection.start()
    tray: Optional[SystemTray] = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        app.setQuitOnLastWindowClosed(False)
        tray = SystemTray(window, window.QuickActions, loadIcon(), skip=(window.ToTray,))
        tray.show()
        if service is not None:
            service.statusChanged.connect(tray.setStatus)
            service.recordingChanged.connect(tray.setRecording)
            service.clipSaved.connect(
                lambda _path, info: tray.showMessage("MasterCut", f"Clip saved: {info.name}", QSystemTrayIcon.MessageIcon.Information)
            )
            service.errorOccurred.connect(
                lambda message: tray.showMessage("MasterCut", message, QSystemTrayIcon.MessageIcon.Warning) if not window.isVisible() else None
            )
            tray.setStatus(service.status)
    if audio is not None:
        audio.start()
        app.aboutToQuit.connect(audio.stop)
    if service is not None:
        service.start()
        app.aboutToQuit.connect(service.shutdown)
    if detection is not None:
        app.aboutToQuit.connect(detection.stop)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
