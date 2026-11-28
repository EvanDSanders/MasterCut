"""Main application window: a home grid of panels, each expandable to fill the window."""

from typing import Optional

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QWidget

from src.BackgroundDetection.Detection import Detection
from src.Configuration.Config import Config
from src.UI.Templates.MainWindow import Ui_MainWindow


class MainWindow(QMainWindow, Ui_MainWindow):
    """Main window built from the Designer template.

    At home all four panels show but are not interactive; clicking one expands it
    to fill the window, without its title label. The top bar ``BackMenu`` button
    or ``Esc`` dismisses it and returns home.
    """

    def __init__(self, detection: Optional[Detection] = None, parent: Optional[QWidget] = None) -> None:
        """Create the window and wire the panels.

        Args:
            detection: Optional detector. It feeds the recent windows list and is
                given the enabled window rules whenever they change.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self._detection: Optional[Detection] = detection
        self._expanded: Optional[QWidget] = None
        self._panels: list[tuple[QWidget, QLabel, QWidget]] = [
            (self.EditorPanel, self.EditorLabel, self.EditorWidget),
            (self.LibraryPanel, self.LibraryLabel, self.LibraryWidget),
            (self.AppConfigurePanel, self.AppConfigureLabel, self.AppConfigureWidget),
            (self.SettingsPanel, self.SettingsLabel, self.SettingsWidget),
        ]
        for panel, _label, _content in self._panels:
            panel.installEventFilter(self)
        policy = self.BackMenu.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.BackMenu.setSizePolicy(policy)
        self.BackMenu.clicked.connect(self.showHome)
        self.ToTray.clicked.connect(self.close)
        self.Exit.clicked.connect(QApplication.quit)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self).activated.connect(self.showHome)

        self.SettingsWidget.configLoaded.connect(self.AppConfigureWidget.reload)
        self.AppConfigureWidget.windowsChanged.connect(self._syncDetection)
        if detection is not None:
            detection.focusChanged.connect(self.AppConfigureWidget.addRecent)
            detection.windowFocused.connect(self.AppConfigureWidget.onWindowFocused)
            detection.windowUnfocused.connect(self.AppConfigureWidget.onWindowUnfocused)
        self._syncDetection()
        self.showHome()

    @property
    def expandedPanel(self) -> Optional[QWidget]:
        """The panel currently filling the window, or None at home."""
        return self._expanded

    def bringToFront(self) -> None:
        """Show, restore and focus the window."""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def showHome(self) -> None:
        """Show all panels with their labels in the grid and make them non-interactive."""
        self._expanded = None
        for panel, label, content in self._panels:
            panel.show()
            label.show()
            content.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            content.clearFocus()
        self.QuickActions.show()
        self.BackMenu.hide()

    def expand(self, panel: QWidget) -> None:
        """Make only the widget inside ``panel`` fill the window; hide everything else.

        Args:
            panel: One of the four panel containers.
        """
        self._expanded = panel
        for other, label, content in self._panels:
            visible: bool = other is panel
            other.setVisible(visible)
            label.hide()
            content.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not visible)
        self.QuickActions.hide()
        self.BackMenu.show()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Expand a panel when it is clicked at home.

        Args:
            watched: The object the event was sent to.
            event: The event.

        Returns:
            True if the event was consumed.
        """
        if (
            self._expanded is None
            and event.type() == QEvent.Type.MouseButtonPress
            and isinstance(watched, QWidget)
            and any(watched is panel for panel, _label, _content in self._panels)
        ):
            self.expand(watched)
            return True
        return super().eventFilter(watched, event)

    def _syncDetection(self) -> None:
        """Give the detector the currently enabled window rules."""
        if self._detection is not None:
            self._detection.setWindows(Config.getEnabledWindows())
