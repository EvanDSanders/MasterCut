"""MasterCut entry point. Run from the repo root with ``python -m src.MasterCut``."""

import signal
import sys
from typing import Optional

from PySide6.QtWidgets import QApplication

from src.BackgroundDetection.Detection import Detection
from src.Configuration.Config import ReadWrite
from src.UI.Common.Theme import loadStyleSheet
from src.UI.MainWindow import MainWindow


def createDetection() -> Optional[Detection]:
    """Create the window detector for this platform.

    Returns:
        The platform detector, or None if the platform is not supported yet.
    """
    if sys.platform.startswith("linux"):
        from src.Platforms.LinuxX11.Detection import X11Detection

        return X11Detection()
    return None


def main() -> int:
    """Load the config, build the window and run the Qt event loop.

    Returns:
        The process exit code.
    """
    app: QApplication = QApplication(sys.argv)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    app.setStyleSheet(loadStyleSheet())
    ReadWrite.load()
    detection: Optional[Detection] = createDetection()
    window: MainWindow = MainWindow(detection)
    if detection is not None:
        detection.start()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
