"""One audio track: waveform, per-segment volume, mute."""

from typing import Optional

import numpy as np
from PySide6.QtCore import QLine, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen, QWheelEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from src.Media.Audio import MAX_VOLUME, AudioStreamData, TrackSettings
from src.UI.Editor.VideoTrack import TRACK_MARGIN, paintHatch

TRACK_HEIGHT: int = 32
"""Height of one track, in px."""

BEVEL: int = 4
"""Corner radius of the track, in px."""

TEXT_PAD: int = 6
"""Gap between the label and the track edge or waveform, in px."""

BREAK_RADIUS: int = 6
"""Distance from a break that a right click removes it, in px."""

FINE_FACTOR: float = 0.2
"""Adjustment rate multiplier while Shift is held."""

WHEEL_STEP: float = 0.10
"""Volume change per wheel notch."""

WHEEL_FINE_STEP: float = 0.01
"""Volume change per wheel notch while Shift is held."""

MIN_VOLUME: float = 0.01
"""Volumes at or below this are drawn gray and dim."""


def mapRange(value: float, inMin: float, inMax: float, outMin: float, outMax: float) -> float:
    """Linearly map a value from one range to another.

    Args:
        value: Input value.
        inMin: Input range start.
        inMax: Input range end.
        outMin: Output range start.
        outMax: Output range end.

    Returns:
        The mapped value.
    """
    return outMin + (value - inMin) / (inMax - inMin) * (outMax - outMin)


DISCONNECTED_VALUE: float = 0.6
"""HSV value of a section where no device was connected."""


def volumeColor(index: int, volume: float, muted: bool, connected: bool = True, boosted: bool = False) -> QColor:
    """Color for a track segment.

    Hue comes from the track index (36 degrees per track, wrapping every ten).
    Saturation maps gain 0..the active maximum (100% or 300%) to 0.1..0.9, and is 0 when muted or at or
    below 0.01. Value is 1.0 above 0.01, else 0.6; it is also 0.6 where no device
    was connected.

    Args:
        index: Track index, 0-based.
        volume: Segment gain, 0.0 - 3.0.
        muted: Whether the track is muted.
        connected: False for a section during which no device was connected.
        boosted: True to scale saturation against the boosted maximum of 300%.

    Returns:
        The color.
    """
    hue: float = mapRange(index % 10, 0, 10, 0, 360)
    audible: bool = volume > MIN_VOLUME
    maximum: float = MAX_VOLUME if boosted else 1.0
    saturation: float = mapRange(min(maximum, max(0.0, volume)), 0.0, maximum, 0.1, 0.9) if audible and not muted else 0.0
    value: float = 1.0 if audible and connected else DISCONNECTED_VALUE
    return QColor.fromHsvF(hue / 360.0, saturation, value)


