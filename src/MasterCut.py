"""Start MasterCut's desktop app or run an existing terminal workflow."""
import sys


def createDetection():
    """Return the active platform's detector, or allow library-only use on other desktops."""
    from src.Platforms import create_detector
    try:
        return create_detector()
    except RuntimeError:
        return None


def desktop(smoke=False):
    import signal
    from PySide6.QtWidgets import QApplication
    from src.Configuration.Config import Config, ReadWrite
    from src.Configuration.Config.Profile import state_dir
    from src.Platforms.Session import instance_lock, SessionLock
    from src.Storage.ClipRepository import ClipRepository
    from src.UI.Common.Theme import loadStyleSheet
    from src.UI.Desktop import DesktopWindow

    app = QApplication(sys.argv[:1])
    app.setApplicationName("MasterCut")
    lock = instance_lock()
    detector = window = session = None
    try:
        ReadWrite.load()
        app.setStyleSheet(loadStyleSheet())
        library = ClipRepository(state_dir() / "clips.sqlite3")
        detector = createDetection()
        window = DesktopWindow(detector, library)
        app.setQuitOnLastWindowClosed(False)
        session = SessionLock(window)
        window.recover(Config.CONFIG["profile"])
        if detector:
            detector.start()
        signal.signal(signal.SIGINT, lambda *_: window.quit())
        window.show()
        if smoke:
            from PySide6.QtCore import QTimer
            QTimer.singleShot(300, window.quit)
        return app.exec()
    finally:
        if session:
            session.close()
        if detector:
            detector.stop()
        if window:
            window.shutdown()
        lock.unlock()


def main():
    args = sys.argv[1:]
    if args[:1] == ["--capture-worker"]:
        from src.Recorder.CaptureWorker import run_worker
        from src.Recorder.MediaTools import media_tool
        return run_worker([media_tool("ffmpeg"), *args[1:]])
    if not args or args == ["--gui"]:
        return desktop()
    if args == ["--smoke-ui"]:
        return desktop(smoke=True)
    if args == ["--doctor"]:
        from src.Recorder.Diagnostics import doctor
        return doctor()
    from src.Monitor import main as monitor
    recording = any(a.split("=")[0] in ("--record", "--replay", "--obs-record") for a in args)
    lock = None
    if recording:
        from src.Platforms.Session import instance_lock
        lock = instance_lock()
    try:
        for i, arg in enumerate(args):
            flag, equals, inline = arg.partition("=")
            if flag not in ("--obs-record", "--record"):
                continue
            value = inline if equals else (args[i+1] if i+1 < len(args) else "")
            if flag == "--obs-record" or not value or value.startswith("-") or value.lower().endswith(".mkv"):
                from src.Recorder.ObsMonitor import main as obs
                return obs([*args[:i], "--record" + equals + inline, *args[i+1:]])
        return monitor()
    finally:
        if lock:
            lock.unlock()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError) as exc:
        sys.exit(str(exc))
