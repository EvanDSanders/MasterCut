"""Editor row for a single ``Window`` rule."""

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget
from pydantic import ValidationError

from src.Configuration.DataTypes.Window import MatchType, Window
from src.UI.Templates.WindowSetting import Ui_WindowSetting

STATE_NONE: str = ""
STATE_RECORDING: str = "recording"
STATE_MATCHED: str = "matched"
"""Values of the ``state`` style property: no match, recorded window, matched but not recorded."""

MATCH_TYPES: list[MatchType] = ["class", "substring", "glob", "regex"]
"""Match types in the same order as the ``MatchType`` combo box items."""


class WindowSetting(QWidget, Ui_WindowSetting):
    """Widget that edits one ``Window`` in place.

    Invalid edits are rejected and the widget reverts to the stored values.
    The row is tinted by its ``state`` through the theme (``WindowSetting.css.py``):
    red while its window is the one being recorded, yellow while it matches a window
    that is not being recorded.

    Signals:
        edited(Window): The rule was changed.
        deleteRequested(Window): The Delete button was pressed.
    """

    edited = Signal(object)
    deleteRequested = Signal(object)

    def __init__(self, window: Window, parent: Optional[QWidget] = None) -> None:
        """Create the row.

        Args:
            window: The rule this widget edits. Held by reference.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setProperty("state", STATE_NONE)
        self._rule: Window = window
        self._refresh()
        self.Name.editingFinished.connect(self._onChanged)
        self.MatchString.editingFinished.connect(self._onChanged)
        self.MatchType.currentIndexChanged.connect(self._onChanged)
        self.Enabled.toggled.connect(self._onChanged)
        self.Delete.clicked.connect(lambda: self.deleteRequested.emit(self._rule))

    @property
    def rule(self) -> Window:
        """The rule this widget edits."""
        return self._rule

    def setState(self, state: str) -> None:
        """Tint the row according to its detection state.

        Args:
            state: ``STATE_NONE``, ``STATE_RECORDING`` or ``STATE_MATCHED``.
        """
        if self.property("state") == state:
            return
        self.setProperty("state", state)
        self.style().unpolish(self)
        self.style().polish(self)

    def _refresh(self) -> None:
        """Load widget values from the rule without emitting change signals."""
        for w in (self.Name, self.MatchString, self.MatchType, self.Enabled):
            w.blockSignals(True)
        self.Name.setText(self._rule.name)
        self.MatchString.setText(self._rule.pattern)
        self.MatchType.setCurrentIndex(MATCH_TYPES.index(self._rule.match_type))
        self.Enabled.setChecked(self._rule.enabled)
        for w in (self.Name, self.MatchString, self.MatchType, self.Enabled):
            w.blockSignals(False)

    def _onChanged(self) -> None:
        """Validate widget values, apply them to the rule and emit ``edited``."""
        values: dict[str, object] = {
            "name": self.Name.text(),
            "pattern": self.MatchString.text(),
            "match_type": MATCH_TYPES[self.MatchType.currentIndex()],
            "enabled": self.Enabled.isChecked(),
        }
        try:
            candidate: Window = Window(**values)  # type: ignore[arg-type]
        except ValidationError:
            self._refresh()
            return
        if candidate == self._rule:
            return
        # Already validated as a whole; per-field assignment could fail on an intermediate state.
        self._rule.__dict__.update(values)
        self.edited.emit(self._rule)
