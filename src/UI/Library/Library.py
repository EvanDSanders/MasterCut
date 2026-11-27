"""Clip library panel."""

from typing import Optional

from PySide6.QtWidgets import QWidget

from src.UI.Templates.Library import Ui_Library


class Library(QWidget, Ui_Library):
    """Library panel built from the Designer template."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the panel.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
