"""Scrollable container listing one ``AudioSetting`` per configured audio device."""

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from src.Configuration.DataTypes.AudioDevice import AudioDevice
from src.UI.Settings.AudioSetting import AudioSetting
from src.UI.Templates.AudioSettingsList import Ui_AudioSettingsList


class AudioSettingsList(QWidget, Ui_AudioSettingsList):
    """Vertical list of ``AudioSetting`` widgets in configuration (track) order.

    Signals:
        deviceEdited(AudioDevice): A row's rule changed.
        deviceDeleteRequested(AudioDevice): A row's Delete button was pressed.
    """

    deviceEdited = Signal(object)
    deviceDeleteRequested = Signal(object)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Create the empty list.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setupUi(self)
        self.verticalLayout.addStretch(1)
        self._rows: list[AudioSetting] = []
        self._detected: list[AudioDevice] = []

    def addDevice(self, device: AudioDevice) -> AudioSetting:
        """Create a row for ``device`` and append it to the list.

        Args:
            device: The rule to display.

        Returns:
            The new row widget.
        """
        row: AudioSetting = AudioSetting(device, self.widget)
        row.edited.connect(self.deviceEdited)
        row.deleteRequested.connect(self.deviceDeleteRequested)
        self.verticalLayout.insertWidget(self.verticalLayout.count() - 1, row)
        self._rows.append(row)
        row.setDetected(any(device is d for d in self._detected))
        return row

    def setDetected(self, devices: list[AudioDevice]) -> None:
        """Tint the rows of detected devices and clear all others.

        Args:
            devices: The rules that currently match a device (matched by identity).
        """
        self._detected = list(devices)
        for row in self._rows:
            row.setDetected(any(row.rule is d for d in devices))

    def removeDevice(self, device: AudioDevice) -> bool:
        """Remove and destroy the row showing ``device`` (matched by identity).

        Args:
            device: The rule whose row to remove.

        Returns:
            True if a row was removed.
        """
        for row in self._rows:
            if row.rule is device:
                self._rows.remove(row)
                self.verticalLayout.removeWidget(row)
                row.deleteLater()
                return True
        return False

    def clear(self) -> None:
        """Remove every row."""
        for row in self._rows:
            self.verticalLayout.removeWidget(row)
            row.deleteLater()
        self._rows.clear()

    def setDevices(self, devices: list[AudioDevice]) -> None:
        """Replace all rows with one per rule in ``devices``.

        Args:
            devices: Rules to display, in order.
        """
        self.clear()
        for device in devices:
            self.addDevice(device)
