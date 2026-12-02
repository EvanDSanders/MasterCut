"""Owns the recording state: starts and stops capture, follows the detected window, takes clips."""

from collections import Counter
import logging
import sys
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from src.BackgroundDetection.AudioDetection import AudioDetection
from src.BackgroundDetection.Detection import Detection, WindowInfo
from src.Configuration.Config import Config
from src.Configuration.DataTypes.AudioDevice import AudioDevice
from src.Configuration.DataTypes.RecordingSettings import RecordingSettings
from src.Configuration.DataTypes.Window import Window
from src.Media.Thumbnail import makeThumbnail, pickSource
from src.Media.ClipInfo import AppSpan, AudioTrackInfo, ClipInfo, SourceKind, TimeSpan, newClipId
from src.Recorder import Clipper
from src.Recorder.Buffer import Buffer, Chunk
from src.Recorder.Capture import CaptureThread
from src.Recorder.AudioFeeder import AudioSource
from src.Recorder.Encoder import canvasSize
from src.Recorder.WindowProvider import FrameSource, WindowProvider

log: logging.Logger = logging.getLogger(__name__)

MAINTENANCE_MS: int = 5000
"""Interval of buffer pruning, disk and memory checks."""

RETRY_MS: int = 5000
"""Wait before restarting capture after it failed."""

CLIP_POLL_MS: int = 250
"""How often a pending clip checks that the chunk holding its end has been finished."""

MIN_FREE_BYTES: int = 512 * 1024 * 1024
"""Lowest free disk space allowed while recording (or twice a clip, if larger)."""

GAME_AUDIO_NAME: str = "Game Audio"
"""Title of the first audio track: the sound of the recorded window's application."""

DESKTOP_GAME: str = "Desktop"
"""Folder and game name used for desktop and picked-window recordings."""

IDLE_TEXT: str = "Not Recording"

_RESTART_FIELDS: tuple[str, ...] = ("height", "fps", "bitrate_mbps", "chunk_s", "storage_root", "audio_timing")
"""Settings that need the encoder restarted when they change."""


