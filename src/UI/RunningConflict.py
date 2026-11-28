"""Dialog shown when another MasterCut instance is already running."""

from enum import IntEnum
from typing import Optional

from PySide6.QtWidgets import QDialog, QWidget

from src.UI.Templates.RunningConflict import Ui_RunningConflict


class Choice(IntEnum):
    """What the user picked in the conflict dialog."""

    EXIT = 0
    KILL = 1
    OPEN_EXIT = 2


class RunningConflict(QDialog, Ui_RunningConflict):
    """Asks whether to kill the other instance, exit, or open the other and exit.

    Closing the dialog any other way counts as ``Choice.EXIT``.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the dialog and connect its buttons.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self.setWindowTitle("MasterCut")
        self.Kill.clicked.connect(lambda: self.done(Choice.KILL))
        self.Exit.clicked.connect(lambda: self.done(Choice.EXIT))
        self.OpenExit.clicked.connect(lambda: self.done(Choice.OPEN_EXIT))

    def ask(self) -> Choice:
        """Show the dialog modally.

        Returns:
            The user's choice.
        """
        result: int = self.exec()
        return Choice(result) if result in iter(Choice) else Choice.EXIT
