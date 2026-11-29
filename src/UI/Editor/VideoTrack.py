"""Trim and progress bar: start tab, end tab and playhead."""

import math
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen, QPolygonF
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QSizePolicy, QWidget

TRACK_MARGIN: int = 8
"""Horizontal space left and right of the bar so the playhead is not clipped at the ends, in px. Pins are clipped instead."""

HEAD_HEIGHT: int = 25
"""Height of the playhead tab above the bar, in px."""

BAR_HEIGHT: int = 40
"""Height of the bar, in px."""

TAB_HEIGHT: int = 10
"""Height of the start/end tabs below the bar, in px."""

GRAB_RADIUS: int = 5
"""Distance from a start/end edge that still grabs it, in px."""

ICON_DIR: Path = Path(__file__).resolve().parent.parent / "Resources" / "Icons"
"""Folder holding the pin and playhead SVGs."""

PIN_WIDTH: int = 25
"""Width of a trim pin icon, in px."""

HEAD_WIDTH: int = 15
"""Width of the playhead icon, in px."""

START_FILL: QColor = QColor(248, 248, 204)
"""Fill of the start pin and the yellow section."""

END_FILL: QColor = QColor(204, 222, 248)
"""Fill of the end pin and the blue section."""

BEVEL: int = 4
"""Corner radius of the bar, in px."""

START_BORDER: QColor = QColor(255, 255, 0)
"""Border of the start tab and the yellow section."""

END_BORDER: QColor = QColor(0, 105, 252)
"""Border of the end tab and the blue section."""

HATCH_SPACING: int = 16
"""Distance between hatch lines, in px."""

RED: QColor = QColor(220, 40, 40)
"""Playhead and hatch color."""


HATCH_SLOPE: float = 4 / 3
"""Horizontal run of a hatch line per unit of its height."""


def paintHatch(painter: QPainter, left: float, right: float, top: float, bottom: float, anchor: float, color: QColor = RED) -> None:
    """Draw diagonal hatch lines in a rectangle.

    Lines rise to the right, are ``HATCH_SPACING`` apart and are phased from
    ``anchor``, so neighbouring hatched areas of different widgets line up.

    Args:
        painter: Active painter.
        left: Rectangle left edge.
        right: Rectangle right edge.
        top: Rectangle top edge.
        bottom: Rectangle bottom edge.
        anchor: X coordinate the line phase is measured from.
        color: Line color.
    """
    painter.save()
    painter.setClipRect(QRectF(left, top, right - left, bottom - top), Qt.ClipOperation.IntersectClip)
    painter.setPen(QPen(color, 1))
    run: float = (bottom - top) * HATCH_SLOPE
    x: float = anchor + math.floor((left - run - anchor) / HATCH_SPACING) * HATCH_SPACING
    while x < right:
        painter.drawLine(QPointF(x, bottom), QPointF(x + run, top))
        x += HATCH_SPACING
    painter.restore()


