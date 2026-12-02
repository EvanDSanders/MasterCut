"""Helpers that build Qt input events and call a widget's handlers directly (no event loop, no focus needed)."""

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent

LEFT = Qt.MouseButton.LeftButton


def mouse(
    kind: QEvent.Type,
    x: float,
    y: float,
    button: Qt.MouseButton = LEFT,
    modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
) -> QMouseEvent:
    """Build a mouse event at widget position ``(x, y)``."""
    held = button if kind != QEvent.Type.MouseButtonRelease else Qt.MouseButton.NoButton
    return QMouseEvent(kind, QPointF(x, y), QPointF(x, y), button, held, modifiers)


def press(widget, x: float, y: float, button: Qt.MouseButton = LEFT, modifiers=Qt.KeyboardModifier.NoModifier) -> None:
    widget.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, x, y, button, modifiers))


def move(widget, x: float, y: float, modifiers=Qt.KeyboardModifier.NoModifier) -> None:
    widget.mouseMoveEvent(mouse(QEvent.Type.MouseMove, x, y, LEFT, modifiers))


def release(widget, x: float, y: float, button: Qt.MouseButton = LEFT) -> None:
    widget.mouseReleaseEvent(mouse(QEvent.Type.MouseButtonRelease, x, y, button))


def double(widget, x: float, y: float) -> None:
    widget.mouseDoubleClickEvent(mouse(QEvent.Type.MouseButtonDblClick, x, y))


def wheel(widget, x: float, notches: float, modifiers=Qt.KeyboardModifier.NoModifier) -> None:
    event = QWheelEvent(
        QPointF(x, 10), QPointF(x, 10), QPoint(), QPoint(0, int(notches * 120)),
        Qt.MouseButton.NoButton, modifiers, Qt.ScrollPhase.NoScrollPhase, False,
    )
    widget.wheelEvent(event)
