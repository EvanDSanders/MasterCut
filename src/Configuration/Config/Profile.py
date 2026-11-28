"""Portable recording preferences. Runtime window IDs are never stored here."""
import os
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator


def state_dir():
    if sys.platform == "win32":
        return Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData/Local") / "MasterCut/State"
    return Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") / "MasterCut"


def default_cache():
    if sys.platform == "win32":
        return state_dir().parent / "Cache"
    return Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "MasterCut"


class Profile(BaseModel):
    history_minutes: int = Field(60, ge=1, le=120)
    clip_seconds: Literal[15, 30, 60, 180] = 30
    height: Literal[720, 1080] = 720
    fps: Literal[30, 60] = 30
    mbps: Literal[4, 8, 12] = 8
    memory_gb: Literal[1, 2, 4] = 4
    audio: Literal["off", "game", "system"] = "off"
    microphone: str = ""  # DirectShow device name on Windows, Pulse source on X11
    hotkey: Literal["Ctrl+Alt+S", "Ctrl+Alt+F9", "Ctrl+Alt+F10"] = "Ctrl+Alt+S"
    media_root: Path = Field(default_factory=lambda: Path.home() / "Videos/MasterCut")
    cache_root: Path = Field(default_factory=default_cache)

    @model_validator(mode="after")
    def validate_profile(self):
        if self.history_minutes * 60 < self.clip_seconds:
            raise ValueError("History must cover the replay length.")
        if not self.media_root.is_absolute() or not self.cache_root.is_absolute():
            raise ValueError("Media and buffer folders must be absolute paths.")
        return self

    def estimated_bytes(self, seconds):
        tracks = int(self.audio != "off") + bool(self.microphone)
        return int((self.mbps * 1_000_000 / 8 + tracks * 48000 * 4) * seconds)

    @property
    def disk_reserve(self):
        return max(512 * 1024**2, 2 * self.estimated_bytes(self.clip_seconds))
