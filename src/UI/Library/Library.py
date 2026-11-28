from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QLineEdit, QTableWidget, QTableWidgetItem, QWidget

from src.UI.Templates.Library import Ui_Library


class Library(QWidget, Ui_Library):
    openRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.repository = None
        self.comboBox.clear()
        self.comboBox.addItem("All apps", None)
        self.date = QLineEdit()
        self.date.setPlaceholderText("Date (YYYY-MM-DD)")
        self.horizontalLayout.insertWidget(3, self.date)
        self.checkBox.setText("Newest first")
        self.checkBox.setChecked(True)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Clip", "App", "Date", "Length"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.gridLayout.addWidget(self.table)
        self.date.textChanged.connect(self.refresh)
        self.comboBox.currentIndexChanged.connect(self.refresh)
        self.checkBox.toggled.connect(self.refresh)
        self.table.cellDoubleClicked.connect(lambda row, column: self.openRequested.emit(
            self.table.item(row, 0).data(Qt.UserRole)))

    def reload(self):
        current = self.comboBox.currentData()
        self.comboBox.blockSignals(True)
        self.comboBox.clear()
        self.comboBox.addItem("All apps", None)
        for app in self.repository.apps():
            self.comboBox.addItem(app, app)
        self.comboBox.setCurrentIndex(max(0, self.comboBox.findData(current)))
        self.comboBox.blockSignals(False)
        self.refresh()

    def refresh(self):
        if self.repository is None:
            return
        clips = self.repository.list(self.comboBox.currentData(), self.date.text().strip(), self.checkBox.isChecked())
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
