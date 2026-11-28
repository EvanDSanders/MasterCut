"""Connect the team's Designer panels, tray, global shortcut and recording service."""
import queue
from pathlib import Path

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QInputDialog, QLabel, QMenu, QMessageBox,
                               QPushButton, QStyle, QSystemTrayIcon)

from src.Configuration.Config import Config, ReadWrite
from src.Platforms.Displays import displays
from src.Platforms.Shortcut import Shortcut
from src.Recorder.RecordingService import RecordingService, Status
from src.UI.MainWindow import MainWindow


class DesktopWindow(MainWindow):
    def __init__(self, detector, repository, service=None):
        super().__init__(detector)
        self.repository = repository
        self.state = Status()
        self.switch = None
        self.quitting = False
        self.setWindowTitle("MasterCut")
        icon = QIcon(str(Path(__file__).resolve().parents[2] / "MasterCut.svg"))
        if icon.isNull():
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay)
        self.setWindowIcon(icon)
        self.LibraryWidget.repository = repository
        self.LibraryWidget.reload()
        self.LibraryWidget.openRequested.connect(self.open_clip)
        self.EditorWidget.imported.connect(self.index_import)
        self.SettingsWidget.applyRequested.connect(self.apply_profile)
        self.controller = service or RecordingService(repository)
        self.AppConfigureWidget.windowsChanged.connect(self.rules_changed)
        self.AppConfigureWidget.refresh_apps.setEnabled(detector is not None)
        self.AppConfigureWidget.discoverRequested.connect(self.discover_apps)
        self.rules_changed()
        if detector:
            detector.focusChanged.connect(lambda info: self.controller.send("focus", info))

        self.status_label = QLabel("Idle")
        self.statusBar().addPermanentWidget(self.status_label)
        self.pushButton.clicked.connect(self.desktop)
        self.pushButton_2.clicked.connect(self.arm)
        self.pushButton_3.clicked.connect(self.save_replay)
        self.pushButton_4.clicked.connect(self.hide)
        self.pushButton_5.clicked.connect(self.quit)
        self.pause_button = QPushButton("Pause")
        self.history_button = QPushButton("Save history interval…")
        self.verticalLayout_2.insertWidget(4, self.pause_button)
        self.verticalLayout_2.insertWidget(5, self.history_button)
        self.pause_button.clicked.connect(lambda: self.controller.send("pause"))
        self.history_button.clicked.connect(self.history)

        self.tray = QSystemTrayIcon(icon, self)
        self.menu = QMenu(self)
        self.menu.addAction("Open MasterCut", self.reopen)
        self.tray_state = self.menu.addAction("Idle")
        self.tray_state.setEnabled(False)
        self.menu.addSeparator()
        self.tray_arm = self.menu.addAction("Arm replay", self.arm)
        self.tray_desktop = self.menu.addAction("Record display…", self.desktop)
        self.tray_save = self.menu.addAction("Save replay", self.save_replay)
        self.tray_pause = self.menu.addAction("Pause", lambda: self.controller.send("pause"))
        self.menu.addSeparator()
        self.menu.addAction("Quit", self.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.tray_click)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.pushButton_4.setEnabled(self.tray.isVisible())
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.drain)
        self.timer.start(80)
        self.show_status(self.state)
        if detector:
            try:
                self.switch = Shortcut(Config.CONFIG["profile"].hotkey, self.save_replay)
            except RuntimeError as exc:
                self.notice(str(exc))
        else:
            self.notice("Window detection requires a Windows or X11 desktop. The library and editor are available.")

    def rules_changed(self):
        rules = [rule.model_copy() for rule in Config.getEnabledWindows()]
        self.controller.send("rules", rules)

    def discover_apps(self):
        try:
            windows = self._detection.runningWindows()
            self.AppConfigureWidget.RecentWindows.clear()
            for info in reversed(windows):
                self.AppConfigureWidget.addRecent(info, limit=False)
        except Exception as exc:
            self.notice(f"Could not list running windows: {exc}")

    def arm(self):
        if self.state.mode == "replay":
            self.controller.send("stop")
        else:
            self.controller.send("arm", Config.CONFIG["profile"].model_copy())

    def desktop(self):
        if self.state.mode == "manual":
            self.controller.send("stop")
            return
        try:
            screens = displays()
            if not screens:
                raise RuntimeError("No displays found.")
            labels = [f"{name} · {r[2]} × {r[3]} at {r[0]}, {r[1]}" for name, r in screens]
            label, ok = QInputDialog.getItem(self, "Record a display",
                                            "All visible windows and notifications on this display will be recorded.",
                                            labels, 0, False)
            if ok:
                self.controller.send("manual", Config.CONFIG["profile"].model_copy(), screens[labels.index(label)])
        except Exception as exc:
            self.notice(str(exc))

    def save_replay(self):
        # This path is safe to call from the OS shortcut thread.
        self.controller.send("save")

    def history(self):
        snap = self.state
        if snap.end <= snap.first:
            self.notice("Waiting for recorded frames.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Save history interval")
        layout = QFormLayout(dialog)
        layout.addRow(QLabel("Seconds from the start of the retained history"))
        duration = (snap.end-snap.first)/snap.fps
        start, end = QDoubleSpinBox(), QDoubleSpinBox()
        for label, spin in (("From", start), ("To", end)):
            spin.setDecimals(3)
            spin.setRange(0, duration)
            spin.setSuffix(" s")
            layout.addRow(label, spin)
        start.setValue(max(0, duration-Config.CONFIG["profile"].clip_seconds))
        end.setValue(duration)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if dialog.exec():
            self.controller.send("save", snap.first + round(start.value()*snap.fps),
                                 snap.first + round(end.value()*snap.fps))

    def apply_profile(self, profile):
        old = Config.CONFIG["profile"]
        replacement = None
        try:
            if self._detection and (self.switch is None or self.switch.label != profile.hotkey):
                replacement = Shortcut(profile.hotkey, self.save_replay)
            Config.CONFIG["profile"] = profile
            if not ReadWrite.save():
                raise OSError("Could not write settings.")
        except Exception as exc:
            if replacement:
                replacement.close()
            Config.CONFIG["profile"] = old
            self.SettingsWidget.msg.setText(str(exc))
            return
        if replacement:
            if self.switch:
                self.switch.close()
            self.switch = replacement
        self.SettingsWidget.msg.setText("Saved. Recording settings apply to the next session.")
        self.recover(profile)

    def recover(self, profile):
        self.controller.send("recover", profile)

    def open_clip(self, path):
        self.expand(self.EditorPanel)
        self.EditorWidget.open_clip(path)

    def index_import(self, path, duration):
        try:
            self.repository.add(path, duration)
            self.LibraryWidget.reload()
        except Exception as exc:
            self.notice(f"Could not index clip: {exc}")

    def notice(self, text):
        self.statusBar().showMessage(str(text), 12000)
        if self.tray.isVisible() and not self.isVisible():
            self.tray.showMessage("MasterCut", str(text), self.windowIcon(), 3500)

    def show_status(self, state):
        self.state = state
        detail = state.label
        if state.mode != "idle":
            detail += f" · {(state.end-state.first)/state.fps:.1f} s"
            if state.pending:
                detail += f" · {state.pending} pending"
        self.status_label.setText(detail)
        self.tray_state.setText(detail)
        self.tray.setToolTip("MasterCut · " + detail)
        replay = state.mode == "replay"
        manual = state.mode == "manual"
        for widget in (self.pushButton, self.tray_desktop):
            widget.setText("Stop desktop recording" if manual else "Record display…")
            widget.setEnabled(self._detection is not None)
        for widget in (self.pushButton_2, self.tray_arm):
            widget.setText("Disarm replay" if replay else "Arm replay")
            widget.setEnabled(self._detection is not None and not manual)
        for widget in (self.pushButton_3, self.tray_save):
            widget.setEnabled(replay and state.end > state.first)
        self.history_button.setEnabled(replay and state.end > state.first)
        for widget in (self.pause_button, self.tray_pause):
            widget.setEnabled(state.mode != "idle")
            widget.setText("Resume" if state.paused else "Pause")

    def drain(self):
        while True:
            try:
                event, value = self.controller.events.get_nowait()
            except queue.Empty:
                break
            if event == "state":
                self.show_status(value)
            elif event == "saved":
                self.LibraryWidget.reload()
                self.notice(f"Saved {value}")
            elif event == "library":
                self.LibraryWidget.reload()
            else:
                self.notice(value)

    def tray_click(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.reopen()

    def reopen(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, event):
        super().changeEvent(event)
        if (event.type() == QEvent.WindowStateChange and self.isMinimized()
                and hasattr(self, "tray") and self.tray.isVisible()):
            self.hide()

    def closeEvent(self, event):
        if self.tray.isVisible() and not self.quitting:
            event.ignore()
            self.hide()
        else:
            event.accept()
            self.quit()

    def quit(self):
        self.quitting = True
        QApplication.instance().quit()

    def shutdown(self):
        self.timer.stop()
        if self.switch:
            self.switch.close()
        self.controller.close()
        self.drain()
        self.tray.hide()
        self.EditorWidget.shutdown()
