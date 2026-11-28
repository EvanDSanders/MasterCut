"""Panel for configuring which application windows are tracked."""

import os
import re
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFileDialog, QPushButton, QListWidgetItem, QToolTip, QWidget
from pydantic import ValidationError

from src.BackgroundDetection.Detection import WindowInfo
from src.Configuration.Config import Config, ReadWrite
from src.Configuration.DataTypes.Window import Window
from src.UI.Settings.WindowSetting import MATCH_TYPES
from src.UI.Templates.AppConfigure import Ui_AppConfigure

MAX_RECENT: int = 15
"""Maximum number of entries kept in the recent windows list."""


class AppConfigure(QWidget, Ui_AppConfigure):
    """Add, edit and delete tracked window rules; pick from recently focused windows.

    Every change is written to ``CONFIG`` and saved to disk immediately.

    Signals:
        windowsChanged: The configured rules were added, edited, deleted or reloaded.
    """

    windowsChanged = Signal()
    discoverRequested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the panel and populate it from ``CONFIG``.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self._selected: Optional[WindowInfo] = None
        self.NewWindowPatern.clear()
        self.NewWindowPatern.setPlaceholderText("Executable, class, or title")
        self.NewWindowClass.setCurrentIndex(MATCH_TYPES.index("glob"))
        browse = QPushButton("Browse…")
        self.horizontalLayout.addWidget(browse)
        browse.clicked.connect(self.browse)
        self.refresh_apps = QPushButton("Find running apps")
        self.verticalLayout.insertWidget(1, self.refresh_apps)
        self.refresh_apps.clicked.connect(self.discoverRequested.emit)
        self.RecentWindows.itemClicked.connect(self._onRecentClicked)
        self.NewWindowClass.currentIndexChanged.connect(self._fillPattern)
        self.NewWindowAdd.clicked.connect(self._onAdd)
        self.NewWindowPatern.returnPressed.connect(self._onAdd)
        self.WindowSettingsList.windowEdited.connect(self._onEdited)
        self.WindowSettingsList.windowDeleteRequested.connect(self._onDelete)
        self.reload()

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a tracked executable")
        if path:
            self._selected = None
            self.NewWindowClass.setCurrentIndex(MATCH_TYPES.index("glob"))
            self.NewWindowPatern.setText(os.path.basename(path))
            self._onAdd()

    def reload(self) -> None:
        """Rebuild the rule list from ``CONFIG`` (e.g. after loading from disk)."""
        self.WindowSettingsList.setWindows(Config.getWindows())
        self.windowsChanged.emit()

    def addRecent(self, info: Optional[WindowInfo], limit=True) -> None:
        """Record a focused window at the top of the recent list.

        Entries are unique by (class, executable); a repeat is moved up and refreshed.
        Windows owned by this process are ignored.

        Args:
            info: The focused window, or None (ignored).
        """
        if info is None or info.pid == os.getpid() or not (info.title or info.wm_class):
            return
        for i in range(self.RecentWindows.count()):
            old: WindowInfo = self.RecentWindows.item(i).data(Qt.ItemDataRole.UserRole)
            if (old.wm_class, old.executable) == (info.wm_class, info.executable):
                self.RecentWindows.takeItem(i)
                break
        item: QListWidgetItem = QListWidgetItem(self._label(info))
        item.setData(Qt.ItemDataRole.UserRole, info)
        item.setToolTip(f"class: {info.wm_class}\nexecutable: {info.executable}\ntitle: {info.title}")
        self.RecentWindows.insertItem(0, item)
        while limit and self.RecentWindows.count() > MAX_RECENT:
            self.RecentWindows.takeItem(self.RecentWindows.count() - 1)

    @staticmethod
    def _label(info: WindowInfo) -> str:
        """Return the list text for a window."""
        return info.title or info.wm_class

    def _detectionString(self, info: WindowInfo) -> str:
        """Return the string that identifies ``info`` for the selected match type."""
        match_type: str = MATCH_TYPES[self.NewWindowClass.currentIndex()]
        if match_type == "class":
            return info.wm_class or info.title
        if match_type == "substring":
            return info.title or info.wm_class
        value: str = info.executable or info.wm_class or info.title
        return re.escape(value) if match_type == "regex" else value

    def _onRecentClicked(self, item: QListWidgetItem) -> None:
        """Remember the clicked window and put its detection string in the input."""
        self._selected = item.data(Qt.ItemDataRole.UserRole)
        self._fillPattern()

    def _fillPattern(self) -> None:
        """Fill the pattern input for the selected recent window and current match type."""
        if self._selected is not None:
            self.NewWindowPatern.setText(self._detectionString(self._selected))

    def _onAdd(self) -> None:
        """Create a rule from the inputs, add it to the config and show it."""
        pattern: str = self.NewWindowPatern.text()
        name: str = (self._selected and self._label(self._selected)) or pattern
        if self._selected is None or self._detectionString(self._selected) != pattern:
            name = pattern
        try:
            window: Window = Window(
                match_type=MATCH_TYPES[self.NewWindowClass.currentIndex()],
                pattern=pattern,
                name=name,
            )
        except ValidationError as exc:
            QToolTip.showText(
                self.NewWindowPatern.mapToGlobal(self.NewWindowPatern.rect().bottomLeft()),
                exc.errors()[0]["msg"],
                self.NewWindowPatern,
            )
            return
        Config.addWindow(window)
        self.WindowSettingsList.addWindow(window)
        self.NewWindowPatern.clear()
        self._selected = None
        self._commit()

    def _onEdited(self, window: Window) -> None:
        """Persist an edited rule."""
        self._commit()

    def _onDelete(self, window: Window) -> None:
        """Remove a rule from the config and the list, then persist."""
        Config.removeWindow(window)
        self.WindowSettingsList.removeWindow(window)
        self._commit()

    def _commit(self) -> None:
        """Save the config to disk and announce the change."""
        ReadWrite.save()
        self.windowsChanged.emit()
