"""Visible opt-in smoke test of the real HWND capture path on a Windows desktop."""
import os
import sys
import time
import numpy as np
from PySide6.QtWidgets import QApplication, QWidget

from src.BackgroundDetection.Detection import WindowInfo
from src.Platforms.Windows.WindowProvider import WindowSource


def check():
    app = QApplication(sys.argv[:1])
    target, cover = QWidget(), QWidget()
    for widget, title, color in ((target, "MasterCut capture test", "red"), (cover, "MasterCut cover test", "lime")):
        widget.setWindowTitle(title)
        widget.setGeometry(200, 200, 320, 220)
        widget.setStyleSheet(f"background: {color}")
    target.show()
    app.processEvents()
    source = WindowSource(WindowInfo(int(target.winId()), target.windowTitle(), pid=os.getpid()))

    def waitFor(channel):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            app.processEvents()
            frame = source.grab()
            if frame is not None:
                pixels = np.frombuffer(frame.data, dtype=np.uint8).reshape(frame.height, frame.width, 4)
                center = pixels[frame.height // 2, frame.width // 2, :3].astype(int)
                if center[1] > max(center[0], center[2]) + 80:
                    raise RuntimeError("The green covering window appeared in the target capture.")
                if center[channel] > max(np.delete(center, channel)) + 80:
                    return
            time.sleep(.025)
        raise RuntimeError("Timed out waiting for the target window to redraw.")

    try:
        source.open()
        waitFor(2)
        cover.show()
        cover.raise_()
        app.processEvents()
        target.setStyleSheet("background: blue")
        target.update()
        waitFor(0)
        print("PASS: Windows Graphics Capture saw the target redraw from red to blue under the green cover.")
        return 0
    except (RuntimeError, OSError) as exc:
        print(f"Capture check failed: {exc}", file=sys.stderr)
        return 1
    finally:
        source.close()
        cover.close()
        target.close()
