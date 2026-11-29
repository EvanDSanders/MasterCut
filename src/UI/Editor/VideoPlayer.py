"""Video playback widget built on QMediaPlayer."""

import os
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QVBoxLayout, QWidget


class VideoPlayer(QWidget):
    """Shows a video. Its own audio is muted because the editor mixes audio itself."""

    positionChanged = Signal(int)
    """Playback position in ms."""

    durationChanged = Signal(int)
    """Media length in ms."""

    playingChanged = Signal(bool)
    """True when playback starts, False when it pauses or stops."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the player.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        if sys.platform.startswith("linux") and "PIPEWIRE_REMOTE" not in os.environ:
            runtime = os.getenv("PIPEWIRE_RUNTIME_DIR") or os.getenv("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
            if not (Path(runtime) / "pipewire-0").is_socket():
                os.environ.setdefault("QT_AUDIO_BACKEND", "pulseaudio")
        self._video = QVideoWidget(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._video)
        self._audio = QAudioOutput(self)
        self._audio.setMuted(True)
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._audio)
        self._player.setVideoOutput(self._video)
        self._player.positionChanged.connect(lambda ms: self.positionChanged.emit(int(ms)))
        self._player.durationChanged.connect(lambda ms: self.durationChanged.emit(int(ms)))
        self._player.playbackStateChanged.connect(self._onState)

    @property
    def isPlaying(self) -> bool:
        """Whether the video is playing."""
        return self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    @property
    def position(self) -> int:
        """Playback position in ms."""
        return int(self._player.position())

    def load(self, path: str) -> None:
        """Load a video and show its first frame.

        Args:
            path: Video file path.
        """
        self._player.setSource(QUrl.fromLocalFile(path))
        self._player.pause()

    def clear(self) -> None:
        """Unload the current video."""
        self._player.stop()
        self._player.setSource(QUrl())

    def play(self) -> None:
        """Start playback."""
        self._player.play()

    def pause(self) -> None:
        """Pause playback."""
        self._player.pause()

    def toggle(self) -> None:
        """Play if paused, pause if playing."""
        if self.isPlaying:
            self.pause()
        else:
            self.play()

    def seek(self, position: int) -> None:
        """Jump to a position.

        Args:
            position: Position in ms.
        """
        self._player.setPosition(max(0, position))

    def _onState(self, state: QMediaPlayer.PlaybackState) -> None:
        """Translate player state to ``playingChanged``.

        Args:
            state: New playback state.
        """
        self.playingChanged.emit(state == QMediaPlayer.PlaybackState.PlayingState)
