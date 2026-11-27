"""Qt style sheet for QLineEdit: button look with a solid mid-gray background."""

CSS: str = """
QLineEdit {
    background-color: rgb(100, 100, 100);
    border: 1px solid rgba(255, 255, 255, 200);
    border-radius: 6px;
    color: rgb(255, 255, 255);
    padding: 4px 6px;
    selection-background-color: rgb(255, 127, 0);
}
QLineEdit:hover, QLineEdit:focus {
    border-color: rgb(255, 255, 255);
}
"""
