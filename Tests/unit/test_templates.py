"""The Designer templates: the post-processor, and a check that the committed templates match the .ui files."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from src.UI import PatchTemplates as patcher

UI = Path(patcher.__file__).resolve().parent
RAW = '''# -*- coding: utf-8 -*-
## Created by: Qt User Interface Compiler version 6.9.0
from appconfigure import AppConfigure
from editortrack import EditorTrack
from unknownheader import Thing

class Ui_Form(object):
    def setupUi(self, Form):
        Form.setObjectName("Form")
        Form.setStyleSheet(u"background: red;"
"color: blue;")
        self.widget_3 = EditorTrack(Form)
        self.pushButton = AudioTrackList(Form)
'''


def test_patch_rewrites_imports_names_and_drops_the_root_style_sheet(tmp_path: Path) -> None:
    path = tmp_path / "MainWindow.py"
    path.write_text(RAW, encoding="utf-8")
    assert patcher.patch(path) is True
    text = path.read_text(encoding="utf-8")
    assert "from src.UI.Settings.AppConfigure import AppConfigure" in text
    assert "from src.UI.Editor.VideoTrack import VideoTrack" in text
    assert "from unknownheader import Thing" in text
    assert "class Ui_MainWindow(object):" in text
    assert "setStyleSheet" not in text and "background: red" not in text
    assert "self.LibraryPanel = VideoTrack(Form)" in text and "self.BackMenu = AudioTrack(Form)" in text


def test_patch_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "Settings.py"
    path.write_text(RAW, encoding="utf-8")
    assert patcher.patch(path) is True
    assert patcher.patch(path) is False


def test_patch_leaves_a_clean_file_alone(tmp_path: Path) -> None:
    path = tmp_path / "Clean.py"
    path.write_text("class Ui_Clean(object):\n    pass\n", encoding="utf-8")
    assert patcher.patch(path) is False


def test_main_patches_every_template(tmp_path: Path, monkeypatch, capsys) -> None:
    (tmp_path / "__init__.py").write_text("")
    (tmp_path / "One.py").write_text(RAW, encoding="utf-8")
    (tmp_path / "Two.py").write_text("class Ui_Two(object):\n    pass\n", encoding="utf-8")
    monkeypatch.setattr(patcher, "TEMPLATES", tmp_path)
    assert patcher.main() == 0
    assert capsys.readouterr().out.strip() == "patched One.py"


def _uic() -> str | None:
    """Find the uic compiler shipped with PySide6 (its location differs per platform)."""
    import PySide6

    root = Path(PySide6.__file__).resolve().parent
    for candidate in (root / "uic", root / "uic.exe", root / "Qt" / "libexec" / "uic", root / "Qt" / "libexec" / "uic.exe"):
        if candidate.is_file():
            return str(candidate)
    return shutil.which("uic")


@pytest.mark.skipif(_uic() is None, reason="needs the uic compiler from PySide6")
def test_committed_templates_match_the_designer_files(tmp_path: Path) -> None:
    """Fails when a .ui file was edited without running ``src/UI/Compile.sh``."""
    stale: list[str] = []
    for ui in sorted((UI / "Designer").glob("*.ui")):
        built = tmp_path / f"{ui.stem}.py"
        subprocess.run([_uic(), "-g", "python", str(ui), "-o", str(built)], check=True, capture_output=True)
        patcher.patch(built)
        committed = (UI / "Templates" / built.name).read_text(encoding="utf-8")
        version = re.compile(r"^## Created by: .*$", re.MULTILINE)
        if version.sub("", built.read_text(encoding="utf-8")) != version.sub("", committed):
            stale.append(ui.name)
    assert stale == [], f"run src/UI/Compile.sh: {stale}"