class ClipJob(QThread):
    """Builds one clip off the UI thread.

    Signals:
        saved(str, object): The clip path and its ``ClipInfo``.
        failed(str): The error message.
    """

    saved = Signal(str, object)
    failed = Signal(str)

    def __init__(
        self, chunks: list[Chunk], info: ClipInfo, dest: Path, thumbnailHeight: int = 480, parent: Optional[QObject] = None
    ) -> None:
        """Create the job.

        Args:
            chunks: Chunks to join (already pinned by the caller).
            info: Metadata to store.
            dest: Output file.
            thumbnailHeight: Wanted thumbnail height; a shorter video is not scaled up.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._thumbnailHeight: int = thumbnailHeight
        self._chunks: list[Chunk] = chunks
        self._info: ClipInfo = info
        self._dest: Path = dest

    def run(self) -> None:
        """Assemble the clip and its thumbnail, then report."""
        try:
            self._addThumbnail()
            Clipper.assemble(self._chunks, self._info, self._dest)
            self.saved.emit(str(self._dest), self._info)
        except Exception as error:  # noqa: BLE001 - reported to the user
            self._dest.with_suffix(".jpg").unlink(missing_ok=True)
            self.failed.emit(str(error))


    def _addThumbnail(self) -> None:
        """Save the first frame of a non-blank chunk, the middle one if possible, next to the clip and record it in the info.

        A failure is logged and the clip is saved without a thumbnail.
        """
        thumb: Path = self._dest.with_suffix(".jpg")
        try:
            self._dest.parent.mkdir(parents=True, exist_ok=True)
            makeThumbnail(pickSource([chunk.path for chunk in self._chunks]), thumb, self._thumbnailHeight)
        except (RuntimeError, OSError) as error:
            log.warning("No thumbnail for %s: %s", self._dest.name, error)
            return
        self._info = self._info.model_copy(update={"thumbnail": thumb.name})


class RecordingService(QObject):
    """Starts capture for the window chosen by detection and turns the buffer into clips.

    Capture runs while the service is enabled and detection has a recorded window. Switching to another matched
    window swaps the source without breaking the chunk sequence. When no window is
    recorded, capture stops; chunks already written stay available for clips.

    Signals:
        statusChanged(str): Text for the UI, e.g. ``Recording: Game``.
        recordingChanged(bool): Capture started or stopped.
        clipSaved(str, object): A clip was written; its path and ``ClipInfo``.
        errorOccurred(str): Something failed; the message.
        manualChanged(bool): A manual (desktop or picked window) recording started or ended.
    """

    statusChanged = Signal(str)
    recordingChanged = Signal(bool)
    clipSaved = Signal(str, object)
    errorOccurred = Signal(str)
    manualChanged = Signal(bool)

    def __init__(
        self,
        detection: Optional[Detection],
        provider: WindowProvider,
        audio: Optional[AudioDetection] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        """Create the service (idle until ``start``).

        Args:
            detection: Source of the recorded window, or None for manual recording only.
            provider: Platform capture source factory.
            audio: Audio detection. The first track is the recorded window's own sound,
                then one track per enabled audio rule. None records no audio.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._detection: Optional[Detection] = detection
        self._provider: WindowProvider = provider
        self._audio: Optional[AudioDetection] = audio
        self._layout: list[str] = []
        self._audioLogs: dict[int, tuple[list[str], list[list[tuple[float, bool]]]]] = {}
        self._window: Optional[WindowInfo] = None
        self._capture: Optional[CaptureThread] = None
        self._jobs: list[ClipJob] = []
        self._pins = Counter()
        self._timeline: list[tuple[float, Optional[str]]] = []
        self._detected: list[tuple[float, tuple[str, ...]]] = []
        self._kind: SourceKind = "window"
        self._manual: bool = False
        self._manualSource: Optional[FrameSource] = None
        self._manualWindowId: Optional[int] = None
        self._lastGame: Optional[str] = None
        self._snapshot: RecordingSettings = Config.getSettings().model_copy()
        self._blocked: bool = False
        self._enabled: bool = False
        self._maintenance: QTimer = QTimer(self)
        self._maintenance.setInterval(MAINTENANCE_MS)
        self._maintenance.timeout.connect(self._maintain)
        self._retry: QTimer = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.setInterval(RETRY_MS)
        self._retry.timeout.connect(self._sync)
        self._status: str = IDLE_TEXT

    @property
    def isRecording(self) -> bool:
        """True while a capture thread is running."""
        return self._capture is not None and self._capture.isRunning()

    @property
    def provider(self) -> WindowProvider:
        """The platform capture source factory."""
        return self._provider

    @property
    def enabled(self) -> bool:
        """True while automatic recording of detected windows is armed."""
        return self._enabled

    def setEnabled(self, enabled: bool) -> None:
        """Arm or disarm automatic recording of the detected window.

        Disarming stops an automatic recording; a manual one and clips from the
        existing buffer are unaffected. It starts disarmed.

        Args:
            enabled: True to follow detection.
        """
        if enabled == self._enabled:
            return
        self._enabled = enabled
        if enabled:
            self._blocked = False
            self._sync()
        elif not self._manual:
            self._stopCapture()

    @property
    def status(self) -> str:
        """The current status text."""
        return self._status

    @property
    def buffer(self) -> Buffer:
        """A view of the buffer folder with the current settings."""
        settings: RecordingSettings = Config.getSettings()
        return Buffer(settings.bufferDir, settings.chunk_s, settings.history_s, self._pins)

    def start(self) -> None:
        """Begin following detection and maintaining the buffer."""
        self.buffer.ensure()
        self._maintenance.start()
        if self._detection is not None:
            self._detection.targetChanged.connect(self._onTargetChanged)
            self._detection.matchesChanged.connect(self._onMatchesChanged)
            self._onMatchesChanged()
        if self._audio is not None:
            self._audio.refreshed.connect(self._pushAudio)
        self._sync()

    def shutdown(self) -> None:
        """Stop capture, wait for running clip jobs and stop timers."""
        self._maintenance.stop()
        self._retry.stop()
        self._stopCapture()
        for job in list(self._jobs):
            job.wait()

    def applySettings(self) -> None:
        """Restart capture if a setting the encoder depends on changed."""
        settings: RecordingSettings = Config.getSettings()
        changed: bool = any(getattr(settings, f) != getattr(self._snapshot, f) for f in _RESTART_FIELDS)
        self._snapshot = settings.model_copy()
        if self._audio is not None:
            self._audio.setInterval(settings.audio_check_s)
        if changed and self.isRecording:
            self._restart()

    def applyAudioLayout(self) -> None:
        """Restart capture if the track list changed (a rule was added, removed, enabled, disabled or renamed).

        Editing only a rule's match string never restarts: it just changes what its track records.
        """
        if self.isRecording and self._audioNames() != self._layout:
            self._restart()
        else:
            self._pushAudio()

    def _restart(self) -> None:
        """Stop capture and start it again with the current settings, in automatic or manual mode."""
        source: Optional[FrameSource] = self._manualSource
        self._stopCapture()
        if self._manual and source is not None:
            self._startCapture(source)
        else:
            self._sync()

    def _audioNames(self) -> list[str]:
        """Return the track names for a recording: game audio first, then one per enabled rule, or none without audio detection."""
        if self._audio is None:
            return []
        return [GAME_AUDIO_NAME] + [r.name for r in Config.getEnabledAudioDevices()]

    def _audioSources(self) -> list[Optional[AudioSource]]:
        """Return what each track should record now, parallel to the track names; None is silence."""
        if self._audio is None:
            return []
        sources: list[Optional[AudioSource]] = [self._gameSource()]
        for rule in Config.getEnabledAudioDevices():
            device = self._audio.deviceFor(rule)
            sources.append(self._audio.deviceSource(device) if device is not None else None)
        return sources

    def _gameSource(self) -> Optional[AudioSource]:
        """Return the source of the Game Audio track.

        For a window it is that application's own stream (silence while it has none).
        For a desktop recording it is the desktop playback mix, unless an enabled
        audio rule already records that device, in which case this track stays silent.
        """
        assert self._audio is not None
        if self._window is not None:
            stream = self._audio.streamFor(self._window)
            return self._audio.streamSource(stream) if stream is not None else None
        if self._kind != "desktop":
            return None
        desktop = self._audio.defaultOutput
        if desktop is None:
            return None
        for rule in Config.getEnabledAudioDevices():
            if self._audio.deviceFor(rule) == desktop:
                return None
        return self._audio.deviceSource(desktop)

    def _pushAudio(self) -> None:
        """Give the running capture the current audio sources."""
        if self._capture is not None and self.isRecording and self._audioNames() == self._layout:
            self._capture.setAudioSources(self._audioSources())

    def startManual(
        self,
        source: FrameSource,
        game: str = DESKTOP_GAME,
        kind: SourceKind = "desktop",
        window: Optional[WindowInfo] = None,
    ) -> None:
        """Record ``source`` until ``stopManual``, ignoring the detected window.

        Args:
            source: What to record.
            game: Name used for the clip folder and metadata.
            kind: ``desktop`` or ``window``.
            window: Window whose application sound fills the game audio track; None leaves it silent.
        """
        wasManual: bool = self._manual
        self._manual = True
        self._manualSource = source
        self._manualWindowId = window.id if window is not None and kind == "window" else None
        self._window = window
        self._kind = kind
        self._logGame(game)
        if self.isRecording:
            assert self._capture is not None
            self._capture.setSource(source)
        else:
            self._startCapture(source)
        self._setStatus(f"Recording: {source.label}")
        if not wasManual:
            self.manualChanged.emit(True)

    def stopManual(self) -> None:
        """End a manual recording and return to following the detected window."""
        if not self._manual:
            return
        self._manual = False
        self._manualSource = None
        self._manualWindowId = None
        self._stopCapture()
        self.manualChanged.emit(False)
        self._sync()

    @property
    def isManual(self) -> bool:
        """True during a manual (desktop or picked window) recording."""
        return self._manual

    def takeClip(self) -> None:
        """Save the last ``clip_duration_s`` seconds after waiting ``clip_delay_s``."""
        settings: RecordingSettings = Config.getSettings().model_copy()
        cut: float = time.time() + settings.clip_delay_s
        deadline: float = cut + settings.chunk_s + 2
        QTimer.singleShot(settings.clip_delay_s * 1000, lambda: self._finishClip(settings, cut, deadline))

    def _finishClip(self, settings: RecordingSettings, cut: float, deadline: float) -> None:
        """Wait until the chunk containing ``cut`` is finished, then build the clip.

        Args:
            settings: Settings captured when the clip was requested.
            cut: Time the footage should reach.
            deadline: Give up waiting and use what exists.
        """
        buffer: Buffer = Buffer(settings.bufferDir, settings.chunk_s, settings.history_s, self._pins)
        chunks: list[Chunk] = buffer.complete(self.isRecording)
        if self.isRecording and chunks and chunks[-1].end < cut and time.time() < deadline:
            QTimer.singleShot(CLIP_POLL_MS, lambda: self._finishClip(settings, cut, deadline))
            return
        selected: list[Chunk] = buffer.lastChunks(settings.clip_duration_s, self.isRecording)
        if not selected:
            self._fail("No footage in the buffer yet.")
            return
        info: ClipInfo = self._buildInfo(selected, settings)
        dest: Path = Clipper.clipPath(settings.appClipsDir, info.game, info)
        buffer.pin(selected)
        job: ClipJob = ClipJob(selected, info, dest, settings.thumbnail_height, self)

        def onFailed(message: str) -> None:
            self._jobDone(job, buffer, selected)
            self._fail(message)

        job.saved.connect(self.clipSaved)
        job.saved.connect(lambda *_: self._jobDone(job, buffer, selected))
        job.failed.connect(onFailed)
        self._jobs.append(job)
        job.start()

    def _jobDone(self, job: ClipJob, buffer: Buffer, chunks: list[Chunk]) -> None:
        """Release the chunks pinned for ``job``."""
        buffer.unpin(chunks)
        if job in self._jobs:
            self._jobs.remove(job)
        job.deleteLater()

    def _buildInfo(self, chunks: list[Chunk], settings: RecordingSettings) -> ClipInfo:
        """Create the metadata of a clip covering ``chunks``.

        Args:
            chunks: The chunks of the clip, oldest first.
            settings: Settings captured when the clip was requested.
        """
        begin: float = chunks[0].start
        end: float = chunks[-1].end
        spans: list[AppSpan] = self._spans(begin, end)
        game: str = spans[-1].game if spans else (self._lastGame or "Unknown")
        recorded: set[str] = {s.game for s in spans}
        others: list[str] = []
        for index, (when, names) in enumerate(self._detected):
            until: float = self._detected[index + 1][0] if index + 1 < len(self._detected) else end
            if until <= begin or when >= end:
                continue
            for name in names:
                if name not in recorded and name != game and name not in others:
                    others.append(name)
        clipId: str = newClipId(settings.appClipsDir)
        width, height = canvasSize(settings)
        return ClipInfo(
            id=clipId,
            name=f"Clip{clipId}",
            start=datetime.fromtimestamp(begin, timezone.utc),
            created=datetime.fromtimestamp(end, timezone.utc),
            duration_s=end - begin,
            game=game,
            spans=spans,
            other_detected=others,
            audio=self._audioInfo(chunks[0].session, begin, end),
            source=self._kind,
            width=width,
            height=height,
            fps=settings.fps,
            bitrate_mbps=settings.bitrate_mbps,
        )

    def _spans(self, begin: float, end: float) -> list[AppSpan]:
        """Return the recorded games between two times as clip-relative spans."""
        spans: list[AppSpan] = []
        for index, (when, game) in enumerate(self._timeline):
            until: float = self._timeline[index + 1][0] if index + 1 < len(self._timeline) else end
            lo, hi = max(when, begin), min(until, end)
            if game is None or hi <= lo:
                continue
            if spans and spans[-1].game == game and abs(spans[-1].end_s - (lo - begin)) < 0.01:
                spans[-1].end_s = hi - begin
            else:
                spans.append(AppSpan(game=game, start_s=lo - begin, end_s=hi - begin))
        return spans

    def _logGame(self, game: Optional[str]) -> None:
        """Append a change of recorded game to the timeline."""
        if self._timeline and self._timeline[-1][1] == game:
            return
        self._timeline.append((time.time(), game))
        if game is not None:
            self._lastGame = game
        horizon: float = time.time() - Config.getSettings().history_s - 600
        while len(self._timeline) > 1 and self._timeline[1][0] < horizon:
            del self._timeline[0]

    def _onMatchesChanged(self) -> None:
        """Log which games are detected, for the metadata of later clips."""
        if self._detection is None:
            return
        self._detected.append((time.time(), tuple(r.name for r in self._detection.matchedRules)))
        horizon: float = time.time() - Config.getSettings().history_s - 600
        while len(self._detected) > 1 and self._detected[1][0] < horizon:
            del self._detected[0]

    def _onTargetChanged(self, rule: Optional[Window], info: Optional[WindowInfo]) -> None:
        """Follow detection unless a manual recording is running."""
        if self._manual:
            return
        self._sync()

    def _sync(self) -> None:
        """Make capture match the detected window: start, swap its source or stop."""
        if self._manual or not self._enabled or self._detection is None or self._blocked:
            return
        rule: Optional[Window] = self._detection.recordedRule
        info: Optional[WindowInfo] = self._detection.recordedWindow
        if rule is None or info is None:
            self._window = None
            self._logGame(None)
            self._stopCapture()
            return
        self._kind = "window"
        self._window = info
        self._logGame(rule.name)
        source: FrameSource = self._provider.createWindowSource(info)
        if self.isRecording:
            assert self._capture is not None
            self._capture.setSource(source)
            self._pushAudio()
        else:
            self._startCapture(source)
        self._setStatus(f"Recording: {rule.name}")

    def _startCapture(self, source: FrameSource) -> None:
        """Start the capture thread with ``source``."""
        settings: RecordingSettings = Config.getSettings()
        self._snapshot = settings.model_copy()
        free: int = shutil.disk_usage(self._existingParent(settings.storage_root)).free
        if free < self._reserve(settings):
            source.close()
            self._fail("Not enough free disk space to record.")
            self._blocked = True
            return
        if self._audio is not None:
            self._audio.refresh()
        self._layout = self._audioNames()
        self._capture = CaptureThread(
            source, settings, self._layout, self._audioSources(), settings.bufferDir, self
        )
        session: int = self._capture.sessionMs
        self._audioLogs[session] = (list(self._layout), [[] for _ in self._layout])
        for old in sorted(self._audioLogs)[:-4]:
            del self._audioLogs[old]
        self._capture.audioState.connect(lambda slot, connected, when, s=session: self._onAudioState(s, slot, connected, when))
        self._capture.failed.connect(self._onCaptureFailed)
        self._capture.finished.connect(self._onCaptureFinished)
        self._capture.start()
        self.recordingChanged.emit(True)

    def _stopCapture(self) -> None:
        """Stop the capture thread and wait for the last chunk to be finished."""
        capture: Optional[CaptureThread] = self._capture
        if capture is None:
            return
        self._capture = None
        capture.stop()
        capture.wait()
        capture.deleteLater()
        self.recordingChanged.emit(False)
        self._setStatus(IDLE_TEXT)

    def _onAudioState(self, session: int, slot: int, connected: bool, when: float) -> None:
        """Log that a track's device joined or left.

        Args:
            session: The recording session the track belongs to.
            slot: Track index.
            connected: True if a device is now connected.
            when: Time of the change, seconds since the epoch.
        """
        entry = self._audioLogs.get(session)
        if entry is not None and 0 <= slot < len(entry[1]):
            entry[1][slot].append((when, connected))

    def _audioInfo(self, session: int, begin: float, end: float) -> list[AudioTrackInfo]:
        """Return the audio tracks of a clip with the spans each device was connected.

        Args:
            session: Recording session of the clip's chunks.
            begin: Clip start, seconds since the epoch.
            end: Clip end, seconds since the epoch.

        Returns:
            The tracks, or an empty list if that session's tracks are unknown.
        """
        entry = self._audioLogs.get(session)
        if entry is None:
            return []
        tracks: list[AudioTrackInfo] = []
        for name, events in zip(entry[0], entry[1]):
            connected: bool = False
            for when, state in events:
                if when <= begin:
                    connected = state
            spans: list[TimeSpan] = []
            opened: Optional[float] = begin if connected else None
            for when, state in events:
                if when <= begin or when >= end:
                    continue
                if state and opened is None:
                    opened = when
                elif not state and opened is not None:
                    spans.append(TimeSpan(start_s=opened - begin, end_s=when - begin))
                    opened = None
            if opened is not None:
                spans.append(TimeSpan(start_s=opened - begin, end_s=end - begin))
            tracks.append(AudioTrackInfo(name=name, connected=spans))
        return tracks

    def _onCaptureFailed(self, message: str) -> None:
        """Report a capture failure and schedule a restart."""
        log.error("Capture failed: %s", message)
        self._fail(f"Recording stopped: {message}")
        sender: Optional[QObject] = self.sender()
        if sender is self._capture:
            self._stopCapture()
            if not self._blocked:
                self._retry.start()

    def _onCaptureFinished(self) -> None:
        """Update the status if the thread ended without going through ``_stopCapture``."""
        if self._capture is not None and not self._capture.isRunning():
            self._stopCapture()

    def _maintain(self) -> None:
        """Prune the buffer and enforce disk and memory limits."""
        settings: RecordingSettings = Config.getSettings()
        self.buffer.prune()
        if not self.isRecording:
            return
        if self._manualWindowId is not None and all(w.id != self._manualWindowId for w in self._provider.listWindows()):
            self.stopManual()
            self._fail("The recorded window was closed, so recording stopped.")
            return
        free: int = shutil.disk_usage(self._existingParent(settings.storage_root)).free
        if free < self._reserve(settings):
            self._blocked = True
            self._stopCapture()
            self._fail("Recording stopped: disk space is low. Completed clips are kept.")
            return
        used: float = self._memoryMb()
        if used > settings.ram_limit_mb:
            self._blocked = True
            self._stopCapture()
            self._fail(f"Recording stopped: memory use {used:.0f} MB passed the {settings.ram_limit_mb} MB limit.")

    def unblock(self) -> None:
        """Allow recording again after a disk or memory stop, and retry."""
        self._blocked = False
        self._sync()

    @staticmethod
    def _existingParent(path: Path) -> Path:
        """Return ``path`` or its nearest existing parent."""
        while not path.exists() and path.parent != path:
            path = path.parent
        return path

    @staticmethod
    def _reserve(settings: RecordingSettings) -> int:
        """Return the free disk space that must remain: the larger of 512 MB or twice one clip."""
        clip: int = settings.bitrate_mbps * 1_000_000 // 8 * settings.clip_duration_s
        return max(MIN_FREE_BYTES, clip * 2)

    def _memoryMb(self) -> float:
        """Return proportional memory use of this process and the encoder, in MB (0 if unknown)."""
        if sys.platform == "win32":
            import psutil
            owner = psutil.Process()
            total = 0
            for process in [owner, *owner.children(recursive=True)]:
                try:
                    total += process.memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            return total / (1024 * 1024)
        pids: list[str] = ["self"]
        if self._capture is not None and self._capture.encoderPid:
            pids.append(str(self._capture.encoderPid))
        total: float = 0.0
        for pid in pids:
            try:
                for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
                    if line.startswith("Pss:"):
                        total += int(line.split()[1]) / 1024
            except (OSError, ValueError):
                continue
        return total

    def _setStatus(self, text: str) -> None:
        """Store and announce the status text."""
        if text != self._status:
            self._status = text
            self.statusChanged.emit(text)

    def _fail(self, message: str) -> None:
        """Log and announce an error."""
        log.error(message)
        self.errorOccurred.emit(message)
