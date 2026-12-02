"""RecordingSettings: defaults, validation and derived folders."""

from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from src.Configuration.DataTypes import RecordingSettings as module
from src.Configuration.DataTypes.RecordingSettings import RecordingSettings


def test_defaults() -> None:
    settings = RecordingSettings()
    assert (settings.height, settings.fps, settings.bitrate_mbps) == (1080, 30, 8)
    assert (settings.clip_duration_s, settings.chunk_s, settings.history_s) == (30, 2, 3600)
    assert settings.hotkey == "<ctrl>+<alt>+c"
    assert settings.monitoring_enabled is False
    assert settings.audio_timing == "wallclock"


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("ram_limit_mb", 3000), ("height", 480), ("fps", 24), ("bitrate_mbps", 5), ("thumbnail_height", 100),
        ("clip_duration_s", 45), ("theme_mode", "neon"), ("audio_timing", "sometimes"), ("display_mode", 4),
        ("clip_delay_s", -1), ("clip_delay_s", 61), ("history_s", 59), ("history_s", 7201),
        ("chunk_s", 0), ("chunk_s", 6), ("audio_check_s", 0), ("tint_saturation", 1.1), ("tint_value", 2.1),
        ("idle_tint_saturation", -0.1), ("hotkey", ""),
    ],
)
def test_out_of_range_values_are_rejected(field, bad) -> None:
    with pytest.raises(ValidationError):
        RecordingSettings(**{field: bad})
    settings = RecordingSettings()
    with pytest.raises(ValidationError):
        setattr(settings, field, bad)


@pytest.mark.parametrize(
    ("field", "good"),
    [("history_s", 60), ("history_s", 7200), ("clip_delay_s", 60), ("chunk_s", 5), ("tint_value", 0.0), ("display_mode", 3)],
)
def test_boundaries_are_accepted(field, good) -> None:
    assert getattr(RecordingSettings(**{field: good}), field) == good


def test_derived_folders(tmp_path: Path) -> None:
    settings = RecordingSettings(storage_root=tmp_path)
    assert settings.bufferDir == tmp_path / "Buffer"
    assert settings.appClipsDir == tmp_path / "Clips" / "Apps"
    assert settings.exportDir == tmp_path / "Clips" / "Exports"


def test_unknown_keys_are_ignored() -> None:
    assert RecordingSettings.model_validate({"fps": 60, "from_the_future": 1}).fps == 60


def test_copies_are_independent() -> None:
    first = RecordingSettings()
    second = first.model_copy()
    second.fps = 60
    assert first.fps == 30


def test_json_round_trip(tmp_path: Path) -> None:
    settings = RecordingSettings(storage_root=tmp_path, fps=60, hotkey="<ctrl>+x")
    assert RecordingSettings.model_validate_json(settings.model_dump_json()) == settings


@pytest.mark.parametrize(
    ("field", "choices"),
    [
        ("ram_limit_mb", module.RAM_CHOICES_MB), ("height", module.HEIGHT_CHOICES), ("fps", module.FPS_CHOICES),
        ("bitrate_mbps", module.BITRATE_CHOICES_MBPS), ("thumbnail_height", module.THUMBNAIL_CHOICES),
        ("clip_duration_s", module.CLIP_DURATION_CHOICES_S), ("audio_timing", module.AUDIO_TIMING_CHOICES),
        ("theme_mode", module.THEME_CHOICES),
    ],
)
def test_choice_tuples_match_the_field_literals(field, choices) -> None:
    """The settings UI builds its combo boxes from the tuples, so they must not drift from the validation."""
    assert get_args(RecordingSettings.model_fields[field].annotation) == tuple(choices)
