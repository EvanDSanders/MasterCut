"""Main application window: a home grid of panels, each expandable to fill the window."""

import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, QObject, QProcess, QProcessEnvironment, QRect, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QHideEvent, QIcon, QKeySequence, QMouseEvent, QShortcut, QShowEvent, QWheelEvent
from PySide6.QtWidgets import QApplication, QDialog, QGraphicsOpacityEffect, QLabel, QMainWindow, QMessageBox, QPushButton, QSizePolicy, QSystemTrayIcon, QWidget

from src.BackgroundDetection.AudioDetection import AudioDetection
from src.BackgroundDetection.Detection import Detection
from src.Configuration.Config import Config, ReadWrite
from src.Media.ClipInfo import ClipInfo
from src.Recorder.RecordingService import DESKTOP_GAME, RecordingService
from src.System.Hotkey import Hotkey
from src.UI.Common.Theme import loadIcon, setRecordingTheme
from src.UI.PickWindow import PickResult, PickWindow
from src.UI.Templates.MainWindow import Ui_MainWindow


HYPER_CHESS_APP_ID: int = 3830210
BABA_APP_ID: int = 736260

LOGO_MARGINS: tuple[int, int, int, int] = (235, 430, 235, 20)
"""How far (left, top, right, bottom) the logo draws outside its layout slot."""


