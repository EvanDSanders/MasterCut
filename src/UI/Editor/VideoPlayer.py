"""Placeholder for the editor VideoPlayer widget."""

from typing import Optional

from PySide6.QtWidgets import QWidget


class VideoPlayer(QWidget):
    """Stub widget promoted in Editor.ui; behaviour is added later."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the widget.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
