"""Container listing one ``WindowSetting`` per configured window."""

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from src.Configuration.DataTypes.Window import Window
from src.UI.Settings.WindowSetting import STATE_MATCHED, STATE_NONE, STATE_RECORDING, WindowSetting
from src.UI.Templates.WindowSettingsList import Ui_WindowSettingsList


class WindowSettingsList(QWidget, Ui_WindowSettingsList):
    """Scrollable vertical list of ``WindowSetting`` widgets.

    Rows are tinted red for the recorded window and yellow for other matched windows.

    Signals:
        windowEdited(Window): A row's rule changed.
        windowDeleteRequested(Window): A row's Delete button was pressed.
    """

    windowEdited = Signal(object)
    windowDeleteRequested = Signal(object)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the empty list.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self.verticalLayout.addStretch(1)
        self._rows: list[WindowSetting] = []
        self._recorded: Optional[Window] = None
        self._matched: list[Window] = []

    def addWindow(self, window: Window) -> WindowSetting:
        """Create a row for ``window`` and append it to the list.

        Args:
            window: The rule to display.

        Returns:
            The new row widget.
        """
        row: WindowSetting = WindowSetting(window, self.widget)
        row.edited.connect(self.windowEdited)
        row.deleteRequested.connect(self.windowDeleteRequested)
        self.verticalLayout.insertWidget(self.verticalLayout.count() - 1, row)
        self._rows.append(row)
        row.setState(self._stateOf(window))
        return row

    @property
    def recorded(self) -> Optional[Window]:
        """The rule currently highlighted as recorded, if any."""
        return self._recorded

    def setStates(self, recorded: Optional[Window], matched: list[Window]) -> None:
        """Tint rows: red for the recorded rule, yellow for other matched rules, none otherwise.

        Args:
            recorded: The rule being recorded (matched by identity), or None.
            matched: Every rule that currently matches an open window.
        """
        self._recorded = recorded
        self._matched = list(matched)
        for row in self._rows:
            row.setState(self._stateOf(row.rule))

    def _stateOf(self, window: Window) -> str:
        """Return the ``WindowSetting`` state for ``window``."""
        if window is self._recorded:
            return STATE_RECORDING
        if any(window is m for m in self._matched):
            return STATE_MATCHED
        return STATE_NONE

    def removeWindow(self, window: Window) -> bool:
        """Remove and destroy the row showing ``window`` (matched by identity).

        Args:
            window: The rule whose row to remove.

        Returns:
            True if a row was removed.
        """
        for row in self._rows:
            if row.rule is window:
                self._rows.remove(row)
                self.verticalLayout.removeWidget(row)
                row.deleteLater()
                return True
        return False

    def clear(self) -> None:
        """Remove every row."""
        for row in self._rows:
            self.verticalLayout.removeWidget(row)
            row.deleteLater()
        self._rows.clear()

    def setWindows(self, windows: list[Window]) -> None:
        """Replace all rows with one per rule in ``windows``.

        Args:
            windows: Rules to display, in order.
        """
        self.clear()
        for window in windows:
            self.addWindow(window)
