"""Exercise the native capture backend with two visible test windows and save the evidence."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from src.BackgroundDetection.Detection import WindowInfo
from src.Configuration.Config.Profile import Profile
from src.Recorder.Inputs import capture_inputs
from src.Recorder.MediaTools import media_tool
from src.Recorder.Timeline import Timeline
from src.Storage.ClipRepository import ClipRepository


class Marker(QWidget):
    def __init__(self, title, color):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setGeometry(80, 80, 360, 240)
        self.color = QColor(color)
        self.step = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.timer.start(30)

    def advance(self):
        self.step += 4
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.color)
        painter.fillRect(self.step % self.width(), 0, 14, self.height(), self.color.darker(120))
        painter.end()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="folder for the test replay and logs")
    root = parser.parse_args().directory.resolve()
    root.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="window-check-", dir=root))
    print(f"Test files: {run}", flush=True)
    app = QApplication([])
    target, cover = Marker("MasterCut test source", "red"), Marker("MasterCut cover", "lime")
    target.show()
    app.processEvents()
    info = WindowInfo(int(target.winId()), target.windowTitle(), "", "", os.getpid())
    profile = Profile(cache_root=run/"buffer", media_root=run)
    repo = ClipRepository(run/"checks.sqlite3")
    timeline = Timeline(profile, repo)
    def frames(count):
        before = timeline.end
        deadline = time.monotonic() + 18
        while timeline.end < before + count:
            app.processEvents()
            timeline.service()
            buf = timeline.active.buffer
            if buf.process.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError(f"Native frames stopped. Inspect {buf.log}.")
            time.sleep(.01)
    try:
        source, options = capture_inputs(profile, info=info)
        timeline.start("MasterCut test source", source, **options)
        frames(20)
        cover.show()
        cover.raise_()
        cover.activateWindow()
        frames(20)
        target.color = QColor("blue")
        frames(35)
        output = timeline.save(0, timeline.end)
    except Exception:
        timeline.failed = True
        raise
    finally:
        saved = timeline.close()
        target.close()
        cover.close()
    if output not in saved:
        raise RuntimeError(f"Save failed: {saved}")
    pixels = subprocess.check_output([media_tool("ffmpeg"), "-v", "error", "-xerror", "-i", str(output),
                                      "-an", "-vf", "scale=1:1", "-pix_fmt", "rgb24", "-threads", "1",
                                      "-fps_mode", "passthrough", "-f", "rawvideo", "-"])
    colors = [tuple(pixels[i:i+3]) for i in range(0, len(pixels), 3)]
    red = [i for i,(r,g,b) in enumerate(colors) if r>g+55 and r>b+55]
    blue = [i for i,(r,g,b) in enumerate(colors) if b>r+55 and b>g+55]
    if (len(red)<25 or len(blue)<12 or max(red)>=min(blue) or len(red)+len(blue)!=len(colors)):
        raise RuntimeError(f"Unexpected or frozen frame in {output}. Inspect the red-to-blue transition.")
    print(f"PASS  {len(colors)} decoded frames. The covered window changed from red to blue.\n{output}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError) as exc:
        raise SystemExit(str(exc))
