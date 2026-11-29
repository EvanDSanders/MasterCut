"""Run the established foreground-window check without arming the recorder."""
import signal
import sys
from PySide6.QtCore import QCoreApplication
from src.Configuration.DataTypes.Window import Window


def monitor(detectorFactory, mode, patterns):
    app = QCoreApplication(sys.argv[:1])
    detector = detectorFactory()
    if detector is None:
        raise RuntimeError("Window detection requires Windows or an X11 session.")
    detector.setWindows([Window(match_type=mode, pattern=p, name=p) for p in patterns])
    detector.focusChanged.connect(lambda w: print(f"Focus: {w.title!r}  [{w.wm_class}]  {w.executable}", flush=True) if w else None)
    detector.windowFocused.connect(lambda rule, _: print(f"Entered target: {rule.name}", flush=True))
    detector.windowUnfocused.connect(lambda rule: print(f"Left target: {rule.name}", flush=True))
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    try:
        detector.start()
        print("Monitoring foreground windows. Press Ctrl+C to quit.", flush=True)
        return app.exec()
    finally:
        detector.stop()
