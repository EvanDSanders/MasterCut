"""Qt video preview with independent playback volume."""
import os
import sys

from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QVBoxLayout, QWidget


class VideoPlayer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.video = QVideoWidget()
        self.video.setMinimumSize(160, 90)
        layout.addWidget(self.video)
        # PulseAudio also serves PipeWire desktops via pipewire-pulse. Respect user overrides.
        if sys.platform.startswith("linux"):
            os.environ.setdefault("QT_AUDIO_BACKEND", "pulseaudio")
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