class AudioTrack(QWidget):
    """One audio track drawn like an audio editor clip.

    Left drag changes the volume of the segment under the cursor, a double click
    adds a break, a right click near a break removes it (averaging the volumes),
    and a middle click toggles mute. Double-middle-click toggles the boosted range
    (up to 300%) without changing mute. Mute is stored apart from the volumes.
    """

    changed = Signal()
    """Volumes, breaks or mute changed."""

    def __init__(self, index: int = 0, name: str = "", parent: Optional[QWidget] = None) -> None:
        """Create the track.

        Args:
            index: Track index, 0-based; selects the color hue.
            name: Display name; falls back to ``Track N`` when empty.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.index: int = index
        self.name: str = name
        self.data: Optional[AudioStreamData] = None
        self._duration: int = 0
        self._settings: TrackSettings = TrackSettings()
        self._muteBeforeMiddle: bool = False
        self._position: int = 0
        self._start: int = 0
        self._end: int = 0
        self._mouseX: Optional[float] = None
        self._dragSegment: Optional[int] = None
        self._dragY: float = 0.0
        self._columns: Optional[tuple[int, np.ndarray, np.ndarray]] = None
        self._gaps: list[tuple[int, int]] = []
        self.unused: bool = False
        self.setMinimumHeight(TRACK_HEIGHT)
        self.setMaximumHeight(TRACK_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)

    @property
    def displayName(self) -> str:
        """Name shown on the track."""
        return self.name or f"Track {self.index + 1}"

    @property
    def muted(self) -> bool:
        """Whether the track is muted."""
        return self._settings.muted

    def snapshot(self) -> TrackSettings:
        """Copy of the current volume settings, safe to use from another thread."""
        return TrackSettings(list(self._settings.breaksMs), list(self._settings.volumes), self._settings.muted, self._settings.boosted)

    @property
    def boosted(self) -> bool:
        """True while this track allows gain up to 300%."""
        return self._settings.boosted

    def setBoosted(self, boosted: bool) -> None:
        """Toggle the boosted range; disabling it clamps every segment to 100%.

        Args:
            boosted: Whether to allow gain above 100%.
        """
        if self._settings.boosted == boosted:
            return
        self._settings.boosted = boosted
        if not boosted:
            self._settings.volumes = [min(1.0, volume) for volume in self._settings.volumes]
        self.update()
        self.changed.emit()

    def setData(self, data: AudioStreamData) -> None:
        """Attach decoded audio and redraw.

        Args:
            data: Decoded stream.
        """
        self.data = data
        self._columns = None
        self.update()

    def setDisconnected(self, gaps: list[tuple[int, int]]) -> None:
        """Set the sections during which no device was connected.

        They are drawn at 60% value with red hatching.

        Args:
            gaps: ``(start, end)`` pairs in ms.
        """
        self._gaps = sorted(gaps)
        self.update()

    def setUnused(self, unused: bool) -> None:
        """Hide a track that never had audio. It keeps its index (and so its color) and is left out of playback and export.

        Args:
            unused: True to hide the track.
        """
        self.unused = unused
        self.setVisible(not unused)

    def _pieces(self, left: float, right: float) -> list[tuple[float, float, bool]]:
        """Split an x range at the edges of the disconnected sections.

        Args:
            left: Range start x.
            right: Range end x.

        Returns:
            ``(left, right, connected)`` pieces covering the range.
        """
        cuts: list[float] = [left, right]
        for start, end in self._gaps:
            for x in (self._toX(start), self._toX(end)):
                if left < x < right:
                    cuts.append(x)
        cuts.sort()
        pieces: list[tuple[float, float, bool]] = []
        for a, b in zip(cuts, cuts[1:]):
            middle: float = self._toMs((a + b) / 2)
            pieces.append((a, b, not any(start <= middle < end for start, end in self._gaps)))
        return pieces

    def setDuration(self, duration: int) -> None:
        """Set the time axis length.

        Args:
            duration: Video length in ms.
        """
        self._duration = duration
        self._start = 0
        self._end = duration
        self.update()

    def setRegion(self, start: int, end: int) -> None:
        """Set the exported region, which is drawn undimmed.

        Args:
            start: Start in ms.
            end: End in ms.
        """
        self._start, self._end = start, end
        self.update()

    def setPosition(self, position: int) -> None:
        """Set the playhead line.

        Args:
            position: Position in ms.
        """
        self._position = position
        self.update()

    def setMuted(self, muted: bool) -> None:
        """Mute or unmute without touching the volumes.

        Args:
            muted: New mute state.
        """
        self._settings.muted = muted
        self.update()
        self.changed.emit()

    def segmentVolume(self, segment: int) -> float:
        """Volume of a segment.

        Args:
            segment: Segment index.

        Returns:
            Volume, 0.0 - 1.0.
        """
        return self._settings.volumes[segment]

    def _x0(self) -> float:
        """Left edge of the time axis in px."""
        return float(TRACK_MARGIN)

    def _axisWidth(self) -> float:
        """Width of the time axis in px."""
        return max(1.0, self.width() - 2.0 * TRACK_MARGIN)

    def _toX(self, ms: float) -> float:
        """Convert ms to an x coordinate.

        Args:
            ms: Time in ms.

        Returns:
            Widget x.
        """
        if self._duration <= 0:
            return self._x0()
        return self._x0() + ms / self._duration * self._axisWidth()

    def _toMs(self, x: float) -> int:
        """Convert an x coordinate to ms, clamped to the video.

        Args:
            x: Widget x.

        Returns:
            Time in ms.
        """
        if self._duration <= 0:
            return 0
        return int(round(max(0.0, min(1.0, (x - self._x0()) / self._axisWidth())) * self._duration))

    def _segmentAt(self, x: float) -> int:
        """Index of the segment under an x coordinate.

        Args:
            x: Widget x.

        Returns:
            Segment index.
        """
        return int(np.searchsorted(self._settings.breaksMs, self._toMs(x), side="right"))

    def _nearBreak(self, x: float) -> Optional[int]:
        """Find a break close to an x coordinate.

        Args:
            x: Widget x.

        Returns:
            Break index, or None if none within ``BREAK_RADIUS``.
        """
        best: Optional[int] = None
        bestDistance: float = BREAK_RADIUS + 1.0
        for i, ms in enumerate(self._settings.breaksMs):
            distance: float = abs(self._toX(ms) - x)
            if distance < bestDistance:
                best, bestDistance = i, distance
        return best

    def addBreak(self, ms: int) -> None:
        """Split the segment at a time; both halves keep its volume.

        Args:
            ms: Break position in ms.
        """
        if self._duration <= 0 or ms <= 0 or ms >= self._duration or ms in self._settings.breaksMs:
            return
        segment: int = int(np.searchsorted(self._settings.breaksMs, ms, side="right"))
        self._settings.breaksMs.insert(segment, ms)
        self._settings.volumes.insert(segment, self._settings.volumes[segment])
        self.update()
        self.changed.emit()

    def removeBreak(self, index: int) -> None:
        """Remove a break and give the merged segment the average volume.

        Args:
            index: Break index.
        """
        volumes: list[float] = self._settings.volumes
        volumes[index] = (volumes[index] + volumes[index + 1]) / 2
        del volumes[index + 1]
        del self._settings.breaksMs[index]
        self.update()
        self.changed.emit()

    def _waveformHeight(self) -> float:
        """Height of the waveform area in px."""
        return float(self.height() - 2)

    def _columnPeaks(self, columns: int) -> tuple[np.ndarray, np.ndarray]:
        """Waveform min/max per pixel column, cached per width.

        Args:
            columns: Number of pixel columns.

        Returns:
            ``(minimums, maximums)`` of length ``columns``.
        """
        assert self.data is not None
        if self._columns is not None and self._columns[0] == columns:
            return self._columns[1], self._columns[2]
        bins: int = len(self.data.peakMax)
        edges: np.ndarray = np.minimum(np.linspace(0, bins, columns, endpoint=False).astype(np.int64), bins - 1)
        low: np.ndarray = np.minimum.reduceat(self.data.peakMin, edges)
        high: np.ndarray = np.maximum.reduceat(self.data.peakMax, edges)
        self._columns = (columns, low, high)
        return low, high

    def paintEvent(self, event: QPaintEvent) -> None:
        """Draw segment backgrounds and borders, waveform, breaks, label and playhead.

        Args:
            event: The paint event.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        axis = QRectF(self._x0(), 0, self._axisWidth(), self.height())
        frame = axis.adjusted(0.5, 0.5, -0.5, -0.5)
        outline = QPainterPath()
        outline.addRoundedRect(frame, BEVEL, BEVEL)
        mid: float = self.height() / 2
        half: float = self._waveformHeight() / 2 - 1

        breaks: list[int] = self._settings.breaksMs
        edges: list[float] = [axis.left()] + [self._toX(ms) for ms in breaks] + [axis.right()]
        hovered: bool = self._mouseX is not None
        label, labelRect = self._labelLayout(painter, axis)
        volumes: list[float] = self._settings.volumes
        colors: list[QColor] = [volumeColor(self.index, v, self._settings.muted, boosted=self.boosted) for v in volumes]

        for segment, color in enumerate(colors):
            area = QRectF(edges[segment], 0, edges[segment + 1] - edges[segment], self.height())
            painter.save()
            painter.setClipRect(area)
            for left, right, connected in self._pieces(edges[segment], edges[segment + 1]):
                painter.save()
                painter.setClipRect(QRectF(left, 0, right - left, self.height()), Qt.ClipOperation.IntersectClip)
                fill = color if connected else volumeColor(self.index, volumes[segment], self._settings.muted, False, self.boosted)
                fill = QColor(fill)
                fill.setAlpha(100)
                painter.fillPath(outline, fill)
                if not connected:
                    painter.setClipPath(outline, Qt.ClipOperation.IntersectClip)
                    paintHatch(painter, left, right, 0, self.height(), axis.left())
                painter.restore()
            border = QColor(color)
            border.setAlpha(255 if hovered else 200)
            painter.setPen(QPen(border, 1))
            painter.drawPath(outline)
            painter.restore()

        painter.save()
        painter.setClipPath(outline)
        if self.data is not None and self._duration > 0:
            columns: int = max(1, int(round(axis.width())))
            low, high = self._columnPeaks(columns)
            lines: list[QLine] = []
            for segment, volume in enumerate(volumes):
                first: int = int(round(edges[segment] - axis.left()))
                last: int = min(columns, int(round(edges[segment + 1] - axis.left())))
                for column in range(first, last):
                    x: int = int(axis.left()) + column
                    if labelRect.left() <= x <= labelRect.right():
                        continue
                    y0: int = int(mid - high[column] * volume * half)
                    y1: int = int(mid - low[column] * volume * half)
                    lines.append(QLine(x, y0, x, max(y1, y0 + 1)))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            painter.setPen(QPen(QColor(255, 255, 255), 1))
            painter.drawLines(lines)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        dim = QColor(0, 0, 0, 130)
        xs: float = self._toX(self._start)
        xe: float = self._toX(self._end)
        painter.fillRect(QRectF(axis.left(), 0, max(0.0, xs - axis.left()), self.height()), dim)
        painter.fillRect(QRectF(xe, 0, max(0.0, axis.right() - xe), self.height()), dim)

        painter.setPen(QPen(QColor(255, 255, 255, 140), 1))
        for ms in breaks:
            painter.drawLine(QPointF(self._toX(ms), 0), QPointF(self._toX(ms), self.height()))
        painter.setPen(QPen(QColor(220, 40, 40), 1))
        xp: float = self._toX(self._position)
        painter.drawLine(QPointF(xp, 0), QPointF(xp, self.height()))
        painter.restore()

        if self.data is None:
            painter.setPen(QColor(220, 220, 220))
            painter.drawText(axis, Qt.AlignmentFlag.AlignCenter, "Loading audio...")
        self._paintLabel(painter, label, labelRect)
        painter.end()

    def _labelText(self) -> str:
        """Name, volume of the segment under the mouse (or being dragged) and mute flag."""
        if self._dragSegment is not None:
            segment: int = self._dragSegment
        elif self._mouseX is not None:
            segment = self._segmentAt(self._mouseX)
        else:
            segment = 0
        volume: float = self._settings.volumes[segment]
        return (f"{self.displayName}  {round(volume * 100)}%"
                + ("  (boost)" if self.boosted else "")
                + ("  (muted)" if self._settings.muted else ""))

    def _labelLayout(self, painter: QPainter, axis: QRectF) -> tuple[str, QRectF]:
        """Place the label on the side of the track away from the mouse.

        Args:
            painter: Painter whose font is measured.
            axis: Time axis rectangle.

        Returns:
            The label text and its bounding rectangle.
        """
        text: str = self._labelText()
        width: float = painter.fontMetrics().horizontalAdvance(text) + 2 * TEXT_PAD
        onRight: bool = self._mouseX is not None and self._mouseX < self.width() / 2
        left: float = axis.right() - width if onRight else axis.left()
        return text, QRectF(left, 0, width, self.height())

    def _paintLabel(self, painter: QPainter, text: str, rect: QRectF) -> None:
        """Draw the label in white with a black outline.

        Args:
            painter: Active painter.
            text: Label text.
            rect: Label rectangle from ``_labelLayout``.
        """
        metrics = painter.fontMetrics()
        path = QPainterPath()
        path.addText(rect.left() + TEXT_PAD, rect.center().y() + (metrics.ascent() - metrics.descent()) / 2, painter.font(), text)
        painter.setPen(QPen(QColor(0, 0, 0), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.fillPath(path, QColor(255, 255, 255))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Start a volume drag, toggle mute or remove a break.

        Args:
            event: The mouse event.
        """
        x: float = event.position().x()
        button = event.button()
        if button == Qt.MouseButton.LeftButton:
            self._dragSegment = self._segmentAt(x)
            self._dragY = event.position().y()
        elif button == Qt.MouseButton.MiddleButton:
            self._muteBeforeMiddle = self.muted
            self.setMuted(not self._settings.muted)
        elif button == Qt.MouseButton.RightButton:
            near: Optional[int] = self._nearBreak(x)
            if near is not None:
                self.removeBreak(near)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Adjust volume while dragging and track the mouse for the label side.

        Args:
            event: The mouse event.
        """
        self._mouseX = event.position().x()
        if self._dragSegment is not None:
            y: float = event.position().y()
            rate: float = FINE_FACTOR if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1.0
            self._adjust(self._dragSegment, (self._dragY - y) / max(1.0, self._waveformHeight()) * rate)
            self._dragY = y
        self.update()

    def _adjust(self, segment: int, delta: float) -> None:
        """Change a segment's gain, clamped to 0..100% (or 300% in boost mode).

        Args:
            segment: Segment index.
            delta: Volume change.
        """
        maximum: float = MAX_VOLUME if self.boosted else 1.0
        volume: float = max(0.0, min(maximum, self._settings.volumes[segment] + delta))
        if volume != self._settings.volumes[segment]:
            self._settings.volumes[segment] = volume
            self.changed.emit()
            self.update()

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Change the volume of the segment under the cursor: 10% per notch, 1% with Shift.

        Args:
            event: The wheel event.
        """
        angle = event.angleDelta()
        notches: float = (angle.y() or angle.x()) / 120
        step: float = WHEEL_FINE_STEP if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else WHEEL_STEP
        self._adjust(self._segmentAt(event.position().x()), notches * step)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """End a volume drag.

        Args:
            event: The mouse event.
        """
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragSegment = None
            self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """Add a break with left-double-click or toggle boost with middle-double-click.

        Args:
            event: The mouse event.
        """
        if event.button() == Qt.MouseButton.LeftButton:
            self.addBreak(self._toMs(event.position().x()))
        elif event.button() == Qt.MouseButton.MiddleButton:
            # Qt delivers the first press before the double-click event. Undo its
            # mute toggle so the gesture changes only boost mode.
            self.setMuted(self._muteBeforeMiddle)
            self.setBoosted(not self.boosted)

    def leaveEvent(self, event) -> None:
        """Forget the mouse position so the label returns to the left.

        Args:
            event: The leave event.
        """
        self._mouseX = None
        self.update()
        super().leaveEvent(event)