class MainWindow(QMainWindow, Ui_MainWindow):
    """Main window built from the Designer template.

    At home all four panels show but are not interactive; clicking one expands it
    to fill the window, without its title label. The top bar ``BackMenu`` button
    or ``Esc`` dismisses it and returns home.
    """

    def __init__(
        self,
        detection: Optional[Detection] = None,
        service: Optional[RecordingService] = None,
        audio: Optional[AudioDetection] = None,
        hotkey: Optional[Hotkey] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Create the window and wire the panels.

        Args:
            detection: Optional detector. It feeds the recent windows list and is
                given the enabled window rules whenever they change.
            service: Optional recording service driven by the Quick Actions and
                reflected in the status label.
            audio: Optional audio detector. It is given the enabled audio rules and
                feeds the device list and the orange highlight.
            hotkey: Optional global shortcut; it takes a clip and follows the Settings.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self._expanded: Optional[QWidget] = None
        self._exposeWatched: bool = False
        self._logoIcon: QIcon = loadIcon(recording=service.isRecording if service is not None else False)
        self.AppLogo.clear()
        self.AppLogo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._logoSlot: QWidget = QWidget(self.QuickActions)
        self._logoSlot.setMinimumSize(48, 48)
        self._logoSlot.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self._logoSlot.setStyleSheet("background: transparent;")
        for spacer in (self.verticalSpacer, self.verticalSpacer_2):
            spacer.changeSize(20, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.verticalLayout_2.replaceWidget(self.AppLogo, self._logoSlot)
        self.AppLogo.setParent(self.centralWidget())
        self.AppLogo.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.AppLogo.hide()
        self._logoSlot.installEventFilter(self)
        self.centralWidget().installEventFilter(self)
        self._refreshLogo()
        self.AppLogo.setMode("Recording" if service is not None and service.isRecording else "Idle")
        self.AppLogo.play()
        self._hotkey: Optional[Hotkey] = hotkey
        self._warnedDesktop: bool = False
        self._manualButton: Optional[QPushButton] = None
        self._desktopText: str = self.RecordDesktop.text()
        self._pickText: str = self.RecordPick.text()
        self._detection: Optional[Detection] = detection
        self._service: Optional[RecordingService] = service
        self._audio: Optional[AudioDetection] = audio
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
        self.LibraryWidget.openRequested.connect(self._openClip)
        self.EditorWidget.clipWritten.connect(self.LibraryWidget.indexFile)
        self.EditorWidget.imported.connect(self.LibraryWidget.indexFile)
        self._addLauncherButtons()
        self.BackMenu.clicked.connect(self.showHome)
        self.ToTray.clicked.connect(self.close)
        self.Exit.clicked.connect(self._requestExit)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self).activated.connect(self.showHome)

        self.SettingsWidget.configLoaded.connect(self.AppConfigureWidget.reload)
        self.SettingsWidget.settingsChanged.connect(lambda: setRecordingTheme())
        self.AppConfigureWidget.Save.clicked.connect(self.SettingsWidget.saveConfig)
        self.AppConfigureWidget.Load.clicked.connect(self.SettingsWidget.loadConfig)
        self.AppConfigureWidget.windowsChanged.connect(self._syncDetection)
        if detection is not None:
            detection.focusChanged.connect(self.AppConfigureWidget.addRecent)
            detection.matchesChanged.connect(self._onMatchesChanged)
        if service is not None:
            self.MasterCutEnabled.toggled.connect(service.setEnabled)
            self.MasterCutEnabled.toggled.connect(self._onEnabledToggled)
            self.SettingsWidget.configLoaded.connect(self._loadEnabled)
            self._loadEnabled()
            self.QuickClip.clicked.connect(service.takeClip)
            self.RecordDesktop.clicked.connect(self._onRecordDesktop)
            self.RecordPick.clicked.connect(self._onRecordPick)
            service.manualChanged.connect(self._onManualChanged)
            service.recordingChanged.connect(self._onRecordingChanged)
            self.SettingsWidget.settingsChanged.connect(service.applySettings)
            service.statusChanged.connect(self.Status.setText)
            service.clipSaved.connect(self._onClipSaved)
            service.clipSaved.connect(self._onClipThumbnail)
            service.clipSaved.connect(self.LibraryWidget.indexFile)
            service.errorOccurred.connect(self._onError)
            self.Status.setText(service.status)
        else:
            self.QuickClip.setEnabled(False)
            self.RecordDesktop.setEnabled(False)
            self.RecordPick.setEnabled(False)
            self.MasterCutEnabled.setEnabled(False)
        if hotkey is not None:
            if service is not None:
                hotkey.triggered.connect(service.takeClip)
            self.SettingsWidget.settingsChanged.connect(self._applyHotkey)
            error: Optional[str] = hotkey.register(Config.getSettings().hotkey)
            if error is not None:
                QTimer.singleShot(0, lambda: self._onError(error))
        if audio is not None:
            audio.devicesChanged.connect(self._onAudioChanged)
            self.AppConfigureWidget.audioChanged.connect(self._syncAudio)
        self._syncAudio()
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

    def _addLauncherButtons(self) -> None:
        """Add the dotted, half-transparent Hyper, BaBa and Reload buttons left of MasterCut Enabled."""
        actions = (
            ("Hyper", "Launch Hyper Chess on Steam", lambda: self._launchSteam(HYPER_CHESS_APP_ID)),
            ("BaBa", "Launch Baba Is You on Steam", lambda: self._launchSteam(BABA_APP_ID)),
            ("Reload", "Start a new MasterCut and close this one", self._reload),
        )
        layout = self.horizontalLayout_2
        index: int = layout.indexOf(self.MasterCutEnabled)
        for text, tip, handler in actions:
            button = QPushButton(text, self.centralWidget())
            button.setToolTip(tip)
            button.setStyleSheet("QPushButton { border: 1px dotted palette(text); background: transparent; padding: 3px 10px; }")
            effect = QGraphicsOpacityEffect(button)
            effect.setOpacity(0.5)
            button.setGraphicsEffect(effect)
            button.clicked.connect(handler)
            layout.insertWidget(index, button)
            index += 1

    @staticmethod
    def _launchSteam(appId: int) -> None:
        """Ask Steam to start a game through its URL handler."""
        QDesktopServices.openUrl(QUrl(f"steam://rungameid/{appId}"))

    def _reload(self) -> None:
        """Start a new MasterCut that takes over from this one, which it then closes."""
        process = QProcess()
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("MASTERCUT_RELOAD", "1")
        process.setProcessEnvironment(environment)
        process.setProgram(sys.executable)
        process.setArguments(["-m", "src.MasterCut", *sys.argv[1:]])
        process.setWorkingDirectory(str(Path(__file__).resolve().parents[2]))
        process.startDetached()

    def _requestExit(self) -> None:
        """Confirm Exit Now during capture, unless Shift is currently held.

        Tray actions click the same button, so they use this guard too. The normal
        application shutdown handlers still finalize capture after confirmation.
        """
        recording: bool = self._service is not None and self._service.isRecording
        shiftHeld: bool = bool(QApplication.queryKeyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
        if recording and not shiftHeld:
            answer = QMessageBox.question(
                self,
                "Exit MasterCut?",
                "Recording is active. Exit MasterCut and stop recording?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        QApplication.quit()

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
        self._updateLogoPlayback()

    def _openClip(self, path):
        self.expand(self.EditorPanel)
        self.EditorWidget.loadFile(path)

    def expand(self, panel: QWidget) -> None:
        """Make only the widget inside ``panel`` fill the window; hide everything else.

        Args:
            panel: One of the four panel containers.
        """
        if panel is self.LibraryPanel:
            self.LibraryWidget.discover()
        self._expanded = panel
        for other, label, content in self._panels:
            visible: bool = other is panel
            other.setVisible(visible)
            label.hide()
            content.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not visible)
        self.QuickActions.hide()
        self.BackMenu.show()
        self._updateLogoPlayback()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Expand a panel when it is clicked at home.

        Args:
            watched: The object the event was sent to.
            event: The event.

        Returns:
            True if the event was consumed.
        """
        if watched is self.windowHandle() and event.type() == QEvent.Type.Expose:
            self._updateLogoPlayback()
        if watched is self._logoSlot:
            self._onLogoSlotEvent(event)
        elif watched is self.centralWidget() and event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest):
            self._placeLogo()
        if (
            self._expanded is None
            and event.type() == QEvent.Type.MouseButtonPress
            and isinstance(watched, QWidget)
            and any(watched is panel for panel, _label, _content in self._panels)
        ):
            self.expand(watched)
            return True
        return super().eventFilter(watched, event)

    def _onLogoSlotEvent(self, event: QEvent) -> None:
        """Keep AppLogo over its slot and forward the slot's clicks and wheel to it."""
        kind = event.type()
        if kind in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show):
            self._placeLogo()
        elif kind == QEvent.Type.Hide:
            self.AppLogo.hide()
        elif kind == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
            if event.button() == Qt.MouseButton.LeftButton:
                self.AppLogo.playAt(event.position().x() + LOGO_MARGINS[0])
        elif kind == QEvent.Type.Wheel and isinstance(event, QWheelEvent):
            self.AppLogo.adjustSpeed(event.angleDelta().y() / 120.0)

    def _placeLogo(self) -> None:
        """Size AppLogo to its layout slot grown by ``LOGO_MARGINS`` and draw it above the window's other widgets."""
        slot = self._logoSlot
        if not slot.isVisible():
            return
        left, top, right, bottom = LOGO_MARGINS
        origin = slot.mapTo(self.centralWidget(), slot.rect().topLeft())
        self.AppLogo.setGeometry(origin.x() - left, origin.y() - top, slot.width() + left + right, slot.height() + top + bottom)
        self.AppLogo.setAnchor(QRect(left, top, slot.width(), slot.height()))
        self.AppLogo.show()
        self.AppLogo.raise_()

    def _refreshLogo(self) -> None:
        """Give AppLogo the active application icon, shown until its animation first plays."""
        self.AppLogo.setFallbackIcon(self._logoIcon)

    def _updateLogoPlayback(self) -> None:
        """Run the logo animation only while the window is visible, exposed and at home."""
        handle = self.windowHandle()
        visible: bool = self.isVisible() and not self.isMinimized() and handle is not None and handle.isExposed()
        self.AppLogo.setPlaybackAllowed(visible and self._expanded is None)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """Watch the native window for exposure changes and update the logo playback."""
        super().showEvent(event)
        handle = self.windowHandle()
        if handle is not None and not self._exposeWatched:
            handle.installEventFilter(self)
            self._exposeWatched = True
        self._updateLogoPlayback()

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802
        """Pause the logo animation while hidden."""
        super().hideEvent(event)
        self._updateLogoPlayback()

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802
        """Pause the logo animation while minimized."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._updateLogoPlayback()

    def _onRecordingChanged(self, recording: bool) -> None:
        """Select the recording or idle logo and theme, matching the tray's recording state.

        Args:
            recording: True while capture is running.
        """
        self._logoIcon = loadIcon(recording=recording)
        setRecordingTheme(recording)
        self.AppLogo.setMode("Recording" if recording else "Idle")
        self._refreshLogo()

    def _applyHotkey(self) -> None:
        """Register the hotkey from the settings; if that fails keep the old one, say why and restore the setting."""
        if self._hotkey is None:
            return
        settings = Config.getSettings()
        error: Optional[str] = self._hotkey.register(settings.hotkey)
        if error is not None:
            if self._hotkey.current:
                settings.hotkey = self._hotkey.current
                ReadWrite.save()
            self.SettingsWidget.reload()
            self._onError(error)

    def _confirmDesktop(self) -> bool:
        """Warn once per run that a desktop recording can show notifications and other windows.

        Returns:
            True if the user wants to go on.
        """
        if self._warnedDesktop:
            return True
        answer = QMessageBox.question(
            self,
            "Record the desktop",
            "Recording a display also captures notifications and every window on it.\nStart recording?",
        )
        self._warnedDesktop = answer == QMessageBox.StandardButton.Yes
        return self._warnedDesktop

    def _onRecordDesktop(self) -> None:
        """Start recording the display the mouse is on, or stop the manual recording."""
        service = self._service
        if service is None:
            return
        if service.isManual:
            service.stopManual()
        elif self._confirmDesktop():
            self._manualButton = self.RecordDesktop
            service.startManual(service.provider.createDesktopSource())

    def _onRecordPick(self) -> None:
        """Ask which window or display to record and start recording it, or stop the manual recording."""
        service = self._service
        if service is None:
            return
        if service.isManual:
            service.stopManual()
            return
        dialog: PickWindow = PickWindow(service.provider, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        choice: Optional[PickResult] = dialog.chosen()
        if choice is None:
            return
        if choice.window is not None:
            info = choice.window
            rule = self._detection.match(info) if self._detection is not None else None
            game: str = rule.name if rule is not None else (info.wm_class or info.title or "Window")
            self._manualButton = self.RecordPick
            service.startManual(service.provider.createWindowSource(info), game, "window", info)
        elif choice.display is not None and self._confirmDesktop():
            self._manualButton = self.RecordPick
            service.startManual(service.provider.createDisplaySource(choice.display), DESKTOP_GAME, "desktop")

    def _onManualChanged(self, active: bool) -> None:
        """Turn the button that started a manual recording into Stop, and block the other one.

        Args:
            active: True while a manual recording runs.
        """
        desktop: QPushButton = self.RecordDesktop
        pick: QPushButton = self.RecordPick
        desktop.setText(self._desktopText)
        pick.setText(self._pickText)
        desktop.setEnabled(True)
        pick.setEnabled(True)
        if active:
            owner: QPushButton = self._manualButton or desktop
            owner.setText("Stop Recording")
            (pick if owner is desktop else desktop).setEnabled(False)

    def _loadEnabled(self) -> None:
        """Show the stored ``monitoring_enabled`` setting in the checkbox (which arms or disarms the service)."""
        self.MasterCutEnabled.setChecked(Config.getSettings().monitoring_enabled)

    def _onEnabledToggled(self, checked: bool) -> None:
        """Store the checkbox state in the settings and save it.

        Args:
            checked: True if automatic recording is now armed.
        """
        settings = Config.getSettings()
        if settings.monitoring_enabled != checked:
            settings.monitoring_enabled = checked
            ReadWrite.save()

    def _onAudioChanged(self) -> None:
        """Show the detector's present devices and detected rules in the audio list."""
        if self._audio is not None:
            self.AppConfigureWidget.setAudioDevices(self._audio.devices)
            self.AppConfigureWidget.onAudioDetected(self._audio.detectedRules)

    def _syncAudio(self) -> None:
        """Give the audio detector the enabled rules and the recorder the new track layout."""
        if self._audio is not None:
            self._audio.setRules(Config.getEnabledAudioDevices())
            self._onAudioChanged()
        if self._service is not None:
            self._service.applyAudioLayout()

    def _onClipSaved(self, path: str, info: object) -> None:
        """Show that a clip was saved, then go back to the recording status.

        Args:
            path: The clip file.
            info: Its ``ClipInfo``.
        """
        self.Status.setText(f"Clip saved: {getattr(info, 'name', path)}")
        if self._service is not None:
            QTimer.singleShot(4000, lambda: self.Status.setText(self._service.status))

    def _onClipThumbnail(self, path: str, info: object) -> None:
        """Play the logo animation with the saved clip's thumbnail on the paper.

        Args:
            path: The clip file.
            info: Its ``ClipInfo``.
        """
        thumbnail: Optional[Path] = info.thumbnailPath(Path(path)) if isinstance(info, ClipInfo) else None
        if thumbnail is not None:
            self.AppLogo.play(image=thumbnail)

    def _onError(self, message: str) -> None:
        """Tell the user a recording or clip error occurred.

        Args:
            message: Error text. Not shown as a dialog while the window is hidden and a tray icon shows it instead.
        """
        if not self.isVisible() and QSystemTrayIcon.isSystemTrayAvailable():
            return
        QMessageBox.warning(self, "MasterCut", message)

    def _onMatchesChanged(self) -> None:
        """Show the detector's recorded and matched rules in the window list."""
        if self._detection is not None:
            self.AppConfigureWidget.onMatchesChanged(self._detection.recordedRule, self._detection.matchedRules)

    def _syncDetection(self) -> None:
        """Give the detector the currently enabled window rules."""
        if self._detection is not None:
            self._detection.setWindows(Config.getEnabledWindows())
