"""System tray icon whose menu mirrors the Quick Actions buttons."""

from typing import Optional

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMainWindow, QMenu, QPushButton, QSystemTrayIcon, QWidget


ICON_SIZE: int = 64
"""Size of the pixmap the recording dot is painted on, in px."""


class SystemTray(QSystemTrayIcon):
    """Tray icon with a status line, an "Open Window" entry and one entry per Quick Actions button.

    The status line, the tooltip and a red dot on the icon show whether MasterCut is
    recording, so the state is visible while the main window is hidden.

    The menu is rebuilt each time it opens, so added, renamed, hidden or
    disabled buttons are reflected without changes here.
    """

    def __init__(
        self,
        window: QMainWindow,
        actions: QWidget,
        icon: QIcon,
        skip: tuple[QPushButton, ...] = (),
        parent: Optional[QWidget] = None,
    ) -> None:
        """Create the tray icon.

        Args:
            window: The main window the tray opens.
            actions: The container whose ``QPushButton`` children become menu entries.
            icon: Tray icon.
            skip: Buttons that should not appear in the menu.
            parent: Optional Qt parent.
        """
        super().__init__(icon, parent)
        self._window: QMainWindow = window
        self._actions: QWidget = actions
        self._skip: tuple[QPushButton, ...] = skip
        self._icon: QIcon = icon
        self._status: str = "Not Recording"
        self._menu: QMenu = QMenu()
        self._menu.aboutToShow.connect(self.rebuild)
        self.setContextMenu(self._menu)
        self.setToolTip("MasterCut")
        self.activated.connect(self._onActivated)
        self.rebuild()

    def rebuild(self) -> None:
        """Rebuild the menu from the current Quick Actions buttons."""
        self._menu.clear()
        self._menu.addAction(self._status).setEnabled(False)
        self._menu.addSeparator()
        self._menu.addAction("Open Window", self.openWindow)
        self._menu.addSeparator()
        for button in self._actions.findChildren(QPushButton):
            if button in self._skip or not button.isEnabled():
                continue
            action: QAction = self._menu.addAction(button.text())
            action.triggered.connect(lambda _checked=False, b=button: b.click())

    def setStatus(self, text: str) -> None:
        """Show the recording status in the tooltip and the menu.

        Args:
            text: Status text, e.g. ``Recording: Game``.
        """
        self._status = text
        self.setToolTip(f"MasterCut - {text}")

    def setRecording(self, recording: bool) -> None:
        """Put a red dot on the icon while recording.

        Args:
            recording: True while a recording runs.
        """
        if not recording:
            self.setIcon(self._icon)
            return
        pixmap: QPixmap = self._icon.pixmap(ICON_SIZE, ICON_SIZE)
        painter: QPainter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(255, 255, 255))
        painter.setBrush(QColor(220, 40, 40))
        painter.drawEllipse(QRectF(ICON_SIZE * 0.55, ICON_SIZE * 0.55, ICON_SIZE * 0.4, ICON_SIZE * 0.4))
        painter.end()
        self.setIcon(QIcon(pixmap))

    def openWindow(self) -> None:
        """Show, restore and focus the main window."""
        self._window.showNormal()
        self._window.raise_()
        self._window.activateWindow()

    def _onActivated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        """Open the window on a plain tray click."""
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.openWindow()
