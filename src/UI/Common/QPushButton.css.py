"""Qt style sheet for QPushButton."""

CSS: str = """
QPushButton {
    background-color: rgba(100, 100, 100, 100);
    border: 1px solid rgba(255, 255, 255, 200);
    border-radius: 6px;
    color: rgb(255, 255, 255);
    padding: 4px 10px;
}
QPushButton:hover {
    border-color: rgb(255, 255, 255);
}
QPushButton:pressed {
    background-color: rgb(200, 100, 0);
}
QPushButton:pressed:hover {
    background-color: rgb(255, 127, 0);
}
QPushButton#Delete {
    background-color: rgba(255, 100, 100, 127);
    border-color: rgb(255, 100, 100);
}
QPushButton#Delete:hover {
    border-color: rgb(255, 255, 255);
}
QPushButton#Delete:pressed {
    background-color: rgb(200, 60, 60);
}
QPushButton#Delete:pressed:hover {
    background-color: rgb(255, 100, 100);
}
"""
