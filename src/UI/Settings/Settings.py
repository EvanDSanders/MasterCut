import shutil
import sys
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSpinBox, QWidget)

from src.Configuration.Config import Config, ReadWrite
from src.Configuration.Config.Profile import Profile
from src.UI.Templates.Settings import Ui_Settings


class Settings(QWidget, Ui_Settings):
    configLoaded = Signal()
    applyRequested = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.form = QFormLayout(self.widget)
        self.history = QSpinBox()
        self.history.setRange(1, 120)
        self.history.setSuffix(" min")
        self.form.addRow("History", self.history)
        self.memory = self.choice("Memory limit", [(f"{n} GB", n) for n in (1, 2, 4)])
        self.clip = self.choice("Shortcut saves", [(f"{n} seconds", n) for n in (15, 30, 60, 180)])
        self.size = self.choice("Video size", [("1280 × 720", 720), ("1920 × 1080", 1080)])
        self.rate = self.choice("Frame rate", [("30 fps", 30), ("60 fps", 60)])
        self.quality = self.choice("Video bitrate", [(f"{n} Mb/s", n) for n in (4, 8, 12)])
        self.shortcut = self.choice("Global shortcut", [(s, s) for s in ("Ctrl+Alt+S", "Ctrl+Alt+F9", "Ctrl+Alt+F10")])
        self.audio = self.choice("Playback audio", [("Off", "off"), ("Selected app only", "game"),
                                                     ("System mix (all apps)", "system")])
        self.mic = QLineEdit()
        self.mic.setPlaceholderText("Off · enter DirectShow device name" if sys.platform == "win32"
                                    else "Off · enter PulseAudio source name")
        self.form.addRow("Microphone", self.mic)
        self.media = self.folder("Saved clips folder")
        self.cache = self.folder("Buffer folder")
        self.estimate = QLabel()
        self.form.addRow("Disk estimate", self.estimate)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        self.form.addRow(self.msg)
        for control in (self.history, self.quality, self.audio, self.mic):
            if isinstance(control, QComboBox):
                control.currentIndexChanged.connect(self.update_estimate)
            elif isinstance(control, QSpinBox):
                control.valueChanged.connect(self.update_estimate)
            else:
                control.textChanged.connect(self.update_estimate)
        self.cache.textChanged.connect(self.update_estimate)
        self.Load.clicked.connect(self.load)
        self.Save.clicked.connect(self.save)
        self.refresh()

    def choice(self, label, options):
        box = QComboBox()
        for text, value in options:
            box.addItem(text, value)
        self.form.addRow(label, box)
        return box

    def folder(self, label):
        line = QLineEdit()
        row = QHBoxLayout()
        row.addWidget(line)
        button = QPushButton("Browse…")
        row.addWidget(button)
        def choose():
            value = QFileDialog.getExistingDirectory(self, label, line.text())
            if value:
                line.setText(value)
        button.clicked.connect(choose)
        self.form.addRow(label, row)
        return line

    def refresh(self):
        p = Config.CONFIG["profile"]
        self.history.setValue(p.history_minutes)
        for box, value in ((self.memory, p.memory_gb), (self.clip, p.clip_seconds), (self.size, p.height), (self.rate, p.fps),
                           (self.quality, p.mbps), (self.shortcut, p.hotkey), (self.audio, p.audio)):
            box.setCurrentIndex(box.findData(value))
        self.mic.setText(p.microphone)
        self.media.setText(str(p.media_root))
        self.cache.setText(str(p.cache_root))
        self.update_estimate()

    def update_estimate(self):
        tracks = int(self.audio.currentData() != "off") + bool(self.mic.text().strip())
        gb = (self.quality.currentData()*1e6/8 + tracks*48000*4)*self.history.value()*60/1e9
        path = Path(self.cache.text())
        text = f"About {gb:.1f} GB of history"
        try:
            existing = next(p for p in (path, *path.parents) if p.is_dir())
            text += f" · {shutil.disk_usage(existing).free/1e9:.1f} GB free"
        except (StopIteration, OSError):
            pass
        self.estimate.setText(text)

    def save(self):
        try:
            p = Profile(history_minutes=self.history.value(), clip_seconds=self.clip.currentData(),
                        height=self.size.currentData(), fps=self.rate.currentData(), mbps=self.quality.currentData(),
                        memory_gb=self.memory.currentData(),
                        audio=self.audio.currentData(), hotkey=self.shortcut.currentData(),
                        microphone=self.mic.text().strip(), media_root=self.media.text(), cache_root=self.cache.text())
        except ValueError as exc:
            self.msg.setText(str(exc))
            return
        self.applyRequested.emit(p)

    def load(self):
        previous = Config.CONFIG["profile"]
        if ReadWrite.load():
            loaded = Config.CONFIG["profile"]
            Config.CONFIG["profile"] = previous
            self.applyRequested.emit(loaded)
            self.refresh()
            self.configLoaded.emit()
        else:
            self.msg.setText("No saved settings could be loaded.")
