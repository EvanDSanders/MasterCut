"""Load and save ``CONFIG`` to disk as versioned JSON using Pydantic."""

import logging
import os
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.Configuration.Config.Config import CONFIG, CONFIG_VERSION, AudioRule
from src.Configuration.DataTypes.RecordingSettings import RecordingSettings
from src.Configuration.DataTypes.Window import Window

log: logging.Logger = logging.getLogger(__name__)

APP_DIR_NAME: str = "MasterCut"
FILE_NAME: str = "settings.json"


class ConfigFile(BaseModel):
    """On-disk schema of the configuration file.

    Attributes:
        version: Schema version.
        windows: Configured window rules.
        audio: Configured audio rules, in track order.
        settings: Recording, storage and hotkey settings.
    """

    model_config = ConfigDict(extra="ignore")

    version: int = CONFIG_VERSION
    windows: list[Window] = Field(default_factory=list)
    audio: list[AudioRule] = Field(default_factory=list)
    settings: RecordingSettings = Field(default_factory=RecordingSettings)


def getConfigPath() -> Path:
    """Return the settings file path for the current platform.

    Windows: ``%APPDATA%/MasterCut/settings.json``.
    Linux: ``$XDG_CONFIG_HOME`` or ``~/.config``, then ``MasterCut/settings.json``.
    """
    base: Path
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / APP_DIR_NAME / FILE_NAME


def save(path: Path | None = None) -> bool:
    """Atomically write ``CONFIG`` to disk.

    Args:
        path: Destination file; defaults to ``getConfigPath()``.

    Returns:
        True on success. On failure the previous file is left untouched.
    """
    target: Path = path or getConfigPath()
    tmp: Path = target.with_name(target.name + ".tmp")
    try:
        data: ConfigFile = ConfigFile(
            version=CONFIG["version"],
            windows=CONFIG["windows"],
            audio=CONFIG["audio"],
            settings=CONFIG["settings"],
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(data.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp, target)
    except (OSError, ValidationError) as exc:
        log.error("Could not save config to %s: %s", target, exc)
        tmp.unlink(missing_ok=True)
        return False
    return True


def load(path: Path | None = None) -> bool:
    """Read the config file into ``CONFIG`` in place.

    A missing file keeps defaults. An invalid or newer-version file is copied to
    ``<name>.bad`` and ``CONFIG`` keeps its last valid values.

    Args:
        path: Source file; defaults to ``getConfigPath()``.

    Returns:
        True if a file was read and applied.
    """
    source: Path = path or getConfigPath()
    if not source.is_file():
        return False
    try:
        data: ConfigFile = ConfigFile.model_validate_json(source.read_text(encoding="utf-8"))
        if data.version > CONFIG_VERSION:
            raise ValueError(f"unsupported config version {data.version}")
    except (OSError, ValueError, ValidationError) as exc:
        log.error("Could not load config from %s: %s", source, exc)
        try:
            os.replace(source, source.with_name(source.name + ".bad"))
        except OSError:
            pass
        return False
    CONFIG["version"] = data.version
    CONFIG["windows"] = data.windows
    CONFIG["audio"] = data.audio
    CONFIG["settings"] = data.settings
    return True
