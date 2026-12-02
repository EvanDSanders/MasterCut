"""Builds the application style sheet from the ``*.css.py`` files in this folder."""

import colorsys
import importlib.util
import re
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Optional

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from src.Configuration.Config import Config
from src.Configuration.DataTypes.RecordingSettings import RecordingSettings

THEME_DIR: Path = Path(__file__).resolve().parent
ICON_PATH: Path = THEME_DIR.parent / "Resources" / "Icons" / "AppIcon.png"
RECORDING_ICON_PATH: Path = ICON_PATH.with_name("AppIconRecording.png")

IDLE_HUE: float = 0.5
"""Hue (0-1) that gray and white are tinted with while idle: cyan."""

RECORDING_HUE: float = 0.0
"""Hue (0-1) that gray and white are tinted with while recording: red."""

_COLOR: re.Pattern[str] = re.compile(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(,\s*[\d.]+\s*)?\)")
_applied: Optional[tuple[bool, str, float, float, float, float]] = None


def loadIcon(recording: bool = False) -> QIcon:
    """Return the normal application icon, or the recording-state tray icon.

    Args:
        recording: True to load AppIconRecording.png instead of AppIcon.png.
    """
    return QIcon(str(RECORDING_ICON_PATH if recording else ICON_PATH))


def _loadCss(file: Path) -> Optional[str]:
    """Return the ``CSS`` string of one ``*.css.py`` file, or None if it cannot be loaded."""
    spec = importlib.util.spec_from_file_location(f"_css_{file.name.split('.')[0]}", file)
    if spec is None or spec.loader is None:
        return None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.CSS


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
        css = _loadCss(file)
        if css is not None:
            sheets.append(css)
    return "\n".join(sheets)


def tintNeutrals(css: str, hue: float, saturation: float, valueScale: float) -> str:
    """Tint every neutral (gray or white) colour of a style sheet, except text colours.

    Coloured rules (orange, red, yellow) and ``color:`` declarations are left as they are.

    Args:
        css: Style sheet using ``rgb()`` / ``rgba()`` colours.
        hue: Hue of the tint, 0 to 1 (0 red, 0.5 cyan).
        saturation: Saturation of the tint, 0 to 1.
        valueScale: Factor applied to the brightness of each tinted colour, capped at full brightness.

    Returns:
        The style sheet with each neutral colour replaced by the colour of that hue, the given saturation and
        the original brightness times ``valueScale``; alpha is kept.
    """

    def replace(match: re.Match[str]) -> str:
        red, green, blue = (int(match.group(i)) for i in (1, 2, 3))
        if not red == green == blue:
            return match.group(0)
        declaration: str = css[max(css.rfind(";", 0, match.start()), css.rfind("{", 0, match.start())) + 1 : match.start()]
        if declaration.partition(":")[0].strip() == "color":
            return match.group(0)
        r, g, b = (round(c * 255) for c in colorsys.hsv_to_rgb(hue, saturation, min(1.0, red / 255 * valueScale)))
        alpha: str = match.group(4) or ""
        name: str = "rgba" if alpha else "rgb"
        return f"{name}({r}, {g}, {b}{alpha})"

    return _COLOR.sub(replace, css)


def _backgroundCss() -> str:
    """The rules that colour the main window's background: ``QMainWindow`` and the central widget."""
    window: str = _loadCss(THEME_DIR / "QMainWindow.css.py") or ""
    generic: str = _loadCss(THEME_DIR / "QWidget.css.py") or ""
    match = re.search(r"background-color:[^;]*;", generic)
    central: str = f"QWidget#centralwidget {{\n    {match.group(0)}\n}}\n" if match else ""
    return window + central


@lru_cache(maxsize=1)
def _bake(mode: str, idleSaturation: float, idleValue: float, recordingSaturation: float, recordingValue: float) -> tuple[str, str]:
    base: str = loadStyleSheet()
    if mode == "qt_original":
        return "", ""
    if mode == "off":
        return base, base
    if mode == "simplified":
        background: str = _backgroundCss()
        return (
            base + tintNeutrals(background, IDLE_HUE, idleSaturation, idleValue),
            base + tintNeutrals(background, RECORDING_HUE, recordingSaturation, recordingValue),
        )
    return (
        tintNeutrals(base, IDLE_HUE, idleSaturation, idleValue),
        tintNeutrals(base, RECORDING_HUE, recordingSaturation, recordingValue),
    )


def _tintKey() -> tuple[str, float, float, float, float]:
    settings: RecordingSettings = Config.getSettings()
    return settings.theme_mode, settings.idle_tint_saturation, settings.idle_tint_value, settings.tint_saturation, settings.tint_value


def bakeStyleSheets() -> tuple[str, str]:
    """Build the idle (cyan tinted) and the recording (red tinted) style sheet for the current theme settings.

    Both are built together and cached until a theme or tint setting changes. ``simplified`` tints only the window background, ``off`` tints nothing and ``qt_original`` has no sheet.

    Returns:
        ``(idle, recording)``. Switching between them later only costs applying a ready string.
    """
    return _bake(*_tintKey())


def setRecordingTheme(recording: Optional[bool] = None) -> None:
    """Apply the idle or the recording style sheet to the application.

    Does nothing if that theme is already applied with the current theme settings.

    Args:
        recording: True for the red tinted theme. None keeps the current theme (idle at first), which
            picks up changed theme settings.
    """
    global _applied
    app: Optional[QApplication] = QApplication.instance()
    if app is None:
        return
    if recording is None:
        recording = bool(_applied and _applied[0])
    key: tuple[bool, str, float, float, float, float] = (recording, *_tintKey())
    if _applied == key:
        return
    app.setStyleSheet(bakeStyleSheets()[1 if recording else 0])
    _applied = key
