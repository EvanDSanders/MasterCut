"""Editor row for a single ``AudioDevice`` rule."""

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget
from pydantic import ValidationError

from src.Configuration.DataTypes.AudioDevice import AudioDevice
from src.UI.Settings.WindowSetting import MATCH_TYPES
from src.UI.Templates.AudioSetting import Ui_AudioSetting


class AudioSetting(QWidget, Ui_AudioSetting):
    """Widget that edits one ``AudioDevice`` in place.

    ``SourceType`` shows ``In`` or ``Out``. Invalid edits are rejected and the
    widget reverts to the stored values. While ``detected`` the whole row is tinted
    orange by the theme (``AudioSetting.css.py``).

    Signals:
        edited(AudioDevice): The rule was changed.
        deleteRequested(AudioDevice): The Delete button was pressed.
    """

    edited = Signal(object)
    deleteRequested = Signal(object)

    def __init__(self, device: AudioDevice, parent: Optional[QWidget] = None) -> None:
        """Create the row.

        Args:
            device: The rule this widget edits. Held by reference.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setProperty("detected", False)
        self._rule: AudioDevice = device
        self.SourceType.setText(device.kind)
        self._refresh()
        self.Name.editingFinished.connect(self._onChanged)
        self.MatchString.editingFinished.connect(self._onChanged)
        self.MatchType.currentIndexChanged.connect(self._onChanged)
        self.Enabled.toggled.connect(self._onChanged)
        self.Delete.clicked.connect(lambda: self.deleteRequested.emit(self._rule))

    @property
    def rule(self) -> AudioDevice:
        """The rule this widget edits."""
        return self._rule

    def setDetected(self, detected: bool) -> None:
        """Tint the row orange while a matching device is present.

        Args:
            detected: True if the rule currently matches an audio device.
        """
        if self.property("detected") == detected:
            return
        self.setProperty("detected", detected)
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
            candidate: AudioDevice = type(self._rule)(**values)  # type: ignore[arg-type]
        except ValidationError:
            self._refresh()
            return
        if candidate == self._rule:
            return
        # Already validated as a whole; per-field assignment could fail on an intermediate state.
        self._rule.__dict__.update(values)
        self.edited.emit(self._rule)
