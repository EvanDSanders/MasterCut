"""The style sheet builder and the idle / recording tint."""

import pytest
from PySide6.QtWidgets import QApplication

from src.Configuration.Config import Config
from src.UI.Common import Theme


@pytest.fixture(autouse=True)
def _clean_sheet(qtbot):
    yield
    QApplication.instance().setStyleSheet("")
    Theme._applied = None


def test_style_sheet_has_a_rule_for_every_widget_type_and_the_generic_one_first() -> None:
    sheet = Theme.loadStyleSheet()
    generic = Theme._loadCss(Theme.THEME_DIR / "QWidget.css.py")
    assert sheet.startswith(generic)
    for selector in ("QPushButton", "QComboBox", "QLabel", "QLineEdit", "QCheckBox", "QScrollBar", "QDialog", "QMainWindow", "QAbstractSpinBox"):
        assert selector in sheet


def test_the_background_rules_are_the_window_and_the_central_widget() -> None:
    css = Theme._backgroundCss()
    assert "QMainWindow" in css and "QWidget#centralwidget" in css and "QPushButton" not in css


CSS = (
    "QWidget { background-color: rgb(128, 128, 128); color: rgb(200, 200, 200); "
    "border: 1px solid rgba(255,255,255,40); }\n"
    "QLabel { background: rgb(10, 20, 30); }\n"
)


def test_neutral_colours_are_tinted_and_the_rest_left_alone() -> None:
    tinted = Theme.tintNeutrals(CSS, hue=0.5, saturation=1.0, valueScale=1.0)
    assert "background-color: rgb(0, 128, 128)" in tinted
    assert "color: rgb(200, 200, 200)" in tinted
    assert "rgba(0, 255, 255,40)" in tinted
    assert "rgb(10, 20, 30)" in tinted


def test_zero_saturation_keeps_the_grey_and_brightness_is_capped() -> None:
    assert "background-color: rgb(128, 128, 128)" in Theme.tintNeutrals(CSS, 0.5, 0.0, 1.0)
    capped = Theme.tintNeutrals("QLabel { background: rgb(200, 200, 200); }", 0.0, 1.0, 2.0)
    assert "rgb(255, 0, 0)" in capped


def test_red_hue_tints_toward_red() -> None:
    assert "rgb(128, 0, 0)" in Theme.tintNeutrals("QLabel { background: rgb(128, 128, 128); }", Theme.RECORDING_HUE, 1.0, 1.0)


@pytest.mark.parametrize("mode", ["full", "simplified", "off", "qt_original"])
def test_the_four_modes(mode: str) -> None:
    Config.getSettings().theme_mode = mode
    idle, recording = Theme.bakeStyleSheets()
    base = Theme.loadStyleSheet()
    if mode == "qt_original":
        assert (idle, recording) == ("", "")
    elif mode == "off":
        assert idle == recording == base
    elif mode == "simplified":
        assert idle.startswith(base) and recording.startswith(base) and idle != recording and len(idle) > len(base)
    else:
        assert idle != recording and idle != base and recording != base


def test_changed_tint_settings_bake_a_new_sheet() -> None:
    before = Theme.bakeStyleSheets()
    Config.getSettings().tint_saturation = 0.9
    after = Theme.bakeStyleSheets()
    assert after[0] == before[0] and after[1] != before[1]


def test_set_recording_theme_applies_and_is_idempotent(monkeypatch) -> None:
    app = QApplication.instance()
    idle, recording = Theme.bakeStyleSheets()
    Theme.setRecordingTheme(True)
    assert app.styleSheet() == recording
    calls = []
    real = app.setStyleSheet
    monkeypatch.setattr(app, "setStyleSheet", lambda text: (calls.append(text), real(text)))
    Theme.setRecordingTheme(True)
    assert calls == []
    Theme.setRecordingTheme(False)
    assert app.styleSheet() == idle and len(calls) == 1


def test_none_keeps_the_current_theme_but_picks_up_new_settings() -> None:
    app = QApplication.instance()
    Theme.setRecordingTheme(True)
    Config.getSettings().tint_saturation = 0.3
    Theme.setRecordingTheme(None)
    assert app.styleSheet() == Theme.bakeStyleSheets()[1]


def test_none_starts_idle() -> None:
    Theme.setRecordingTheme(None)
    assert QApplication.instance().styleSheet() == Theme.bakeStyleSheets()[0]


def test_icons_differ_between_idle_and_recording() -> None:
    idle, recording = Theme.loadIcon(), Theme.loadIcon(recording=True)
    assert not idle.isNull() and not recording.isNull()
    assert idle.pixmap(32, 32).toImage() != recording.pixmap(32, 32).toImage()
