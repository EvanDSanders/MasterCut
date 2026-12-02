"""Validated recording, storage and hotkey settings."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RAM_CHOICES_MB: tuple[int, ...] = (1024, 2048, 4096)
HEIGHT_CHOICES: tuple[int, ...] = (720, 1080)
FPS_CHOICES: tuple[int, ...] = (30, 60)
BITRATE_CHOICES_MBPS: tuple[int, ...] = (4, 8, 12)
THUMBNAIL_CHOICES: tuple[int, ...] = (240, 360, 480, 720, 1080)
CLIP_DURATION_CHOICES_S: tuple[int, ...] = (15, 30, 60, 180)
AUDIO_TIMING_CHOICES: tuple[str, ...] = ("wallclock", "samples")
THEME_CHOICES: tuple[str, ...] = ("full", "simplified", "off", "qt_original")
HISTORY_MAX_S: int = 7200
"""Largest rolling history: two hours."""

DEFAULT_STORAGE_ROOT: Path = Path.home() / "Videos" / "MasterCut"
"""Default folder holding ``Buffer/`` and ``Clips/``."""


class RecordingSettings(BaseModel):
    """Everything configurable about recording that is not a window or audio rule.

    Attributes:
        ram_limit_mb: Memory budget for the capture pipeline, in MB.
        height: Output height in pixels (width follows the source aspect ratio).
        fps: Capture frame rate.
        bitrate_mbps: Nominal video bitrate in Mb/s.
        thumbnail_height: Height of a clip's thumbnail in pixels. A video that is shorter keeps its own height.
        theme_mode: UI theme: ``full`` is the app theme tinted by state, ``simplified`` the untinted app theme with
            only the window background tinted, ``off`` the untinted app theme, ``qt_original`` no app theme (Qt's own look).
        tint_saturation: Saturation of the red that replaces gray and white in the UI while recording (0 = no tint).
        tint_value: Brightness factor of the tinted colours while recording (1 = unchanged).
        idle_tint_saturation: Saturation of the cyan that replaces gray and white in the UI while idle (0 = no tint).
        idle_tint_value: Brightness factor of the tinted colours while idle (1 = unchanged).
        clip_duration_s: Length of a saved clip, in seconds.
        clip_delay_s: Seconds to wait after Take Clip before the clip is cut.
        history_s: Seconds of rolling buffer kept on disk.
        chunk_s: Length of one buffer chunk, in seconds (1-5).
        audio_timing: How audio is timestamped for the encoder: ``wallclock`` (time each pipe read arrives) or
            ``samples`` (sample count; use if recorded audio is chopped into bursts).
        audio_check_s: Seconds between audio device rescans while recording.
        storage_root: Folder holding ``Buffer/`` and ``Clips/``.
        hotkey: Global Take Clip shortcut in ``pynput`` syntax, e.g. ``<ctrl>+<alt>+c``.
        monitoring_enabled: Whether automatic recording is armed (the MasterCut Enabled checkbox).
        display_mode: AppConfigure layout: 0 Windows, 1 Audio, 2 Split View, 3 Scroll View.
    """

    model_config = ConfigDict(extra="ignore", validate_assignment=True)

    ram_limit_mb: Literal[1024, 2048, 4096] = 2048
    height: Literal[720, 1080] = 1080
    fps: Literal[30, 60] = 30
    bitrate_mbps: Literal[4, 8, 12] = 8
    thumbnail_height: Literal[240, 360, 480, 720, 1080] = 480
    theme_mode: Literal["full", "simplified", "off", "qt_original"] = "full"
    tint_saturation: float = Field(default=0.6, ge=0.0, le=1.0)
    tint_value: float = Field(default=1.7, ge=0.0, le=2.0)
    idle_tint_saturation: float = Field(default=0.2, ge=0.0, le=1.0)
    idle_tint_value: float = Field(default=1.1, ge=0.0, le=2.0)
    clip_duration_s: Literal[15, 30, 60, 180] = 30
    clip_delay_s: int = Field(default=0, ge=0, le=60)
    history_s: int = Field(default=3600, ge=60, le=HISTORY_MAX_S)
    chunk_s: int = Field(default=2, ge=1, le=5)
    audio_timing: Literal["wallclock", "samples"] = "wallclock"
    audio_check_s: int = Field(default=5, ge=1, le=60)
    storage_root: Path = DEFAULT_STORAGE_ROOT
    hotkey: str = Field(default="<ctrl>+<alt>+c", min_length=1)
    monitoring_enabled: bool = False
    display_mode: Literal[0, 1, 2, 3] = 0

    @property
    def bufferDir(self) -> Path:
        """Folder of rolling buffer chunks: ``<storage_root>/Buffer``."""
        return self.storage_root / "Buffer"

    @property
    def appClipsDir(self) -> Path:
        """Folder of captured clips by game: ``<storage_root>/Clips/Apps``."""
        return self.storage_root / "Clips" / "Apps"

    @property
    def exportDir(self) -> Path:
        """Folder of user exports: ``<storage_root>/Clips/Exports``."""
        return self.storage_root / "Clips" / "Exports"
