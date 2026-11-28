"""Global application configuration store.

``CONFIG`` is mutated in place and never rebound, so ``from ... import CONFIG``
stays valid everywhere. Persistence lives in ``ReadWrite``.
"""

from typing import Any

from src.Configuration.DataTypes.Window import Window

from .Profile import Profile

CONFIG_VERSION: int = 1

CONFIG: dict[str, Any] = {
    "version": CONFIG_VERSION,
    "windows": [],
    "profile": Profile(),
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
