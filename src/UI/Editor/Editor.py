"""Video editor panel."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QWidget

from src.Media.Audio import AudioStreamData, decodeAudioStream
from src.Media.Export import FORMATS, ExportTrack, exportClip
from src.Media.Probe import MediaInfo, probe
from src.UI.Editor.AudioMixer import AudioMixer
from src.UI.Templates.Editor import Ui_Editor

VIDEO_FILTER: str = "Video files (*.mp4 *.mkv *.mov *.webm *.avi *.gif);;All files (*)"
"""File dialog filter for Import."""

PLAY_VIDEO: int = 0
PLAY_CLIP: int = 1
LOOP_CLIP: int = 2
PLAYBACK_MODES: list[str] = ["Play Video", "Play Clip", "Loop Clip"]
"""``PlayBackMode`` items: whole video, clip once, clip looping."""


class AudioLoader(QThread):
    """Decodes every audio stream of a file in the background."""

    streamLoaded = Signal(object)
    """One decoded ``AudioStreamData``."""

    failed = Signal(str)
    """Decoding failed; the message."""

    def __init__(self, path: str, names: list[str], parent: Optional[QWidget] = None) -> None:
        """Create the loader.

        Args:
            path: Media file path.
            names: Stream titles, one per audio stream.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._path: str = path
        self._names: list[str] = names
        self._cancelled: bool = False

    def cancel(self) -> None:
        """Ask the thread to stop at the next packet."""
        self._cancelled = True

    def run(self) -> None:
        """Decode each stream and emit it."""
        try:
            for index, name in enumerate(self._names):
                data = decodeAudioStream(self._path, index, name, lambda: self._cancelled)
                if data is None:
                    return
                self.streamLoaded.emit(data)
        except Exception as error:  # noqa: BLE001 - reported to the user
            self.failed.emit(str(error))