class VideoTrack(QWidget):
    """Slider bar with a start tab, an end tab and a playhead.

    Times are integer milliseconds. Positions set by the user are announced by
    ``seekRequested``, ``startChanged`` and ``endChanged``; the setters called by
    the owner never emit them.
    """

    seekRequested = Signal(int)
    """User moved the playhead; new position in ms."""

    startChanged = Signal(int)
    """User moved the start tab; new start in ms."""

    endChanged = Signal(int)
    """User moved the end tab; new end in ms."""

    _NONE: int = 0
    _HEAD: int = 1
    _START: int = 2
    _END: int = 3

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the widget.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._duration: int = 0
        self._position: int = 0
        self._start: int = 0
        self._end: int = 0
        self._clamp: bool = False
        self._drag: int = self._NONE
        self._startIcon = QSvgRenderer(str(ICON_DIR / "ClipStart.svg"), self)
        self._endIcon = QSvgRenderer(str(ICON_DIR / "ClipEnd.svg"), self)
        self._headIcon = QSvgRenderer(str(ICON_DIR / "PlayHead.svg"), self)
        self.setMinimumHeight(HEAD_HEIGHT + BAR_HEIGHT + TAB_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

    @property
    def duration(self) -> int:
        """Total length in ms."""
        return self._duration

    @property
    def position(self) -> int:
        """Playhead position in ms."""
        return self._position

    @property
    def start(self) -> int:
        """Start tab position in ms."""
        return self._start

    @property
    def end(self) -> int:
        """End tab position in ms."""
        return self._end

    def setDuration(self, duration: int) -> None:
        """Set the total length; resets the tabs to cover the whole video and the playhead to 0.

        Args:
            duration: Length in ms.
        """
        self._duration = max(0, duration)
        self._position = 0
        self._start = 0
        self._end = self._duration
        self.update()

    def setPosition(self, position: int) -> None:
        """Move the playhead without emitting a signal.

        Args:
            position: New position in ms.
        """
        if self._drag == self._HEAD:
            return
        self._position = max(0, min(position, self._duration))
        self.update()

    def setClampPlayhead(self, clamp: bool) -> None:
        """Choose whether the playhead is held between the start and end tabs.

        Args:
            clamp: True to hold it inside the clip region.
        """
        self._clamp = clamp
        self._clampHead()

    def _clampHead(self) -> None:
        """Move the playhead into the clip region if clamping is on, announcing the move."""
        if not self._clamp:
            return
        target: int = max(self._start, min(self._position, self._end))
        if target != self._position:
            self._position = target
            self.update()
            self.seekRequested.emit(target)

    def _x0(self) -> float:
        """Left edge of the time axis in px."""
        return float(TRACK_MARGIN)

    def _width(self) -> float:
        """Width of the time axis in px."""
        return max(1.0, self.width() - 2.0 * TRACK_MARGIN)

    def _toX(self, ms: int) -> float:
        """Convert ms to an x coordinate.

        Args:
            ms: Time in ms.

        Returns:
            Widget x coordinate.
        """
        if self._duration <= 0:
            return self._x0()
        return self._x0() + ms / self._duration * self._width()

    def _toMs(self, x: float) -> int:
        """Convert an x coordinate to ms, clamped to the video.

        Args:
            x: Widget x coordinate.

        Returns:
            Time in ms.
        """
        if self._duration <= 0:
            return 0
        return int(round(max(0.0, min(1.0, (x - self._x0()) / self._width())) * self._duration))

    def _barRect(self) -> QRectF:
        """The bar rectangle."""
        return QRectF(self._x0(), HEAD_HEIGHT, self._width(), BAR_HEIGHT)

    def _tabRect(self, x: float, isStart: bool) -> QRectF:
        """Rectangle of a trim pin hanging below the bar.

        The pin's straight edge sits on the trim line: the start pin extends left, the end pin right.

        Args:
            x: Edge x coordinate.
            isStart: True for the start pin, False for the end pin.

        Returns:
            The pin rectangle.
        """
        left: float = x - PIN_WIDTH if isStart else x
        return QRectF(left, HEAD_HEIGHT + BAR_HEIGHT, PIN_WIDTH, TAB_HEIGHT)

    def _tabPolygon(self, x: float, isStart: bool) -> QPolygonF:
        """Hit area of a trim pin.

        Args:
            x: Edge x coordinate.
            isStart: True for the start pin, False for the end pin.

        Returns:
            The pin outline.
        """
        return QPolygonF(self._tabRect(x, isStart))

    def _headRect(self, x: float) -> QRectF:
        """Rectangle of the playhead icon; its tip touches the top of the bar.

        Args:
            x: Playhead x coordinate.

        Returns:
            The icon rectangle.
        """
        return QRectF(x - HEAD_WIDTH / 2, 0, HEAD_WIDTH, HEAD_HEIGHT)

    def paintEvent(self, event: QPaintEvent) -> None:
        """Draw the bar, regions, tabs and playhead.

        Args:
            event: The paint event.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        bar: QRectF = self._barRect()
        xs: float = self._toX(self._start)
        xe: float = self._toX(self._end)
        xp: float = self._toX(self._position)
        quarter: float = BAR_HEIGHT / 4
        hatchBottom: float = bar.bottom() - quarter

        outline = QPainterPath()
        outline.addRoundedRect(bar, BEVEL, BEVEL)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.save()
        painter.setClipPath(outline)
        gray = QColor(60, 60, 60)
        for left, right in ((bar.left(), xs), (xe, bar.right())):
            if right <= left:
                continue
            painter.fillRect(QRectF(left, bar.top(), right - left, BAR_HEIGHT), gray)
            anchor: float = bar.left() if left == bar.left() else bar.right()
            paintHatch(painter, left, right, bar.top(), hatchBottom, anchor)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if xs > bar.left():
            quarterRect = QRectF(bar.left(), hatchBottom, xs - bar.left(), quarter)
            painter.fillRect(quarterRect, START_FILL)
            painter.setPen(QPen(START_BORDER, 1))
            painter.drawRect(quarterRect)
        if bar.right() > xe:
            quarterRect = QRectF(xe, hatchBottom, bar.right() - xe, quarter)
            painter.fillRect(quarterRect, END_FILL)
            painter.setPen(QPen(END_BORDER, 1))
            painter.drawRect(quarterRect)

        clip = QRectF(xs, bar.top(), max(0.0, xe - xs), BAR_HEIGHT)
        painter.fillRect(clip, QColor(213, 232, 212))
        painter.setPen(QPen(QColor(130, 179, 102), 1))
        painter.drawLine(QPointF(xs, bar.top()), QPointF(xs, bar.bottom()))
        painter.drawLine(QPointF(xe, bar.top()), QPointF(xe, bar.bottom()))
        painter.setPen(QColor(30, 30, 30))
        painter.drawText(clip, Qt.AlignmentFlag.AlignCenter, "Clip")
        painter.restore()
        painter.setPen(QPen(QColor(0, 0, 0), 1))
        painter.drawPath(outline)

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._startIcon.render(painter, self._tabRect(xs, True))
        self._endIcon.render(painter, self._tabRect(xe, False))

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(QPen(RED, 1))
        painter.drawLine(QPointF(xp + 0.5, bar.top()), QPointF(xp + 0.5, bar.bottom()))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._headIcon.render(painter, self._headRect(xp))
        painter.end()

    def _hitTab(self, x: float, y: float) -> int:
        """Decide which start/end tab a point grabs.

        A tab is grabbed when the point is within ``GRAB_RADIUS`` of its edge or
        inside its icon, or when it is in the yellow or blue strip. The nearest edge wins.

        Args:
            x: Widget x.
            y: Widget y.

        Returns:
            ``_START``, ``_END`` or ``_NONE``.
        """
        xs: float = self._toX(self._start)
        xe: float = self._toX(self._end)
        candidates: list[tuple[float, int]] = []
        for edge, kind, isStart in ((xs, self._START, True), (xe, self._END, False)):
            onTab: bool = self._tabPolygon(edge, isStart).containsPoint(QPointF(x, y), Qt.FillRule.OddEvenFill)
            if abs(x - edge) <= GRAB_RADIUS or onTab:
                candidates.append((abs(x - edge), kind))
        if not candidates:
            bar: QRectF = self._barRect()
            if bar.bottom() - BAR_HEIGHT / 4 <= y <= bar.bottom() and bar.left() <= x <= bar.right():
                if x < xs:
                    return self._START
                if x > xe:
                    return self._END
            return self._NONE
        best: float = min(d for d, _ in candidates)
        tied: list[int] = [k for d, k in candidates if d == best]
        if len(tied) == 2:
            return self._START if x <= xs else self._END
        return tied[0]

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Grab a tab or move the playhead on a left click.

        Args:
            event: The mouse event.
        """
        if event.button() != Qt.MouseButton.LeftButton or self._duration <= 0:
            return
        self.setFocus()
        pos = event.position()
        self._drag = self._hitTab(pos.x(), pos.y())
        if self._drag == self._NONE:
            self._drag = self._HEAD
        self._dragTo(pos.x())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Continue dragging.

        Args:
            event: The mouse event.
        """
        if self._drag != self._NONE:
            self._dragTo(event.position().x())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """End dragging.

        Args:
            event: The mouse event.
        """
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = self._NONE
            self.update()

    def _dragTo(self, x: float) -> None:
        """Apply a drag to the grabbed item.

        Args:
            x: Widget x of the mouse.
        """
        ms: int = self._toMs(x)
        if self._drag == self._START:
            ms = min(ms, self._end)
            if ms != self._start:
                self._start = ms
                self.startChanged.emit(ms)
                self._clampHead()
        elif self._drag == self._END:
            ms = max(ms, self._start)
            if ms != self._end:
                self._end = ms
                self.endChanged.emit(ms)
                self._clampHead()
        elif self._drag == self._HEAD:
            if self._clamp:
                ms = max(self._start, min(ms, self._end))
            if ms != self._position:
                self._position = ms
                self.seekRequested.emit(ms)
        self.update()
