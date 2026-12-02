"""Recording settings: quality, clip length, memory budget and hotkey."""

from typing import Any, Callable, Optional, Sequence

from PySide6.QtCore import Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QFormLayout, QKeySequenceEdit, QSpinBox, QWidget
from pydantic import ValidationError

from src.Configuration.Config import Config
from src.Configuration.DataTypes.RecordingSettings import (
    AUDIO_TIMING_CHOICES,
    BITRATE_CHOICES_MBPS,
    CLIP_DURATION_CHOICES_S,
    FPS_CHOICES,
    HEIGHT_CHOICES,
    RAM_CHOICES_MB,
    THEME_CHOICES,
    THUMBNAIL_CHOICES,
    RecordingSettings,
)

_MODIFIERS: dict[str, str] = {"ctrl": "<ctrl>", "alt": "<alt>", "shift": "<shift>", "meta": "<cmd>"}
_QT_FROM_PYNPUT: dict[str, str] = {"<cmd>": "Meta", "<enter>": "Return", "<esc>": "Escape"}
_PYNPUT_FROM_QT: dict[str, str] = {"return": "<enter>", "escape": "<esc>", "del": "<delete>", "ins": "<insert>"}


def qtToPynput(sequence: str) -> str:
    """Convert a Qt shortcut string to ``pynput`` hotkey syntax.

    Args:
        sequence: Qt portable text such as ``Ctrl+Alt+C``. Only the first chord is used.

    Returns:
        The ``pynput`` form, e.g. ``<ctrl>+<alt>+c``, or an empty string if empty.
    """
    parts: list[str] = [p for p in sequence.split(",")[0].split("+") if p]
    if sequence.split(",")[0].endswith("++"):
        parts.append("+")
    converted: list[str] = []
    for part in parts:
        lower: str = part.lower()
        if lower in _MODIFIERS:
            converted.append(_MODIFIERS[lower])
        elif len(part) == 1:
            converted.append(lower)
        else:
            converted.append(_PYNPUT_FROM_QT.get(lower, f"<{lower}>"))
    return "+".join(converted)


def pynputToQt(hotkey: str) -> str:
    """Convert a ``pynput`` hotkey string to Qt shortcut text.

    Args:
        hotkey: Hotkey such as ``<ctrl>+<alt>+c``.

    Returns:
        Qt portable text such as ``Ctrl+Alt+C``.
    """
    parts: list[str] = []
    for part in hotkey.split("+"):
        if part in _QT_FROM_PYNPUT:
            parts.append(_QT_FROM_PYNPUT[part])
        elif part.startswith("<") and part.endswith(">"):
            parts.append(part[1:-1].capitalize() if not part[1:-1].startswith("f") else part[1:-1].upper())
        else:
            parts.append(part.upper())
    return "+".join(parts)


