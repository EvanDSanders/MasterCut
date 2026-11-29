"""General settings panel."""

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QWidget

from src.Configuration.Config import ReadWrite
from src.UI.Settings.Recording import Recording
from src.UI.Settings.Storage import Storage
from src.UI.Templates.Settings import Ui_Settings


class Settings(QWidget, Ui_Settings):
    """Settings panel: recording and storage options, with manual Load and Save of the config file.

    Every valid change is written to ``CONFIG`` and saved to disk at once.

    Signals:
        configLoaded: ``CONFIG`` was replaced from disk; dependent views must refresh.
        settingsChanged: A recording or storage setting changed.
    """

    configLoaded = Signal()
    settingsChanged = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the panel and connect its buttons.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self.Recording: Recording = Recording(self.widget)
        self.Storage: Storage = Storage(self.widget)
        self.formLayout.addRow(QLabel("Recording", self.widget))
        self.formLayout.addRow(self.Recording)
        self.formLayout.addRow(QLabel("Storage", self.widget))
        self.formLayout.addRow(self.Storage)
        self.Recording.changed.connect(self._onChanged)
        self.Storage.changed.connect(self._onChanged)
        self.Load.clicked.connect(self.loadConfig)
        self.Save.clicked.connect(self.saveConfig)

    def reload(self) -> None:
        """Refresh every field from ``CONFIG``."""
        self.Recording.reload()
        self.Storage.reload()

    def _onChanged(self) -> None:
        """Persist the settings, update the size estimate and announce the change."""
        self.Storage.updateEstimate()
        ReadWrite.save()
        self.settingsChanged.emit()

    def loadConfig(self) -> None:
        """Reload the config from disk and notify listeners on success."""
        if ReadWrite.load():
            self.reload()
            self.configLoaded.emit()
            self.settingsChanged.emit()

    def saveConfig(self) -> None:
        """Write the config to disk."""
        ReadWrite.save()
