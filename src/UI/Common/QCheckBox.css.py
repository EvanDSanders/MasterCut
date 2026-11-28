"""Qt style sheet for QCheckBox: the whole box is themed like QPushButton (same colours), no indicator."""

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
QCheckBox:checked, QCheckBox:pressed {
    background-color: rgba(204, 122, 41, 100);
    border-color: rgb(204, 122, 41);
}
QCheckBox:checked:hover, QCheckBox:pressed:hover {
    background-color: rgba(255, 153, 51, 100);
    border-color: rgb(255, 153, 51);
}
QCheckBox::indicator {
    width: 0px;
    height: 0px;
    image: none;
}
"""
