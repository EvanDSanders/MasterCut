"""Qt style sheet for QScrollBar: rounded, arrow-less, white handle that turns orange when active."""

CSS: str = """
QScrollBar:vertical {
    background-color: rgba(100, 100, 100, 100);
    border: 1px solid rgba(255, 255, 255, 200);
    border-radius: 6px;
    width: 14px;
    margin: 0px;
}
QScrollBar:horizontal {
    background-color: rgba(100, 100, 100, 100);
    border: 1px solid rgba(255, 255, 255, 200);
    border-radius: 6px;
    height: 14px;
    margin: 0px;
}
QScrollBar:vertical:hover, QScrollBar:horizontal:hover {
    border-color: rgb(255, 255, 255);
}
QScrollBar::handle:vertical {
    background-color: rgba(255, 255, 255, 100);
    border: none;
    border-radius: 5px;
    margin: 1px;
    min-height: 24px;
}
QScrollBar::handle:horizontal {
    background-color: rgba(255, 255, 255, 100);
    border: none;
    border-radius: 5px;
    margin: 1px;
    min-width: 24px;
}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover,
QScrollBar::handle:vertical:pressed, QScrollBar::handle:horizontal:pressed {
    background-color: rgb(255, 127, 0);
}
QScrollBar::add-line, QScrollBar::sub-line {
    background: none;
    border: none;
    width: 0px;
    height: 0px;
}
QScrollBar::up-arrow, QScrollBar::down-arrow, QScrollBar::left-arrow, QScrollBar::right-arrow {
    background: none;
    border: none;
    width: 0px;
    height: 0px;
}
QScrollBar::add-page, QScrollBar::sub-page {
    background: none;
}
"""
