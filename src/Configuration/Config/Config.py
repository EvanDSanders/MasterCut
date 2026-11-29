"""Global application configuration store.

``CONFIG`` is mutated in place and never rebound, so ``from ... import CONFIG``
stays valid everywhere. Persistence lives in ``ReadWrite``.
"""

from typing import Annotated, Any, Union

from pydantic import Field

from src.Configuration.DataTypes.AudioDevice import AudioDevice
from src.Configuration.DataTypes.AudioInput import AudioInput
from src.Configuration.DataTypes.AudioOutput import AudioOutput
from src.Configuration.DataTypes.RecordingSettings import RecordingSettings
from src.Configuration.DataTypes.Window import Window

AudioRule = Annotated[Union[AudioInput, AudioOutput], Field(discriminator="type")]
"""Either audio rule type, told apart on disk by its ``type`` tag."""

CONFIG_VERSION: int = 1

CONFIG: dict[str, Any] = {
    "version": CONFIG_VERSION,
    "windows": [],
    "audio": [],
    "settings": RecordingSettings(),
}


def getWindows() -> list[Window]:
    """Return the live list of configured window rules (not a copy)."""
    windows: list[Window] = CONFIG["windows"]
    return windows


def getEnabledWindows() -> list[Window]:
    """Return the configured window rules that are enabled."""
    return [w for w in getWindows() if w.enabled]


def addWindow(window: Window) -> None:
    """Append a window rule to the configuration.

    Args:
        window: The rule to add.
    """
    getWindows().append(window)


def removeWindow(window: Window) -> bool:
    """Remove a window rule by identity (equal-valued rules are distinct).

    Args:
        window: The exact rule object to remove.

    Returns:
        True if it was found and removed.
    """
    windows: list[Window] = getWindows()
    for i, w in enumerate(windows):
        if w is window:
            del windows[i]
            return True
    return False


def getAudioDevices() -> list[AudioDevice]:
    """Return the live list of configured audio rules (not a copy).

    The order is the audio track order of recordings, so it is never re-sorted.
    """
    devices: list[AudioDevice] = CONFIG["audio"]
    return devices


def getEnabledAudioDevices() -> list[AudioDevice]:
    """Return the configured audio rules that are enabled."""
    return [d for d in getAudioDevices() if d.enabled]


def addAudioDevice(device: AudioDevice) -> None:
    """Append an audio rule to the configuration.

    Args:
        device: The rule to add.
    """
    getAudioDevices().append(device)


def removeAudioDevice(device: AudioDevice) -> bool:
    """Remove an audio rule by identity (equal-valued rules are distinct).

    Args:
        device: The exact rule object to remove.

    Returns:
        True if it was found and removed.
    """
    devices: list[AudioDevice] = getAudioDevices()
    for i, d in enumerate(devices):
        if d is device:
            del devices[i]
            return True
    return False


def getSettings() -> RecordingSettings:
    """Return the live recording settings (not a copy)."""
    settings: RecordingSettings = CONFIG["settings"]
    return settings
