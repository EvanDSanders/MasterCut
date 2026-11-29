"""Container holding one AudioTrack per audio stream of the loaded video."""

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from src.Media.Audio import AudioStreamData
from src.Media.ClipInfo import AudioTrackInfo
from src.UI.Editor.AudioTrack import AudioTrack


class AudioTracks(QWidget):
    """Vertical stack of ``AudioTrack`` widgets sharing one time axis."""

    changed = Signal()
    """Any track's volumes, breaks or mute changed."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the container.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._tracks: list[AudioTrack] = []
        self._duration: int = 0

    def tracks(self) -> list[AudioTrack]:
        """Every track in stream order, including hidden (unused) ones (the list index is the stream index)."""
        return list(self._tracks)

    def visibleTracks(self) -> list[AudioTrack]:
        """The tracks that are shown, played and exported: those that had audio at some point."""
        return [t for t in self._tracks if not t.unused]

    def _box(self) -> QVBoxLayout:
        """The layout, created on first use if the Designer form did not add one."""
        box = self.layout()
        if not isinstance(box, QVBoxLayout):
            box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        return box

    def clear(self) -> None:
        """Remove every track."""
        for track in self._tracks:
            self._box().removeWidget(track)
            track.deleteLater()
        self._tracks = []

    def setStreams(
        self, names: list[str], duration: int, info: Optional[list[AudioTrackInfo]] = None, nominal_s: Optional[float] = None
    ) -> None:
        """Replace the tracks with empty ones, one per stream name.

        Waveforms appear as ``setStreamData`` is called. With ``info`` (the clip's
        recorded device connections) a track whose device never connected is hidden,
        and the sections with no device are marked.

        Args:
            names: Stream titles; empty string where unknown.
            duration: Video length in ms.
            info: Per-track connection info in stream order. Ignored if its length
                differs from ``names``.
            nominal_s: The clip duration the connection spans were recorded against.
        """
        self.clear()
        self._duration = duration
        for index, name in enumerate(names):
            track = AudioTrack(index, name, self)
            track.setDuration(duration)
            track.changed.connect(self.changed)
            if info is not None and len(info) == len(names):
                track.setDisconnected(
                    [(round(g.start_s * 1000), round(g.end_s * 1000)) for g in info[index].gaps(duration / 1000, nominal_s)]
                )
                track.setUnused(not info[index].everConnected)
            self._box().addWidget(track)
            self._tracks.append(track)

    def setStreamData(self, data: AudioStreamData) -> None:
        """Give decoded audio to the matching track.

        Args:
            data: Decoded stream; ``data.index`` selects the track.
        """
        if 0 <= data.index < len(self._tracks):
            self._tracks[data.index].setData(data)
            self.changed.emit()

    def setRegion(self, start: int, end: int) -> None:
        """Pass the export region to every track.

        Args:
            start: Start in ms.
            end: End in ms.
        """
        for track in self._tracks:
            track.setRegion(start, end)

    def setPosition(self, position: int) -> None:
        """Pass the playhead position to every track.

        Args:
            position: Position in ms.
        """
        for track in self._tracks:
            track.setPosition(position)
