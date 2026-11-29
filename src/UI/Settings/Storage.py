"""Storage settings: video folder, rolling history and chunk length."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QToolTip,
    QWidget,
)
from pydantic import ValidationError

from src.Configuration.Config import Config
from src.Configuration.DataTypes.RecordingSettings import HISTORY_MAX_S, RecordingSettings


class Storage(QWidget):
    """Form for where recordings live and how long the rolling buffer is.

    Each valid change is applied to ``CONFIG`` at once and announced.

    Signals:
        changed: A setting was changed by the user.
    """

    changed = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the form from the current settings.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        form: QFormLayout = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)

        row: QHBoxLayout = QHBoxLayout()
        self.Root: QLineEdit = QLineEdit(self)
        self.Root.setToolTip("Holds Buffer/ (rolling chunks) and Clips/ (Apps and Exports).")
        self.Browse: QPushButton = QPushButton("Browse", self)
        row.addWidget(self.Root)
        row.addWidget(self.Browse)
        form.addRow("Video folder", row)

        self.History: QSpinBox = QSpinBox(self)
        self.History.setRange(1, HISTORY_MAX_S // 60)
        self.History.setSuffix(" min")
        self.History.setToolTip("How much recent footage is kept in the rolling buffer.")
        form.addRow("Buffer history", self.History)

        self.Chunk: QSpinBox = QSpinBox(self)
        self.Chunk.setRange(1, 5)
        self.Chunk.setSuffix(" s")
        self.Chunk.setToolTip("Length of each buffer chunk. Shorter chunks cut clips more exactly.")
        form.addRow("Chunk length", self.Chunk)

        self.Estimate: QLabel = QLabel(self)
        form.addRow("Estimated buffer size", self.Estimate)

        self.Root.editingFinished.connect(self._onRoot)
        self.Browse.clicked.connect(self._onBrowse)
        self.History.valueChanged.connect(lambda v: self._apply("history_s", v * 60))
        self.Chunk.valueChanged.connect(lambda v: self._apply("chunk_s", v))
        self.reload()

    def reload(self) -> None:
        """Show the current ``CONFIG`` values without emitting ``changed``."""
        settings: RecordingSettings = Config.getSettings()
        self.Root.setText(str(settings.storage_root))
        for spin, value in ((self.History, settings.history_s // 60), (self.Chunk, settings.chunk_s)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self.updateEstimate()

    def updateEstimate(self) -> None:
        """Show roughly how much disk the full rolling buffer uses (video only)."""
        settings: RecordingSettings = Config.getSettings()
        gigabytes: float = settings.bitrate_mbps * settings.history_s / 8 / 1024
        self.Estimate.setText(f"about {gigabytes:.1f} GB at {settings.bitrate_mbps} Mb/s")

    def _onBrowse(self) -> None:
        """Pick the video folder with a dialog."""
        path: str = QFileDialog.getExistingDirectory(self, "Video folder", self.Root.text())
        if path:
            self.Root.setText(path)
            self._onRoot()

    def _onRoot(self) -> None:
        """Apply the entered folder if it can be created; otherwise restore it."""
        path: Path = Path(self.Root.text()).expanduser()
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QToolTip.showText(self.Root.mapToGlobal(self.Root.rect().bottomLeft()), str(exc), self.Root)
            self.reload()
            return
        self._apply("storage_root", path)

    def _apply(self, field: str, value: object) -> None:
        """Validate and store one setting, then announce it.

        Args:
            field: ``RecordingSettings`` field name.
            value: New value.
        """
        try:
            setattr(Config.getSettings(), field, value)
        except ValidationError:
            self.reload()
            return
        self.updateEstimate()
        self.changed.emit()
