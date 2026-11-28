"""Builds the application style sheet from the ``*.css.py`` files in this folder."""

import importlib.util
from pathlib import Path
from types import ModuleType

from PySide6.QtGui import QIcon

THEME_DIR: Path = Path(__file__).resolve().parent
ICON_PATH: Path = THEME_DIR.parent / "Resources" / "Icons" / "MasterCut.svg"


def loadIcon() -> QIcon:
    """Return the MasterCut application and tray icon."""
    return QIcon(str(ICON_PATH))


def loadStyleSheet() -> str:
    """Concatenate the ``CSS`` string of every ``*.css.py`` file.

    The files have a dot in their name, so they are loaded by path instead of ``import``.
    ``QWidget`` is placed first so more specific widget rules override it.

    Returns:
        The combined Qt style sheet.
    """
    files: list[Path] = sorted(THEME_DIR.glob("*.css.py"), key=lambda p: (p.name != "QWidget.css.py", p.name))
    sheets: list[str] = []
    for file in files:
        spec = importlib.util.spec_from_file_location(f"_css_{file.name.split('.')[0]}", file)
        if spec is None or spec.loader is None:
            continue
        module: ModuleType = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sheets.append(module.CSS)
    return "\n".join(sheets)
