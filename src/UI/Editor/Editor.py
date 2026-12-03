"""Video editor panel."""

import os
import secrets
import string
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QWidget

from src.Media.Audio import AudioStreamData, decodeAudioStream
from src.Configuration.Config import Config
from src.Media.ClipInfo import AudioTrackInfo, ClipInfo, TimeSpan, metadataTags, newClipId, readInfo
from src.Media.Export import FORMATS, ExportTrack, exportClip
from src.Media.Probe import MediaInfo, probe
from src.Recorder.Clipper import safeName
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

    def __init__(
        self, path: str, names: list[str], skip: frozenset[int] = frozenset(), parent: Optional[QWidget] = None
    ) -> None:
        """Create the loader.

        Args:
            path: Media file path.
            names: Stream titles, one per audio stream.
            skip: Stream indexes not to decode (tracks that never had audio).
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._path: str = path
        self._names: list[str] = names
        self._skip: frozenset[int] = skip
        self._cancelled: bool = False

    def cancel(self) -> None:
        """Ask the thread to stop at the next packet."""
        self._cancelled = True

    def run(self) -> None:
        """Decode each stream and emit it."""
        try:
            for index, name in enumerate(self._names):
                if index in self._skip:
                    continue
                data = decodeAudioStream(self._path, index, name, lambda: self._cancelled)
                if data is None:
                    return
                self.streamLoaded.emit(data)
        except Exception as error:  # noqa: BLE001 - reported to the user
            self.failed.emit(str(error))


class ExportWorker(QThread):
    """Runs ``exportClip`` off the UI thread.

    With ``final`` the clip is written to ``dest`` first and then renamed over
    ``final``, so a failed save never damages the file it would replace.
    """

    succeeded = Signal(str)
    """Export finished; the output path."""

    failed = Signal(str)
    """Export failed; the message."""

    def __init__(
        self,
        source: str,
        dest: str,
        startMs: int,
        endMs: int,
        tracks: list[ExportTrack],
        metadata: Optional[dict[str, str]] = None,
        final: Optional[str] = None,
        parent: Optional[QWidget] = None,
        mixAudio: bool = False,
    ) -> None:
        """Create the worker.

        Args:
            source: Input media path.
            dest: Output path (a temporary file when ``final`` is given).
            startMs: Clip start in ms.
            endMs: Clip end in ms.
            tracks: Audio tracks to write.
            metadata: Container tags to write.
            final: If given, ``dest`` is renamed to this path after a successful export.
            parent: Optional Qt parent.
            mixAudio: True to combine tracks into one stream matching preview playback.
        """
        super().__init__(parent)
        self._args = (source, dest, startMs, endMs, tracks)
        self._metadata: Optional[dict[str, str]] = metadata
        self._final: Optional[str] = final
        self._mixAudio: bool = mixAudio

    def run(self) -> None:
        """Export and report the result."""
        dest: str = self._args[1]
        try:
            exportClip(*self._args, metadata=self._metadata, mixAudio=self._mixAudio)
            if self._final is not None:
                os.replace(dest, self._final)
            self.succeeded.emit(self._final or dest)
        except Exception as error:  # noqa: BLE001 - reported to the user
            if self._final is not None:
                Path(dest).unlink(missing_ok=True)
            self.failed.emit(str(error))


class Editor(QWidget, Ui_Editor):
    """Editor panel built from the Designer template.

    Import loads one file into the player, tracks and mixer. Export asks for a
    destination, adds the format's extension if missing, and writes the region
    between the start and end tabs with the unmuted audio tracks mixed together.

    Save replaces the loaded clip (only clips inside the ``Clips`` folder) with that
    region, keeping separate tracks for editing. Save New writes a mix to ``Clips/Exports/Clip_<name>_<ID>``. Both store
    updated clip information in the file.

    Signals:
        clipWritten(str): A file was saved or exported; its path.
    """

    imported = Signal(str)
    clipWritten = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the panel.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self._source: Optional[str] = None
        self._info: Optional[MediaInfo] = None
        self._clipInfo: Optional[ClipInfo] = None
        self._loader: Optional[AudioLoader] = None
        self._exporter: Optional[ExportWorker] = None
        self._reloadAfter: bool = False
        self._lastDir: str = str(Path.home())
        self._mixer = AudioMixer(self)

        self.PlayBackMode.addItems(PLAYBACK_MODES)
        self._updateButtons()
        self.VideoTrack.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

        self.Import.clicked.connect(self.importClip)
        self.Export.clicked.connect(self.exportCurrent)
        self.Save.clicked.connect(self.saveClip)
        self.SaveNew.clicked.connect(self.saveNew)
        self.PlayBackMode.currentIndexChanged.connect(self._onModeChanged)
        self.Player.positionChanged.connect(self._onPlayerPosition)
        self.Player.playingChanged.connect(self._onPlayingChanged)
        self.VideoTrack.seekRequested.connect(self._onSeekRequested)
        self.VideoTrack.startChanged.connect(self._onRegionChanged)
        self.VideoTrack.endChanged.connect(self._onRegionChanged)
        QApplication.instance().aboutToQuit.connect(self.shutdown)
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
        if path and self.loadFile(path):
            self.imported.emit(path)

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
        self._clipInfo = readInfo(Path(path))
        if self._clipInfo is not None:
            self.Name.setText(self._clipInfo.name)
        self.AudioTracks.setStreams(
            info.audioNames,
            info.durationMs,
            self._clipInfo.audio if self._clipInfo is not None else None,
            self._clipInfo.duration_s if self._clipInfo is not None else None,
        )
        self._mixer.setTracks(self.AudioTracks.visibleTracks())
        self._mixer.pause()
        self._onModeChanged()
        self._updateButtons()
        if info.audioNames:
            skip: frozenset[int] = frozenset(t.index for t in self.AudioTracks.tracks() if t.unused)
            self._loader = AudioLoader(path, info.audioNames, skip, self)
            self._loader.streamLoaded.connect(self._audioReady)
            self._loader.failed.connect(self._audioFailed)
            self._loader.start()
        return True

    def _audioReady(self, data):
        if self.sender() is self._loader:
            self.AudioTracks.setStreamData(data)
            self._updateButtons()

    def _audioFailed(self, message):
        if self.sender() is self._loader:
            QMessageBox.warning(self, "Audio failed", message)

    def shutdown(self):
        self._stopLoader()
        self.Player.clear()
        self._mixer.pause()
        if self._exporter is not None:
            self._exporter.wait()

    def _stopLoader(self) -> None:
        """Cancel and wait for a running audio loader."""
        if self._loader is not None:
            self._loader.cancel()
            self._loader.wait()
            self._loader.deleteLater()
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
        if Path(default).resolve() == Path(self._source).resolve():
            default = str(Path(default).with_stem(Path(default).stem + "-trim"))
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

        self._runExport(path, self._buildInfo(newClipId(self._clipsRoot()), self.Name.text().strip() or "Clip"))

    def saveClip(self) -> None:
        """Replace the loaded clip with the selected region and mix, after confirmation."""
        if self._source is None or self._exporter is not None or not self._isManaged():
            return
        answer = QMessageBox.question(
            self,
            "Save clip",
            "Replace this clip with the selected region and audio settings?\nThe original footage outside the region is lost.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        source: Path = Path(self._source)
        name: str = self.Name.text().strip() or (self._clipInfo.name if self._clipInfo else source.stem)
        temp: Path = source.with_name(source.stem + ".part" + source.suffix)
        clipId: str = self._clipInfo.id if self._clipInfo is not None else newClipId(self._clipsRoot())
        self.Player.clear()
        self._mixer.pause()
        self._runExport(str(temp), self._buildInfo(clipId, name), final=str(source), reload=True)

    def saveNew(self) -> None:
        """Write the selected region and mix to ``Clips/Exports/Clip_<name>_<ID>.<format>``."""
        if self._source is None or self._exporter is not None:
            return
        name: str = safeName(self.Name.text().strip() or "Clip")
        folder: Path = Config.getSettings().exportDir
        suffix: str = self._comboSuffix()
        target: Path = folder / self._exportName(name, suffix)
        while target.exists():
            target = folder / self._exportName(name, suffix)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            QMessageBox.warning(self, "Save failed", f"Could not create {folder}:\n{error}")
            return
        self._runExport(str(target), self._buildInfo(newClipId(self._clipsRoot()), target.stem))

    @staticmethod
    def _exportName(name: str, suffix: str) -> str:
        """Return an export file name ``Clip_<name>_<ID>.<format>`` with a random 3 character ID.

        Args:
            name: Sanitised clip name.
            suffix: Extension with dot.
        """
        tag: str = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(3))
        return f"Clip_{name}_{tag}{suffix}"

    def _clipsRoot(self) -> Path:
        """The ``Clips`` folder of the configured video location."""
        return Config.getSettings().storage_root / "Clips"

    def _isManaged(self) -> bool:
        """True if the loaded file lies inside the ``Clips`` folder, so Save may replace it."""
        if self._source is None:
            return False
        try:
            Path(self._source).resolve().relative_to(self._clipsRoot().resolve())
        except ValueError:
            return False
        return True

    def _updateButtons(self) -> None:
        """Enable Export, Save and Save New to match the loaded file and any running export."""
        ready = all(track.unused or track.data is not None for track in self.AudioTracks.tracks())
        idle: bool = self._source is not None and self._exporter is None and ready
        self.Export.setEnabled(idle)
        self.SaveNew.setEnabled(idle)
        self.Save.setEnabled(idle and self._isManaged())
        self.Save.setToolTip("" if self._isManaged() else "Only clips in the Clips folder can be replaced. Use Save New.")

    def _exportTracks(self) -> list[tuple[int, ExportTrack]]:
        """The audio tracks to write, as ``(stream index, track)``: shown, decoded and not muted."""
        return [
            (t.index, ExportTrack(t.data, t.snapshot(), t.displayName))
            for t in self.AudioTracks.visibleTracks()
            if t.data is not None and not t.muted
        ]

    def _buildInfo(self, clipId: str, name: str) -> ClipInfo:
        """Build the clip information for the region about to be written.

        Args:
            clipId: ID of the written clip.
            name: Name of the written clip.

        Returns:
            Information derived from the loaded clip's, or new information for a file without any.
        """
        keep: list[int] = [index for index, _track in self._exportTracks()]
        startMs, endMs = self.VideoTrack.start, self.VideoTrack.end
        if self._clipInfo is not None:
            return self._clipInfo.trimmed(startMs, endMs, keep, name, clipId)
        assert self._info is not None
        seconds: float = (endMs - startMs) / 1000
        now: datetime = datetime.now(timezone.utc)
        names: list[str] = self._info.audioNames
        return ClipInfo(
            id=clipId,
            name=name,
            start=now - timedelta(seconds=seconds),
            created=now,
            duration_s=seconds,
            game="Imported",
            audio=[
                AudioTrackInfo(name=names[i] or f"Track {i + 1}", connected=[TimeSpan(start_s=0, end_s=seconds)]) for i in keep
            ],
            width=self._info.width,
            height=self._info.height,
            fps=round(self._info.fps),
        )

    def _runExport(self, dest: str, info: ClipInfo, final: Optional[str] = None, reload: bool = False) -> None:
        """Start a background export of the selected region.

        Args:
            dest: Output path (a temporary file when ``final`` is given).
            info: Clip information to store in the output.
            final: Path to rename ``dest`` to after success.
            reload: Load the written file into the editor afterwards.
        """
        assert self._source is not None
        tracks: list[ExportTrack] = [track for _index, track in self._exportTracks()]
        mixAudio: bool = not reload
        if mixAudio:
            info = info.mixedAudio()
        if Path(dest).suffix.lower() == ".gif":
            info = info.model_copy(update={"audio": []})
        self._reloadAfter: bool = reload
        self._exporter = ExportWorker(
            self._source, dest, self.VideoTrack.start, self.VideoTrack.end, tracks, metadataTags(info), final, self,
            mixAudio=mixAudio,
        )
        self._updateButtons()
        self._exporter.succeeded.connect(self._onExported)
        self._exporter.failed.connect(self._onExportFailed)
        self._exporter.finished.connect(self._onExportFinished)
        self._exporter.start()

    def _onExported(self, path: str) -> None:
        """Tell the user an export finished.

        Args:
            path: Output path.
        """
        self.clipWritten.emit(path)
        if self._reloadAfter:
            self.loadFile(path)
        else:
            QMessageBox.information(self, "Export complete", f"Saved:\n{path}")

    def _onExportFailed(self, message: str) -> None:
        """Tell the user an export failed.

        Args:
            message: Error text.
        """
        if self._reloadAfter and self._source is not None:
            self.Player.load(self._source)
        QMessageBox.warning(self, "Export failed", message)

    def _onExportFinished(self) -> None:
        """Release the worker and re-enable Export."""
        if self._exporter is not None:
            self._exporter.deleteLater()
            self._exporter = None
        self._updateButtons()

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
