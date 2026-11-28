"""System tray icon whose menu mirrors the Quick Actions buttons."""

from typing import Optional

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMainWindow, QMenu, QPushButton, QSystemTrayIcon, QWidget


class SystemTray(QSystemTrayIcon):
    """Tray icon with an "Open Window" entry plus one entry per Quick Actions button.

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
        self._menu: QMenu = QMenu()
        self._menu.aboutToShow.connect(self.rebuild)
        self.setContextMenu(self._menu)
        self.setToolTip("MasterCut")
        self.activated.connect(self._onActivated)
        self.rebuild()

    def rebuild(self) -> None:
        """Rebuild the menu from the current Quick Actions buttons."""
        self._menu.clear()
        self._menu.addAction("Open Window", self.openWindow)
        self._menu.addSeparator()
        for button in self._actions.findChildren(QPushButton):
            if button in self._skip or not button.isEnabled():
                continue
            action: QAction = self._menu.addAction(button.text())
            action.triggered.connect(lambda _checked=False, b=button: b.click())

    def openWindow(self) -> None:
        """Show, restore and focus the main window."""
        self._window.showNormal()
        self._window.raise_()
        self._window.activateWindow()

    def _onActivated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        """Open the window on a plain tray click."""
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.openWindow()
