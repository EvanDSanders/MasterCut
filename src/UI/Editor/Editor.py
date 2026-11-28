from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Signal
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QFileDialog, QLabel, QWidget

from src.Configuration.Config import Config
from src.Media.Export import export_mp4, probe
from src.UI.Templates.Editor import Ui_Editor


class Editor(QWidget, Ui_Editor):
    imported = Signal(object, float)
    exported = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.path = None
        self.work = ThreadPoolExecutor(max_workers=1, thread_name_prefix="export")
        self.future = None
        self.player = self.widget_3.player
        self.track = self.widget_5
        self.audio = self.widget_6
        self.lineEdit.setReadOnly(True)
        self.lineEdit.setPlaceholderText("Select a clip")
        self.lineEdit.clear()
        self.pushButton_2.clicked.connect(self.choose)
        self.pushButton.setText("Export MP4")
        self.pushButton.clicked.connect(self.export)
        self.pushButton_3.setText("Mark in")
        self.pushButton_4.setText("Mark out")
        self.pushButton_3.clicked.connect(lambda: self.track.start.setValue(self.player.position()/1000))
        self.pushButton_4.clicked.connect(lambda: self.track.end.setValue(self.player.position()/1000))
        self.track.seek.sliderMoved.connect(self.player.setPosition)
        self.track.seek.valueChanged.connect(self._seek)
        self.track.play.clicked.connect(self.toggle)
        self.player.positionChanged.connect(self._position)
        self.player.playbackStateChanged.connect(lambda state: self.track.play.setText(
            "Pause" if state == QMediaPlayer.PlaybackState.PlayingState else "Play"))
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.verticalLayout.addWidget(self.message)
        self.player.errorOccurred.connect(lambda error, msg: self.message.setText(msg))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._result)
        self._enabled(False)

    def _enabled(self, ready):
        for widget in (self.pushButton, self.pushButton_3, self.pushButton_4, self.track, self.audio):
            widget.setEnabled(ready)

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import clip", "", "Video (*.mkv *.mp4)")
        if path:
            self.open_clip(path, imported=True)

    def open_clip(self, path, imported=False):
        try:
            info = probe(path)
        except Exception as exc:
            self.message.setText(str(exc))
            return
        self.player.stop()
        self.path = Path(path).resolve()
        self.lineEdit.setText(self.path.name)
        self.track.set_duration(info.duration)
        self.audio.set_tracks(info.audio)
        self.player.setSource(QUrl.fromLocalFile(str(self.path)))
        self._enabled(True)
        self.pushButton.setEnabled(self.future is None)
        self.message.setText("")
        if imported:
            self.imported.emit(self.path, info.duration)

    def _seek(self, value):
        if not self.track.seek.isSliderDown() and abs(self.player.position()-value) > 1:
            self.player.setPosition(value)

    def _position(self, pos):
        if not self.track.seek.isSliderDown():
            self.track.seek.blockSignals(True)
            self.track.seek.setValue(pos)
            self.track.seek.blockSignals(False)
        if self.player.isPlaying() and pos >= self.track.end.value()*1000:
            self.player.pause()

    def toggle(self):
        if self.player.isPlaying():
            self.player.pause()
        else:
            if not self.track.start.value() <= self.player.position()/1000 < self.track.end.value():
                self.player.setPosition(round(self.track.start.value()*1000))
            self.player.play()

    def export(self):
        if self.path is None or self.future:
            return
        folder = Config.CONFIG["profile"].media_root / "Clips/Exported"
        folder.mkdir(parents=True, exist_ok=True)
        target, _ = QFileDialog.getSaveFileName(self, "Export new MP4", str(folder/(self.path.stem+"-trim.mp4")),
                                               "MP4 (*.mp4)")
        if target:
            self.start_export(target)

    def start_export(self, target):
        self.pushButton.setEnabled(False)
        self.message.setText("Exporting…")
        self.future = self.work.submit(export_mp4, self.path, target, self.track.start.value(),
                                       self.track.end.value(), self.audio.selected())
        self.timer.start(100)

    def _result(self):
        if self.future and self.future.done():
            self.timer.stop()
            try:
                path = self.future.result()
                self.message.setText(f"Exported {path}")
                self.exported.emit(path)
            except Exception as exc:
                self.message.setText(str(exc))
            self.future = None
            self.pushButton.setEnabled(True)

    def shutdown(self):
        self.player.stop()
        self.work.shutdown(wait=True)
        self._result()