class ExportWorker(QThread):
    """Runs ``exportClip`` off the UI thread."""

    succeeded = Signal(str)
    """Export finished; the output path."""

    failed = Signal(str)
    """Export failed; the message."""

    def __init__(
        self, source: str, dest: str, startMs: int, endMs: int, tracks: list[ExportTrack], parent: Optional[QWidget] = None
    ) -> None:
        """Create the worker.

        Args:
            source: Input media path.
            dest: Output path.
            startMs: Clip start in ms.
            endMs: Clip end in ms.
            tracks: Audio tracks to write.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._args = (source, dest, startMs, endMs, tracks)

    def run(self) -> None:
        """Export and report the result."""
        try:
            exportClip(*self._args)
            self.succeeded.emit(self._args[1])
        except Exception as error:  # noqa: BLE001 - reported to the user
            self.failed.emit(str(error))


class Editor(QWidget, Ui_Editor):
    """Editor panel built from the Designer template.

    Import loads one file into the player, tracks and mixer. Export asks for a
    destination, adds the format's extension if missing, and writes the region
    between the start and end tabs with the unmuted audio tracks.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the panel.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self._source: Optional[str] = None
        self._info: Optional[MediaInfo] = None
        self._loader: Optional[AudioLoader] = None
        self._exporter: Optional[ExportWorker] = None
        self._lastDir: str = str(Path.home())
        self._mixer = AudioMixer(self)

        self.PlayBackMode.addItems(PLAYBACK_MODES)
        self.Export.setEnabled(False)
        self.Save.setEnabled(False)
        self.SaveNew.setEnabled(False)
        self.VideoTrack.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

        self.Import.clicked.connect(self.importClip)
        self.Export.clicked.connect(self.exportCurrent)
        self.PlayBackMode.currentIndexChanged.connect(self._onModeChanged)
        self.Player.positionChanged.connect(self._onPlayerPosition)
        self.Player.playingChanged.connect(self._onPlayingChanged)
        self.VideoTrack.seekRequested.connect(self._onSeekRequested)
        self.VideoTrack.startChanged.connect(self._onRegionChanged)
        self.VideoTrack.endChanged.connect(self._onRegionChanged)
        QApplication.instance().aboutToQuit.connect(self._stopLoader)
        shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.togglePlay)

    @property
    def playbackMode(self) -> int:
        """Current ``PlayBackMode`` index."""
        return self.PlayBackMode.currentIndex()

    def importClip(self) -> None:
        """Ask the user for one video file and load it."""
        path, _ = QFileDialog.getOpenFileName(self, "Import clip", self._lastDir, VIDEO_FILTER)
        if path:
            self.loadFile(path)

    def loadFile(self, path: str) -> bool:
        """Load a video into the editor.

        Args:
            path: Video file path.

        Returns:
            True if it was loaded.
        """
        try:
            info: MediaInfo = probe(path)
        except Exception as error:  # noqa: BLE001 - shown to the user
            QMessageBox.warning(self, "Import failed", f"Could not open the file:\n{error}")
            return False
        self._stopLoader()
        self.Player.pause()
        self._source = path
        self._info = info
        self._lastDir = str(Path(path).parent)
        self.Name.setText(Path(path).stem)
        self._syncFormat(Path(path).suffix)
        self.Player.load(path)
        self.VideoTrack.setDuration(info.durationMs)
        self.AudioTracks.setStreams(info.audioNames, info.durationMs)
        self._mixer.setTracks(self.AudioTracks.tracks())
        self._mixer.pause()
        self._onModeChanged()
        self.Export.setEnabled(True)
        if info.audioNames:
            self._loader = AudioLoader(path, info.audioNames, self)
            self._loader.streamLoaded.connect(self.AudioTracks.setStreamData)
            self._loader.failed.connect(lambda message: QMessageBox.warning(self, "Audio failed", message))
            self._loader.start()
        return True

    def _stopLoader(self) -> None:
        """Cancel and wait for a running audio loader."""
        if self._loader is not None:
            self._loader.cancel()
            self._loader.wait()
            self._loader = None

    def _syncFormat(self, suffix: str) -> None:
        """Select the format combo item matching an extension, if it has one.

        Args:
            suffix: Extension with dot, any case.
        """
        index: int = self.comboBox.findText(suffix.lstrip(".").upper())
        if index >= 0:
            self.comboBox.setCurrentIndex(index)

    def _comboSuffix(self) -> str:
        """Extension of the format combo's current item, with dot."""
        return "." + self.comboBox.currentText().lower()

    def exportCurrent(self) -> None:
        """Ask for a destination and export the selected region."""
        if self._source is None or self._info is None or self._exporter is not None:
            return
        filters: dict[str, str] = {f"{ext[1:].upper()} (*{ext})": ext for ext in FORMATS}
        selected: str = next(label for label, ext in filters.items() if ext == self._comboSuffix())
        name: str = self.Name.text().strip() or "Clip"
        default: str = str(Path(self._lastDir) / (name if Path(name).suffix.lower() in FORMATS else name + self._comboSuffix()))
        path, chosen = QFileDialog.getSaveFileName(self, "Export clip", default, ";;".join(filters), selected)
        if not path:
            return
        suffix: str = Path(path).suffix.lower()
        if suffix not in FORMATS:
            path += filters.get(chosen, self._comboSuffix())
            suffix = Path(path).suffix.lower()
        self._syncFormat(suffix)
        self._lastDir = str(Path(path).parent)
        self.Name.setText(Path(path).stem)

        tracks: list[ExportTrack] = [
            ExportTrack(t.data, t.snapshot(), t.displayName)
            for t in self.AudioTracks.tracks()
            if t.data is not None and not t.muted
        ]
        self.Export.setEnabled(False)
        self._exporter = ExportWorker(self._source, path, self.VideoTrack.start, self.VideoTrack.end, tracks, self)
        self._exporter.succeeded.connect(self._onExported)
        self._exporter.failed.connect(self._onExportFailed)
        self._exporter.finished.connect(self._onExportFinished)
        self._exporter.start()

    def _onExported(self, path: str) -> None:
        """Tell the user an export finished.

        Args:
            path: Output path.
        """
        QMessageBox.information(self, "Export complete", f"Saved:\n{path}")

    def _onExportFailed(self, message: str) -> None:
        """Tell the user an export failed.

        Args:
            message: Error text.
        """
        QMessageBox.warning(self, "Export failed", message)

    def _onExportFinished(self) -> None:
        """Release the worker and re-enable Export."""
        if self._exporter is not None:
            self._exporter.deleteLater()
            self._exporter = None
        self.Export.setEnabled(self._source is not None)

    def togglePlay(self) -> None:
        """Play or pause. In clip modes, playing from outside the clip jumps to its start."""
        if self._source is None:
            return
        if not self.Player.isPlaying and self.playbackMode != PLAY_VIDEO:
            pos: int = self.Player.position
            if pos < self.VideoTrack.start or pos >= self.VideoTrack.end:
                self.Player.seek(self.VideoTrack.start)
        self.Player.toggle()

    def _onModeChanged(self, _index: int = 0) -> None:
        """Apply the playback mode to the track's playhead clamping."""
        self.VideoTrack.setClampPlayhead(self.playbackMode != PLAY_VIDEO)

    def _onRegionChanged(self, _ms: int) -> None:
        """Pass the new start/end to the audio tracks."""
        self.AudioTracks.setRegion(self.VideoTrack.start, self.VideoTrack.end)

    def _onSeekRequested(self, ms: int) -> None:
        """Move the player and mixer to a position chosen on the track.

        Args:
            ms: Position in ms.
        """
        self.Player.seek(ms)
        self.AudioTracks.setPosition(ms)
        self._mixer.sync(ms, force=True)

    def _onPlayingChanged(self, playing: bool) -> None:
        """Start or pause the mixer with the video.

        Args:
            playing: True if the video is now playing.
        """
        if playing:
            self._mixer.play(self.Player.position)
        else:
            self._mixer.pause()

    def _onPlayerPosition(self, ms: int) -> None:
        """Follow playback: move the playheads and apply clip end behavior.

        Args:
            ms: Player position in ms.
        """
        self.VideoTrack.setPosition(ms)
        self.AudioTracks.setPosition(ms)
        if not self.Player.isPlaying:
            return
        self._mixer.sync(ms)
        if self.playbackMode != PLAY_VIDEO and ms >= self.VideoTrack.end:
            if self.playbackMode == LOOP_CLIP:
                self._onSeekRequested(self.VideoTrack.start)
                self.Player.play()
            else:
                self.Player.pause()
                self._onSeekRequested(self.VideoTrack.end)
