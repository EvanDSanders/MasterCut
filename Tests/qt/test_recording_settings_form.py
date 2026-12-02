"""The Recording form: hotkey converters and every setting it edits."""

import pytest
from PySide6.QtGui import QKeySequence

from src.Configuration.Config import Config
from src.Configuration.DataTypes.RecordingSettings import RecordingSettings
from src.UI.Settings.Recording import Recording, pynputToQt, qtToPynput


@pytest.mark.parametrize(
    ("qt", "pynput"),
    [
        ("Ctrl+Alt+C", "<ctrl>+<alt>+c"),
        ("Ctrl+Shift+F5", "<ctrl>+<shift>+<f5>"),
        ("Meta+X", "<cmd>+x"),
        ("Return", "<enter>"),
        ("Esc", "<esc>"),
        ("Del", "<delete>"),
        ("Ins", "<insert>"),
        ("Space", "<space>"),
        ("Alt+Up", "<alt>+<up>"),
        ("Ctrl+A, Ctrl+B", "<ctrl>+a"),
        ("Ctrl++", "<ctrl>++"),
        ("", ""),
    ],
)
def test_qt_to_pynput(qt: str, pynput: str) -> None:
    assert qtToPynput(qt) == pynput


@pytest.mark.parametrize(
    ("pynput", "qt"),
    [
        ("<ctrl>+<alt>+c", "Ctrl+Alt+C"),
        ("<cmd>+x", "Meta+X"),
        ("<enter>", "Return"),
        ("<esc>", "Escape"),
        ("<f5>", "F5"),
        ("<ctrl>+<f12>", "Ctrl+F12"),
        ("<delete>", "Delete"),
    ],
)
def test_pynput_to_qt(pynput: str, qt: str) -> None:
    assert pynputToQt(pynput) == qt


@pytest.mark.parametrize("hotkey", ["<ctrl>+<alt>+c", "<shift>+<f12>", "<cmd>+x", "<ctrl>+<enter>", "<ctrl>+<esc>", "<alt>+<space>"])
def test_hotkey_round_trip(hotkey: str) -> None:
    assert qtToPynput(pynputToQt(hotkey)) == hotkey


@pytest.fixture
def form(qtbot):
    widget = Recording()
    qtbot.addWidget(widget)
    changed: list[int] = []
    widget.changed.connect(lambda: changed.append(1))
    widget.seen = changed
    return widget


def test_the_form_shows_the_current_settings(form) -> None:
    settings = Config.getSettings()
    assert form.Ram.currentData() == settings.ram_limit_mb and form.Ram.currentText() == "2 GB"
    assert form.Height.currentText() == "1080p" and form.Fps.currentText() == "30 fps" and form.Bitrate.currentText() == "8 Mb/s"
    assert form.ClipDuration.currentText() == "30 s"
    assert form.AudioTiming.currentText() == "Wall clock" and form.Theme.currentText() == "Full"
    assert form.TintValue.value() == settings.tint_value
    assert form.Hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText) == "Ctrl+Alt+C"


def test_clip_duration_labels_switch_to_minutes(form) -> None:
    assert [form.ClipDuration.itemText(i) for i in range(form.ClipDuration.count())] == ["15 s", "30 s", "1 min", "3 min"]


@pytest.mark.parametrize(
    ("widget", "field", "value"),
    [
        ("Ram", "ram_limit_mb", 4096), ("Height", "height", 720), ("Fps", "fps", 60), ("Bitrate", "bitrate_mbps", 12),
        ("Thumbnail", "thumbnail_height", 240), ("ClipDuration", "clip_duration_s", 180),
        ("AudioTiming", "audio_timing", "samples"), ("Theme", "theme_mode", "simplified"),
    ],
)
def test_choosing_a_combo_item_updates_the_settings(form, widget, field, value) -> None:
    combo = getattr(form, widget)
    combo.setCurrentIndex(combo.findData(value))
    assert getattr(Config.getSettings(), field) == value
    assert form.seen == [1]


@pytest.mark.parametrize(
    ("widget", "field", "value"),
    [
        ("ClipDelay", "clip_delay_s", 12), ("AudioCheck", "audio_check_s", 9), ("IdleTintSaturation", "idle_tint_saturation", 0.5),
        ("IdleTintValue", "idle_tint_value", 1.5), ("TintSaturation", "tint_saturation", 0.25), ("TintValue", "tint_value", 0.75),
    ],
)
def test_changing_a_spin_box_updates_the_settings(form, widget, field, value) -> None:
    getattr(form, widget).setValue(value)
    assert getattr(Config.getSettings(), field) == pytest.approx(value)
    assert form.seen == [1]


@pytest.mark.parametrize(
    ("widget", "field"),
    [("TintSaturation", "tint_saturation"), ("TintValue", "tint_value"), ("IdleTintSaturation", "idle_tint_saturation"), ("IdleTintValue", "idle_tint_value")],
)
def test_decimal_spin_ranges_come_from_the_model(form, widget, field) -> None:
    spin = getattr(form, widget)
    metadata = RecordingSettings.model_fields[field].metadata
    assert spin.minimum() == next(m.ge for m in metadata if hasattr(m, "ge"))
    assert spin.maximum() == next(m.le for m in metadata if hasattr(m, "le"))


def test_a_value_the_model_rejects_is_reverted_without_a_signal(form) -> None:
    form.Fps.setCurrentIndex(form.Fps.findData(60))
    form.seen.clear()
    form._apply("fps", 24)
    assert Config.getSettings().fps == 60 and form.Fps.currentData() == 60 and form.seen == []


def test_reload_shows_the_settings_silently(form) -> None:
    settings = Config.getSettings()
    settings.fps, settings.clip_delay_s, settings.hotkey = 60, 7, "<ctrl>+<shift>+k"
    form.reload()
    assert form.Fps.currentData() == 60 and form.ClipDelay.value() == 7
    assert form.Hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText) == "Ctrl+Shift+K"
    assert form.seen == []


def test_entering_a_hotkey_stores_it_in_pynput_syntax(form) -> None:
    form.Hotkey.setKeySequence(QKeySequence("Ctrl+Shift+K"))
    form.Hotkey.editingFinished.emit()
    assert Config.getSettings().hotkey == "<ctrl>+<shift>+k" and form.seen == [1]


def test_clearing_the_hotkey_restores_the_current_one(form) -> None:
    form.Hotkey.setKeySequence(QKeySequence())
    form.Hotkey.editingFinished.emit()
    assert Config.getSettings().hotkey == "<ctrl>+<alt>+c" and form.seen == []
    assert form.Hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText) == "Ctrl+Alt+C"
