"""Post-process ``pyside6-uic`` output in ``Templates/`` so it imports as a package.

Designer writes C++-style promotion headers (``appconfigure.h``), generic root
names (``Ui_Form``) and ``widget_N`` names. This patcher rewrites the generated
Python so re-saving the ``.ui`` files in Designer never breaks the build.
It also drops each template's root-level style sheet so the app theme in
``Common/*.css.py`` is not overridden.
Run via ``Compile.sh``; it is idempotent.
"""

import re
import sys
from pathlib import Path

TEMPLATES: Path = Path(__file__).resolve().parent / "Templates"

IMPORT_MODULES: dict[str, str] = {
    "appconfigure": "src.UI.Settings.AppConfigure",
    "editor": "src.UI.Editor.Editor",
    "library": "src.UI.Library.Library",
    "settings": "src.UI.Settings.Settings",
    "windowsettingslist": "src.UI.Settings.WindowSettingsList",
    "audiosettingslist": "src.UI.Settings.AudioSettingsList",
    "editortrack": "src.UI.Editor.VideoTrack",
    "audiotracklist": "src.UI.Editor.AudioTrack",
    "audiotracks": "src.UI.Editor.AudioTracks",
    "videoplayer": "src.UI.Editor.VideoPlayer",
    "animatedlogo": "src.UI.AnimatedLogo",
}
"""Lowercase Designer header -> real module path."""

CLASS_RENAMES: dict[str, str] = {
    "EditorTrack": "VideoTrack",
    "AudioTrackList": "AudioTrack",
}
"""Promoted class names in Designer -> real class names."""

WIDGET_RENAMES: dict[str, dict[str, str]] = {
    "MainWindow": {
        "widget_3": "LibraryPanel",
        "widget_7": "LibraryWidget",
        "widget_2": "EditorPanel",
        "widget_6": "EditorWidget",
        "widget_4": "AppConfigurePanel",
        "widget_8": "AppConfigureWidget",
        "widget_5": "SettingsPanel",
        "widget_9": "SettingsWidget",
        "widget_10": "QuickActions",
        "pushButton": "BackMenu",
        "label_2": "LibraryLabel",
        "label_3": "AppConfigureLabel",
        "label_4": "SettingsLabel",
        "label_5": "QuickActionsLabel",
        "label": "EditorLabel",
        "widget": "Panels",
    },
}
"""Per template: generic Designer widget names -> the names the code uses."""

IMPORT_LINE: re.Pattern[str] = re.compile(r"^from (\w+) import (\w+)$", re.MULTILINE)
UI_CLASS: re.Pattern[str] = re.compile(r"^class Ui_\w+\(object\):", re.MULTILINE)
SETUP_ROOT: re.Pattern[str] = re.compile(r"def setupUi\(self, (\w+)\):")


def patch(path: Path) -> bool:
    """Patch one generated template in place.

    Args:
        path: A ``Templates/<Name>.py`` file.

    Returns:
        True if the file changed.
    """
    original: str = path.read_text(encoding="utf-8")
    text: str = original

    def fixImport(match: re.Match[str]) -> str:
        module, name = match.groups()
        if module in IMPORT_MODULES:
            return f"from {IMPORT_MODULES[module]} import {CLASS_RENAMES.get(name, name)}"
        return match.group(0)

    text = IMPORT_LINE.sub(fixImport, text)
    for old, new in CLASS_RENAMES.items():
        text = re.sub(rf"\b{old}\b", new, text)
    root = SETUP_ROOT.search(text)
    if root:
        text = re.sub(
            rf'^ +{root.group(1)}\.setStyleSheet\((?:u?"(?:[^"\\]|\\.)*"\s*)*\)\n', "", text, flags=re.MULTILINE
        )
    text = UI_CLASS.sub(f"class Ui_{path.stem}(object):", text)
    for old, new in WIDGET_RENAMES.get(path.stem, {}).items():
        text = re.sub(rf"\b{old}\b", new, text)

    if text == original:
        return False
    path.write_text(text, encoding="utf-8")
    return True


def main() -> int:
    """Patch every template.

    Returns:
        Process exit code.
    """
    for path in sorted(TEMPLATES.glob("*.py")):
        if path.name != "__init__.py" and patch(path):
            print(f"patched {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
