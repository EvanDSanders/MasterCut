import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QLineEdit, QTableWidget, QTableWidgetItem, QWidget

from src.Configuration.Config import Config
from src.Storage.ClipRepository import ClipRepository, indexPath
from src.UI.Templates.Library import Ui_Library


class Library(QWidget, Ui_Library):
    openRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.repository = None
        self._seen = {}
        self.App.clear()
        self.App.addItem("All apps", None)
        self.date = QLineEdit()
        self.date.setPlaceholderText("Date (YYYY-MM-DD)")
        self.horizontalLayout.insertWidget(3, self.date)
        self.checkBox.setText("Descending")
        self.checkBox.setChecked(True)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Clip", "App", "Date", "Length"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.gridLayout.addWidget(self.table)
        self.date.textChanged.connect(self.refresh)
        self.App.currentIndexChanged.connect(self.refresh)
        self.comboBox.currentIndexChanged.connect(self.refresh)
        self.checkBox.toggled.connect(self.refresh)
        self.table.cellDoubleClicked.connect(lambda row, column: self.openRequested.emit(
            self.table.item(row, 0).data(Qt.UserRole)))

    def indexFile(self, path, info=None):
        try:
            if self.repository is None:
                self.repository = ClipRepository(indexPath())
            file = Path(path)
            stat = file.stat()
            self.repository.index(file, info)
            self._seen[file] = (stat.st_mtime_ns, stat.st_size)
        except (OSError, sqlite3.Error, ValueError) as exc:
            logging.getLogger(__name__).warning("Could not index %s: %s", path, exc)
        self.reload()

    def discover(self):
        """Pick up clips already saved by the team build and edited files on disk."""
        if self.repository is None:
            self.repository = ClipRepository(indexPath())
        root = Config.getSettings().storage_root / "Clips"
        for folder in (root / "Apps", root / "Exports"):
            for file in folder.rglob("*") if folder.is_dir() else ():
                if file.suffix.lower() not in {".mkv", ".mp4", ".mov", ".gif"} or file.stem.endswith(".part"):
                    continue
                try:
                    stat = file.stat()
                    stamp = stat.st_mtime_ns, stat.st_size
                    if self._seen.get(file) != stamp:
                        self.repository.index(file)
                        self._seen[file] = stamp
                except (OSError, sqlite3.Error, ValueError) as exc:
                    logging.getLogger(__name__).warning("Could not index %s: %s", file, exc)
        self.reload()

    def reload(self):
        if self.repository is None:
            return
        current = self.App.currentData()
        self.App.blockSignals(True)
        self.App.clear()
        self.App.addItem("All apps", None)
        for app in self.repository.apps():
            self.App.addItem(app, app)
        self.App.setCurrentIndex(max(0, self.App.findData(current)))
        self.App.blockSignals(False)
        self.refresh()

    def refresh(self):
        if self.repository is None:
            return
        clips = self.repository.list(self.App.currentData(), self.date.text().strip(), self.checkBox.isChecked())
        order = self.comboBox.currentText()
        if order == "Name":
            clips.sort(key=lambda clip: clip["name"].casefold(), reverse=self.checkBox.isChecked())
        elif order == "Length":
            clips.sort(key=lambda clip: clip["duration"], reverse=self.checkBox.isChecked())
        elif order == "Size":
            def size(clip):
                try:
                    return Path(clip["path"]).stat().st_size
                except OSError:
                    return -1
            clips.sort(key=size, reverse=self.checkBox.isChecked())
        self.table.setRowCount(len(clips))
        for row, clip in enumerate(clips):
            when = datetime.fromisoformat(clip["created"]).astimezone()
            name = clip["name"] if Path(clip["path"]).is_file() else clip["name"] + " (missing)"
            for col, val in enumerate((name, clip["apps"] or "Imported", when.strftime("%Y-%m-%d %H:%M"),
                                       f"{clip['duration']:.2f} s")):
                item = QTableWidgetItem(val)
                item.setToolTip(clip["path"])
                item.setData(Qt.UserRole, clip["path"])
                self.table.setItem(row, col, item)