class Recording(QWidget):
    """Form for the recording options in ``RecordingSettings``.

    Each valid change is applied to ``CONFIG`` at once and announced.

    Signals:
        changed: A setting was changed by the user.
    """

    changed = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the form from the current settings.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        form: QFormLayout = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        self.Ram: QComboBox = self._choice(form, "RAM limit", RAM_CHOICES_MB, "ram_limit_mb", lambda v: f"{v // 1024} GB")
        self.Height: QComboBox = self._choice(form, "Resolution", HEIGHT_CHOICES, "height", lambda v: f"{v}p")
        self.Fps: QComboBox = self._choice(form, "Frame rate", FPS_CHOICES, "fps", lambda v: f"{v} fps")
        self.Bitrate: QComboBox = self._choice(form, "Video bitrate", BITRATE_CHOICES_MBPS, "bitrate_mbps", lambda v: f"{v} Mb/s")
        self.Thumbnail: QComboBox = self._choice(form, "Thumbnail quality", THUMBNAIL_CHOICES, "thumbnail_height", lambda v: f"{v}p")
        self.Thumbnail.setToolTip("Thumbnails are never scaled up: a shorter video keeps its own height.")
        self.ClipDuration: QComboBox = self._choice(
            form, "Clip duration", CLIP_DURATION_CHOICES_S, "clip_duration_s", lambda v: f"{v} s" if v < 60 else f"{v // 60} min"
        )
        self.ClipDelay: QSpinBox = self._spin(form, "Clip delay (s)", "clip_delay_s", 0, 60)
        self.AudioTiming: QComboBox = self._choice(
            form, "Audio timing", AUDIO_TIMING_CHOICES, "audio_timing", {"wallclock": "Wall clock", "samples": "Sample count"}.get
        )
        self.AudioTiming.setToolTip("Use Sample count if recorded audio plays in short bursts. Applies on the next recording.")
        self.AudioCheck: QSpinBox = self._spin(form, "Audio recheck (s)", "audio_check_s", 1, 60)
        self.Theme: QComboBox = self._choice(
            form, "Theme", THEME_CHOICES, "theme_mode", {"full": "Full", "simplified": "Simplified", "off": "Off", "qt_original": "Qt Original"}.get
        )
        self.Theme.setToolTip("Full tints the whole app theme by recording state, Simplified only the window background, Off tints nothing, Qt Original uses no app theme.")
        self.IdleTintSaturation: QDoubleSpinBox = self._dspin(form, "Idle tint saturation", "idle_tint_saturation")
        self.IdleTintValue: QDoubleSpinBox = self._dspin(form, "Idle tint brightness", "idle_tint_value")
        self.TintSaturation: QDoubleSpinBox = self._dspin(form, "Recording tint saturation", "tint_saturation")
        self.TintValue: QDoubleSpinBox = self._dspin(form, "Recording tint brightness", "tint_value")
        self.Hotkey: QKeySequenceEdit = QKeySequenceEdit(self)
        self.Hotkey.setMaximumSequenceLength(1)
        self.Hotkey.setToolTip("Global shortcut that takes a clip.")
        self.Hotkey.editingFinished.connect(self._onHotkey)
        form.addRow("Take Clip hotkey", self.Hotkey)
        self.reload()

    def reload(self) -> None:
        """Show the current ``CONFIG`` values without emitting ``changed``."""
        settings: RecordingSettings = Config.getSettings()
        for combo, field in (
            (self.Ram, "ram_limit_mb"),
            (self.Height, "height"),
            (self.Fps, "fps"),
            (self.Bitrate, "bitrate_mbps"),
            (self.AudioTiming, "audio_timing"),
            (self.Thumbnail, "thumbnail_height"),
            (self.ClipDuration, "clip_duration_s"),
            (self.Theme, "theme_mode"),
        ):
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(getattr(settings, field))))
            combo.blockSignals(False)
        for spin, field in (
            (self.ClipDelay, "clip_delay_s"),
            (self.AudioCheck, "audio_check_s"),
            (self.IdleTintSaturation, "idle_tint_saturation"),
            (self.IdleTintValue, "idle_tint_value"),
            (self.TintSaturation, "tint_saturation"),
            (self.TintValue, "tint_value"),
        ):
            spin.blockSignals(True)
            spin.setValue(getattr(settings, field))
            spin.blockSignals(False)
        self.Hotkey.blockSignals(True)
        self.Hotkey.setKeySequence(QKeySequence(pynputToQt(settings.hotkey)))
        self.Hotkey.blockSignals(False)

    def _choice(
        self, form: QFormLayout, label: str, values: Sequence[Any], field: str, fmt: Callable[[Any], str]
    ) -> QComboBox:
        """Add a combo box for a fixed set of integer choices.

        Args:
            form: Layout to add the row to.
            label: Row label.
            values: Allowed values.
            field: ``RecordingSettings`` field to edit.
            fmt: Value to display text.

        Returns:
            The combo box.
        """
        combo: QComboBox = QComboBox(self)
        for value in values:
            combo.addItem(fmt(value), value)
        combo.currentIndexChanged.connect(lambda _i, c=combo, f=field: self._apply(f, c.currentData()))
        form.addRow(label, combo)
        return combo

    def _spin(self, form: QFormLayout, label: str, field: str, low: int, high: int) -> QSpinBox:
        """Add a spin box for an integer range.

        Args:
            form: Layout to add the row to.
            label: Row label.
            field: ``RecordingSettings`` field to edit.
            low: Minimum value.
            high: Maximum value.

        Returns:
            The spin box.
        """
        spin: QSpinBox = QSpinBox(self)
        spin.setRange(low, high)
        spin.valueChanged.connect(lambda v, f=field: self._apply(f, v))
        form.addRow(label, spin)
        return spin

    def _dspin(self, form: QFormLayout, label: str, field: str) -> QDoubleSpinBox:
        """Add a spin box for a decimal setting; its range is the one the setting validates against.

        Args:
            form: Layout to add the row to.
            label: Row label.
            field: ``RecordingSettings`` field to edit.

        Returns:
            The spin box.
        """
        metadata = RecordingSettings.model_fields[field].metadata
        low: float = next(item.ge for item in metadata if hasattr(item, "ge"))
        high: float = next(item.le for item in metadata if hasattr(item, "le"))
        spin: QDoubleSpinBox = QDoubleSpinBox(self)
        spin.setRange(low, high)
        spin.setSingleStep(0.05)
        spin.setDecimals(2)
        spin.valueChanged.connect(lambda v, f=field: self._apply(f, v))
        form.addRow(label, spin)
        return spin

    def _onHotkey(self) -> None:
        """Apply the entered hotkey; an empty entry restores the current one."""
        hotkey: str = qtToPynput(self.Hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText))
        if hotkey:
            self._apply("hotkey", hotkey)
        else:
            self.reload()

    def _apply(self, field: str, value: object) -> None:
        """Validate and store one setting, then announce it.

        Args:
            field: ``RecordingSettings`` field name.
            value: New value.
        """
        try:
            setattr(Config.getSettings(), field, value)
        except ValidationError:
            self.reload()
            return
        self.changed.emit()
