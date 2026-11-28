"""Qt style sheet for QComboBox: button look with a bare arrow in the drop-down area."""

from pathlib import Path

ARROW_DOWN: str = (Path(__file__).resolve().parent.parent / "Resources" / "Icons" / "ArrowDown.svg").as_posix()

CSS: str = f"""
QComboBox {{
    background-color: rgba(100, 100, 100, 100);
    border: 1px solid rgba(255, 255, 255, 200);
    border-radius: 6px;
    color: rgb(255, 255, 255);
    padding: 4px 10px;
}}
QComboBox:hover {{
    border-color: rgb(255, 255, 255);
}}
QComboBox:on {{
    background-color: rgba(255, 153, 51, 100);
    border-color: rgb(255, 153, 51);
}}
QComboBox::drop-down {{
    background: none;
    border: none;
    width: 22px;
}}
QComboBox::down-arrow {{
    image: url({ARROW_DOWN});
    background: none;
    border: none;
    width: 12px;
    height: 12px;
}}
QComboBox QAbstractItemView {{
    background-color: rgb(50, 50, 50);
    border: 1px solid rgba(255, 255, 255, 200);
    color: rgb(255, 255, 255);
    selection-background-color: rgb(255, 127, 0);
    outline: none;
}}
"""
