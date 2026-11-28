from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget


class VideoTrack(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.seek = QSlider(Qt.Horizontal)
        layout.addWidget(self.seek)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.play = QPushButton("Play")
        row.addWidget(self.play)
        self.start, self.end = QDoubleSpinBox(), QDoubleSpinBox()
        for label, control in (("In", self.start), ("Out", self.end)):
            row.addWidget(QLabel(label))
            control.setDecimals(3)
            control.setSuffix(" s")
            control.setSingleStep(.1)
            row.addWidget(control)

    def set_duration(self, seconds):
        self.seek.setRange(0, round(seconds * 1000))
        for control in (self.start, self.end):
            control.setRange(0, seconds)
        self.start.setValue(0)
        self.end.setValue(seconds)
