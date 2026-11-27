"""Qt style sheet for QCheckBox: the whole box is themed like QPushButton, no indicator."""

CSS: str = """
QCheckBox {
    background-color: rgba(100, 100, 100, 100);
    border: 1px solid rgba(255, 255, 255, 200);
    border-radius: 6px;
    color: rgb(255, 255, 255);
    padding: 4px 10px;
}
QCheckBox:hover {
    border-color: rgb(255, 255, 255);
}
QCheckBox:checked {
    background-color: rgb(200, 100, 0);
}
QCheckBox:checked:hover {
    background-color: rgb(255, 127, 0);
}
QCheckBox::indicator {
    width: 0px;
    height: 0px;
    image: none;
}
"""
