"""General settings panel."""

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from src.Configuration.Config import ReadWrite
from src.UI.Templates.Settings import Ui_Settings


class Settings(QWidget, Ui_Settings):
    """Settings panel with manual Load and Save of the config file.

    Signals:
        configLoaded: ``CONFIG`` was replaced from disk; dependent views must refresh.
    """

    configLoaded = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the panel and connect its buttons.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self.Load.clicked.connect(self._onLoad)
        self.Save.clicked.connect(self._onSave)

    def _onLoad(self) -> None:
        """Reload the config from disk and notify listeners on success."""
        if ReadWrite.load():
            self.configLoaded.emit()

    def _onSave(self) -> None:
        """Write the config to disk."""
        ReadWrite.save()
