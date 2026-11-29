"""Global keyboard shortcut using ``pynput``, usable while another application has focus."""

from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import QObject, Signal

log: logging.Logger = logging.getLogger(__name__)


class Hotkey(QObject):
    """One system-wide shortcut.

    The listener runs in its own thread; ``triggered`` is emitted through Qt, so
    connected slots run on the receiver's thread.

    Signals:
        triggered(): The shortcut was pressed.
    """

    triggered = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        """Create the hotkey (nothing registered yet).

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._listener: Optional[keyboard.GlobalHotKeys] = None
        self._current: str = ""

    @property
    def current(self) -> str:
        """The registered shortcut in ``pynput`` syntax, or an empty string."""
        return self._current

    def register(self, hotkey: str) -> Optional[str]:
        """Register ``hotkey``, replacing the previous one only if the new one works.

        Args:
            hotkey: Shortcut in ``pynput`` syntax, e.g. ``<ctrl>+<alt>+c``.

        Returns:
            None on success, otherwise an error message. On error the previous
            shortcut stays registered.
        """
        if hotkey == self._current and self._listener is not None:
            return None
        try:
            from pynput import keyboard
            keyboard.HotKey.parse(hotkey)
            listener: keyboard.GlobalHotKeys = keyboard.GlobalHotKeys({hotkey: self.triggered.emit})
            listener.start()
            listener.wait()
        except Exception as error:  # noqa: BLE001 - pynput raises backend specific errors
            log.error("Could not register hotkey %s: %s", hotkey, error)
            return f"Could not register the shortcut '{hotkey}': {error}"
        if not listener.running:
            return f"Could not register the shortcut '{hotkey}': the keyboard listener did not start."
        self.unregister()
        self._listener = listener
        self._current = hotkey
        return None

    def unregister(self) -> None:
        """Stop listening. Safe to call when nothing is registered."""
        if self._listener is not None:
            self._listener.stop()
        self._listener = None
        self._current = ""
