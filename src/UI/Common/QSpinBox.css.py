"""Qt style sheet for spin boxes, matching the combo-box surface and arrow controls."""

from pathlib import Path

ICONS: Path = Path(__file__).resolve().parent.parent / "Resources" / "Icons"
ARROW_DOWN: str = (ICONS / "ArrowDown.svg").as_posix()
ARROW_UP: str = (ICONS / "ArrowUp.svg").as_posix()

CSS: str = f"""
QAbstractSpinBox {{
    background-color: rgba(100, 100, 100, 100);
    border: 1px solid rgba(255, 255, 255, 200);
    border-radius: 6px;
    color: rgb(255, 255, 255);
    padding: 4px 26px 4px 10px;
    selection-background-color: rgb(255, 127, 0);
}}
QAbstractSpinBox:hover {{
    border-color: rgb(255, 255, 255);
}}
QAbstractSpinBox:focus {{
    background-color: rgba(255, 153, 51, 100);
    border-color: rgb(255, 153, 51);
}}
QAbstractSpinBox QLineEdit {{
    background: transparent;
    border: none;
    border-radius: 0;
    padding: 0;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    background: none;
    border: none;
    width: 22px;
}}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    background: none;
    border: none;
    width: 22px;
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: url({ARROW_UP});
    width: 12px;
    height: 12px;
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: url({ARROW_DOWN});
    width: 12px;
    height: 12px;
}}
"""
