from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QWidget


class AudioTrack(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.row = QHBoxLayout(self)
        self.row.addWidget(QLabel("Export audio"))
        self.boxes = []
        self.empty = QLabel("No tracks")
        self.row.addWidget(self.empty)
        self.row.addStretch(1)

    def set_tracks(self, tracks):
        for box in self.boxes:
            self.row.removeWidget(box)
            box.deleteLater()
        self.boxes.clear()
        self.empty.setVisible(not tracks)
        for i, track in enumerate(tracks):
            box = QCheckBox(f"{i+1}. {track}")
            box.setChecked(True)
            self.row.insertWidget(self.row.count()-1, box)
            self.boxes.append(box)

    def selected(self):
        return tuple(i for i, box in enumerate(self.boxes) if box.isChecked())
