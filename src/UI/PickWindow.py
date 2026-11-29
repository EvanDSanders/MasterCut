"""Dialog for choosing a window or display to record, in the style of OBS's window capture list."""

import os
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.BackgroundDetection.Detection import WindowInfo
from src.Recorder.WindowProvider import DisplayInfo, WindowProvider


@dataclass(frozen=True)
class PickResult:
    """What the user chose. Exactly one field is set.

    Attributes:
        window: The chosen window.
        display: The chosen display.
    """

    window: Optional[WindowInfo] = None
    display: Optional[DisplayInfo] = None


class PickWindow(QDialog):
    """Lists the displays and open windows, with a filter and a refresh button.

    Windows owned by MasterCut are left out. Double-clicking an entry accepts it.
    """

    def __init__(self, provider: WindowProvider, parent: Optional[QWidget] = None) -> None:
        """Create the dialog and fill the list.

        Args:
            provider: Source of the display and window lists.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setWindowTitle("Record a window or display")
        self.resize(560, 460)
        self._provider: WindowProvider = provider
        self.Filter: QLineEdit = QLineEdit(self)
        self.Filter.setPlaceholderText("Filter")
        self.Refresh: QPushButton = QPushButton("Refresh", self)
        self.Entries: QListWidget = QListWidget(self)
        self.Buttons: QDialogButtonBox = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self
        )
        top: QHBoxLayout = QHBoxLayout()
        top.addWidget(self.Filter)
        top.addWidget(self.Refresh)
        layout: QVBoxLayout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.Entries)
        layout.addWidget(self.Buttons)
        self.Filter.textChanged.connect(self._applyFilter)
        self.Refresh.clicked.connect(self.reload)
        self.Entries.itemDoubleClicked.connect(lambda _item: self._accept())
        self.Entries.currentItemChanged.connect(lambda *_: self._updateOk())
        self.Buttons.accepted.connect(self._accept)
        self.Buttons.rejected.connect(self.reject)
        self.reload()

    def reload(self) -> None:
        """Re-read the displays and windows, keeping the filter."""
        self.Entries.clear()
        self._addHeader("Displays")
        for display in self._provider.listDisplays():
            self._addEntry(f"Display: {display.label}", PickResult(display=display))
        self._addHeader("Windows")
        for window in self._provider.listWindows():
            if window.pid != os.getpid():
                owner: str = window.executable or window.wm_class
                self._addEntry(f"[{owner}] {window.title or window.wm_class}", PickResult(window=window))
        self._applyFilter()
        self._updateOk()

    def chosen(self) -> Optional[PickResult]:
        """The chosen entry, or None if nothing valid is selected."""
        item: Optional[QListWidgetItem] = self.Entries.currentItem()
        if item is None:
            return None
        value: object = item.data(Qt.ItemDataRole.UserRole)
        return value if isinstance(value, PickResult) else None

    def _addHeader(self, text: str) -> None:
        """Add a non-selectable heading row."""
        item: QListWidgetItem = QListWidgetItem(text)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        font = item.font()
        font.setBold(True)
        item.setFont(font)
        self.Entries.addItem(item)

    def _addEntry(self, text: str, result: PickResult) -> None:
        """Add a selectable row carrying ``result``."""
        item: QListWidgetItem = QListWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, result)
        self.Entries.addItem(item)

    def _applyFilter(self) -> None:
        """Hide the entries that do not contain the filter text; headings always stay."""
        needle: str = self.Filter.text().lower()
        for i in range(self.Entries.count()):
            item: QListWidgetItem = self.Entries.item(i)
            isEntry: bool = item.data(Qt.ItemDataRole.UserRole) is not None
            item.setHidden(isEntry and needle not in item.text().lower())

    def _updateOk(self) -> None:
        """Enable OK only while a window or display is selected."""
        self.Buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(self.chosen() is not None)

    def _accept(self) -> None:
        """Accept if an entry is selected."""
        if self.chosen() is not None:
            self.accept()
