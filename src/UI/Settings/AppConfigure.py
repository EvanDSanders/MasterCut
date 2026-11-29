"""Panel for configuring which application windows are tracked."""

import os
import re
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QListWidgetItem, QToolTip, QWidget
from pydantic import ValidationError

from src.BackgroundDetection.AudioDetection import AudioInfo
from src.BackgroundDetection.Detection import WindowInfo
from src.Configuration.Config import Config, ReadWrite
from src.Configuration.DataTypes.AudioDevice import AudioDevice, SourceKind
from src.Configuration.DataTypes.AudioInput import AudioInput
from src.Configuration.DataTypes.AudioOutput import AudioOutput
from src.Configuration.DataTypes.Window import Window
from src.UI.Settings.WindowSetting import MATCH_TYPES
from src.UI.Templates.AppConfigure import Ui_AppConfigure

MAX_RECENT: int = 15
"""Maximum number of entries kept in the recent windows list."""


class AppConfigure(QWidget, Ui_AppConfigure):
    """Add, edit and delete tracked window rules; pick from recently focused windows.

    Every change is written to ``CONFIG`` and saved to disk immediately.

    Signals:
        windowsChanged: The configured window rules were added, edited, deleted or reloaded.
        audioChanged: The configured audio rules were added, edited, deleted or reloaded.
    """

    windowsChanged = Signal()
    audioChanged = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the panel and populate it from ``CONFIG``.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self._selected: Optional[WindowInfo] = None
        self._selectedAudio: Optional[AudioInfo] = None
        self.NewWindowPatern.clear()
        self.NewWindowPatern.setPlaceholderText("Window String")
        self.RecentWindows.itemClicked.connect(self._onRecentClicked)
        self.NewWindowClass.currentIndexChanged.connect(self._fillPattern)
        self.NewWindowAdd.clicked.connect(self._onAdd)
        self.NewWindowPatern.returnPressed.connect(self._onAdd)
        self.NewAudioPatern.clear()
        self.NewAudioPatern.setPlaceholderText("Device String")
        self.AudioSources.itemClicked.connect(self._onAudioSourceClicked)
        self.NewAudioClass.currentIndexChanged.connect(self._fillAudioPattern)
        self.NewAudioAdd.clicked.connect(self._onAddAudio)
        self.NewAudioPatern.returnPressed.connect(self._onAddAudio)
        self.AudioSettingsList.deviceEdited.connect(self._onAudioEdited)
        self.AudioSettingsList.deviceDeleteRequested.connect(self._onAudioDelete)
        self.WindowSettingsList.windowEdited.connect(self._onEdited)
        self.WindowSettingsList.windowDeleteRequested.connect(self._onDelete)
        self.reload()

    def reload(self) -> None:
        """Rebuild the rule list from ``CONFIG`` (e.g. after loading from disk)."""
        self.WindowSettingsList.setWindows(Config.getWindows())
        self.AudioSettingsList.setDevices(Config.getAudioDevices())
        self.windowsChanged.emit()
        self.audioChanged.emit()

    def onMatchesChanged(self, recorded: Optional[Window], matched: list[Window]) -> None:
        """Tint the rule rows: red for the recorded window's rule, yellow for other matches.

        Args:
            recorded: The rule being recorded, or None.
            matched: Every rule that currently matches an open window.
        """
        self.WindowSettingsList.setStates(recorded, matched)

    def setAudioDevices(self, devices: list[AudioInfo]) -> None:
        """Show the audio devices that are present, keeping the selection.

        Args:
            devices: Devices found by the last audio scan.
        """
        selected: Optional[AudioInfo] = self._selectedAudio
        self.AudioSources.clear()
        for device in devices:
            item: QListWidgetItem = QListWidgetItem(device.label)
            item.setData(Qt.ItemDataRole.UserRole, device)
            item.setToolTip(f"node: {device.node}\ndescription: {device.description}")
            self.AudioSources.addItem(item)
            if device == selected:
                item.setSelected(True)

    def onAudioDetected(self, rules: list[AudioDevice]) -> None:
        """Tint the rows of audio rules whose device is present.

        Args:
            rules: The rules that currently match a device.
        """
        self.AudioSettingsList.setDetected(rules)

    def addRecent(self, info: Optional[WindowInfo]) -> None:
        """Record a focused window at the top of the recent list.

        Entries are unique by (class, executable); a repeat is moved up and refreshed.
        Windows owned by this process are ignored.

        Args:
            info: The focused window, or None (ignored).
        """
        if info is None or info.pid == os.getpid() or not (info.title or info.wm_class):
            return
        for i in range(self.RecentWindows.count()):
            old: WindowInfo = self.RecentWindows.item(i).data(Qt.ItemDataRole.UserRole)
            if (old.wm_class, old.executable) == (info.wm_class, info.executable):
                self.RecentWindows.takeItem(i)
                break
        item: QListWidgetItem = QListWidgetItem(self._label(info))
        item.setData(Qt.ItemDataRole.UserRole, info)
        item.setToolTip(f"class: {info.wm_class}\nexecutable: {info.executable}\ntitle: {info.title}")
        self.RecentWindows.insertItem(0, item)
        while self.RecentWindows.count() > MAX_RECENT:
            self.RecentWindows.takeItem(self.RecentWindows.count() - 1)

    @staticmethod
    def _label(info: WindowInfo) -> str:
        """Return the list text for a window."""
        return info.title or info.wm_class

    def _detectionString(self, info: WindowInfo) -> str:
        """Return the string that identifies ``info`` for the selected match type."""
        match_type: str = MATCH_TYPES[self.NewWindowClass.currentIndex()]
        if match_type == "class":
            return info.wm_class or info.title
        if match_type == "substring":
            return info.title or info.wm_class
        value: str = info.executable or info.wm_class or info.title
        return re.escape(value) if match_type == "regex" else value

    def _onRecentClicked(self, item: QListWidgetItem) -> None:
        """Remember the clicked window and put its detection string in the input."""
        self._selected = item.data(Qt.ItemDataRole.UserRole)
        self._fillPattern()

    def _fillPattern(self) -> None:
        """Fill the pattern input for the selected recent window and current match type."""
        if self._selected is not None:
            self.NewWindowPatern.setText(self._detectionString(self._selected))

    def _onAdd(self) -> None:
        """Create a rule from the inputs, add it to the config and show it."""
        pattern: str = self.NewWindowPatern.text()
        name: str = (self._selected and self._label(self._selected)) or pattern
        if self._selected is None or self._detectionString(self._selected) != pattern:
            name = pattern
        try:
            window: Window = Window(
                match_type=MATCH_TYPES[self.NewWindowClass.currentIndex()],
                pattern=pattern,
                name=name,
            )
        except ValidationError as exc:
            QToolTip.showText(
                self.NewWindowPatern.mapToGlobal(self.NewWindowPatern.rect().bottomLeft()),
                exc.errors()[0]["msg"],
                self.NewWindowPatern,
            )
            return
        Config.addWindow(window)
        self.WindowSettingsList.addWindow(window)
        self.NewWindowPatern.clear()
        self._selected = None
        self._commit()

    def _audioString(self, device: AudioInfo) -> str:
        """Return the string that identifies ``device`` for the selected audio match type."""
        match_type: str = MATCH_TYPES[self.NewAudioClass.currentIndex()]
        if match_type == "class":
            return device.node
        if match_type == "substring":
            return device.description or device.node
        return re.escape(device.node) if match_type == "regex" else device.node

    def _onAudioSourceClicked(self, item: QListWidgetItem) -> None:
        """Remember the clicked device and put its detection string in the input."""
        self._selectedAudio = item.data(Qt.ItemDataRole.UserRole)
        self._fillAudioPattern()

    def _fillAudioPattern(self) -> None:
        """Fill the audio pattern input for the selected device and current match type."""
        if self._selectedAudio is not None:
            self.NewAudioPatern.setText(self._audioString(self._selectedAudio))

    def _onAddAudio(self) -> None:
        """Create an audio rule from the inputs, add it to the config and show it.

        The kind (In or Out) comes from the selected device, or from the first present
        device the typed string matches.
        """
        pattern: str = self.NewAudioPatern.text()
        match_type = MATCH_TYPES[self.NewAudioClass.currentIndex()]
        selected: Optional[AudioInfo] = self._selectedAudio
        if selected is not None and self._audioString(selected) != pattern:
            selected = None
        kind: Optional[SourceKind] = selected.kind if selected else None
        name: str = (selected.description or selected.node) if selected else pattern
        try:
            if kind is None:
                probe: AudioDevice = AudioInput(match_type=match_type, pattern=pattern, name=name)
                for i in range(self.AudioSources.count()):
                    info: AudioInfo = self.AudioSources.item(i).data(Qt.ItemDataRole.UserRole)
                    if probe.matches(info.description, info.node):
                        kind = info.kind
                        break
                if kind is None:
                    raise ValueError("No present device matches. Pick one from the list.")
            cls = AudioInput if kind == "In" else AudioOutput
            device: AudioDevice = cls(match_type=match_type, pattern=pattern, name=name)
        except (ValidationError, ValueError) as exc:
            message: str = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
            QToolTip.showText(
                self.NewAudioPatern.mapToGlobal(self.NewAudioPatern.rect().bottomLeft()), message, self.NewAudioPatern
            )
            return
        Config.addAudioDevice(device)
        self.AudioSettingsList.addDevice(device)
        self.NewAudioPatern.clear()
        self._selectedAudio = None
        self.AudioSources.clearSelection()
        self._commitAudio()

    def _onEdited(self, window: Window) -> None:
        """Persist an edited rule."""
        self._commit()

    def _onDelete(self, window: Window) -> None:
        """Remove a rule from the config and the list, then persist."""
        Config.removeWindow(window)
        self.WindowSettingsList.removeWindow(window)
        self._commit()

    def _onAudioEdited(self, device: AudioDevice) -> None:
        """Persist an edited audio rule."""
        self._commitAudio()

    def _onAudioDelete(self, device: AudioDevice) -> None:
        """Remove an audio rule from the config and the list, then persist."""
        Config.removeAudioDevice(device)
        self.AudioSettingsList.removeDevice(device)
        self._commitAudio()

    def _commit(self) -> None:
        """Save the config to disk and announce the window rule change."""
        ReadWrite.save()
        self.windowsChanged.emit()

    def _commitAudio(self) -> None:
        """Save the config to disk and announce the audio rule change."""
        ReadWrite.save()
        self.audioChanged.emit()
