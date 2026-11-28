"""Qt style sheet for QPushButton.

Idle border is white at value 0.8; hover raises value to 1.0; pressed raises
saturation 0 -> 0.8 at the orange hue (30 degrees). Background alpha is constant.
"""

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
    background-color: rgba(204, 122, 41, 100);
    border-color: rgb(204, 122, 41);
}
QPushButton:pressed:hover {
    background-color: rgba(255, 153, 51, 100);
    border-color: rgb(255, 153, 51);
}
QPushButton#Delete, QPushButton#Kill {
    background-color: rgba(255, 100, 100, 127);
    border-color: rgb(255, 100, 100);
}
QPushButton#Delete:hover, QPushButton#Kill:hover {
    border-color: rgb(255, 255, 255);
}
QPushButton#Delete:pressed, QPushButton#Kill:pressed {
    background-color: rgba(204, 41, 41, 127);
    border-color: rgb(204, 41, 41);
}
QPushButton#Delete:pressed:hover, QPushButton#Kill:pressed:hover {
    background-color: rgba(255, 51, 51, 127);
    border-color: rgb(255, 51, 51);
}
"""
