"""MasterCut entry point. Run from the repo root with ``python -m src.MasterCut``."""

import os
import signal
import sys
from typing import Optional

from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from src.BackgroundDetection.AudioDetection import AudioDetection
from src.BackgroundDetection.Detection import Detection
from src.Configuration.Config import ReadWrite
from src.UI.Common.Theme import loadIcon, setRecordingTheme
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
    if sys.platform == "win32":
        from src.Platforms.Windows.Detection import WindowsDetection

        return WindowsDetection()
    if sys.platform.startswith("linux"):
        from src.Platforms.LinuxX11.Detection import X11Detection

        return X11Detection()
    return None


def createAudioDetection() -> Optional[AudioDetection]:
    """Create the audio detector for this platform.

    Returns:
        The platform detector, or None if the platform is not supported yet.
    """
    if sys.platform == "win32":
        from src.Platforms.Windows.AudioDetection import WindowsAudioDetection

        return WindowsAudioDetection()
    if sys.platform.startswith("linux"):
        from src.Platforms.LinuxX11.AudioDetection import PulseAudioDetection

        return PulseAudioDetection()
    return None


def createProvider() -> Optional[WindowProvider]:
    """Create the capture source factory for this platform.

    Returns:
        The platform provider, or None if the platform is not supported yet.
    """
    if sys.platform == "win32":
        from src.Platforms.Windows.WindowProvider import WindowsWindowProvider

        return WindowsWindowProvider()
    if sys.platform.startswith("linux"):
        from src.Platforms.LinuxX11.WindowProvider import X11WindowProvider

        return X11WindowProvider()
    return None


def main() -> int:
    """Load the config, build the window and run the Qt event loop.

    Returns:
        The process exit code.
    """
    if len(sys.argv) > 1:
        import argparse
        parser = argparse.ArgumentParser(description="Open MasterCut or test window detection.")
        parser.add_argument("--match", choices=("class", "substring", "glob", "regex"), default="glob")
        parser.add_argument("--target", action="append", help="monitor a window rule (repeatable)")
        parser.add_argument("--check-window", action="store_true", help="test native Windows capture with two visible test windows")
        parser.add_argument("--doctor", action="store_true", help="check installed media dependencies")
        parser.add_argument("--gui", action="store_true", help="open the desktop app")
        args = parser.parse_args()
        if args.check_window:
            if sys.platform != "win32":
                parser.error("--check-window requires a Windows desktop")
            from src.Platforms.Windows.CheckCapture import check
            return check()
        if args.doctor:
            import shutil
            import av
            absent = []
            for name, mode in (("libx264", "w"), ("aac", "w")):
                av.codec.Codec(name, mode)
            if sys.platform == "win32":
                from importlib import import_module
                for module in ("windows_capture", "soundcard", "winaudio", "mss", "psutil"):
                    try:
                        import_module(module)
                    except (OSError, ImportError) as exc:
                        absent.append(f"{module}: {exc}")
            ffmpeg = shutil.which("ffmpeg")
            print(f"PyAV {av.__version__} with H.264 and AAC. FFmpeg for saving clips: {ffmpeg or 'missing'}")
            if absent:
                print("\n".join(absent), file=sys.stderr)
            return int(not ffmpeg or bool(absent))
        if args.target:
            from src.Monitor import monitor
            return monitor(createDetection, args.match, args.target)
    app: QApplication = QApplication(sys.argv[:1])
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    app.setApplicationName("MasterCut")
    app.setDesktopFileName("MasterCut")
    app.setWindowIcon(loadIcon())
    setRecordingTheme(False)  # default tint for the conflict dialog; re-applied once the config is loaded
    instance: SingleInstance = SingleInstance()
    if not instance.acquire():
        choice: Choice = Choice.KILL if os.environ.pop("MASTERCUT_RELOAD", None) else RunningConflict().ask()
        if choice == Choice.OPEN_EXIT:
            instance.openOther()
            return 0
        if choice == Choice.EXIT:
            return 0
        if not instance.killOther():
            QMessageBox.critical(None, "MasterCut", "Could not stop the other instance.")
            return 1
    instance.quitRequested.connect(app.quit)
    ReadWrite.load()
    setRecordingTheme(False)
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
    try:
        return app.exec()
    finally:
        instance.release()


if __name__ == "__main__":
    sys.exit(main())
