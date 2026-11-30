import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
import queue
import sys

from PySide6.QtCore import Qt, QTimer, QUrl, QLockFile
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QTabWidget, QListWidget, QListWidgetItem, QCheckBox, QFileDialog,
    QMessageBox, QFormLayout, QSpinBox, QComboBox, QLineEdit, QKeySequenceEdit, QSystemTrayIcon,
    QMenu, QStyle, QDoubleSpinBox, QInputDialog)

from .config import Config, Application
from .storage import Storage
from .client import CaptureClient
from .controller import Controller, running_processes
from .hotkeys import GlobalHotkey
from .media import MediaService


class Window(QMainWindow):
    def __init__(self, config_path):
        super().__init__()
        self.path = Path(config_path)
        self.config = Config.load(self.path)
        self.storage = Storage(self.config.root, self.config.min_free_mb)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.media_pool = ThreadPoolExecutor(max_workers=1)
        self.media_future = None
        self.controller = None
        self.capabilities = {}
        self.events = queue.Queue()
        self.shortcuts = GlobalHotkey(lambda: self.events.put('clip'))
        self.exiting = False
        self.editing = False
        self.ready = False
        self.clip_rows = []
        self.setWindowTitle('MasterCut — libobs development build')
        self.resize(940, 720)
        tabs = QTabWidget()
        self.setCentralWidget(tabs)
        self.status = QLabel('Initializing native capture...')
        self.message = QLabel('No OBS Studio process is used. Windows capture is experimental.')
        self.message.setWordWrap(True)
        controls = QWidget(); layout = QVBoxLayout(controls)
        layout.addWidget(QLabel('<h1>MasterCut</h1>'))
        layout.addWidget(self.status); layout.addWidget(self.message)
        self.auto = QCheckBox('Automatically buffer selected applications')
        self.auto.setChecked(self.config.auto_monitor)
        self.auto.toggled.connect(self.set_monitoring)
        layout.addWidget(self.auto)
        for buttons in [
            [('Save clip', self.save_clip), ('Reconnect capture engine', self.connect_engine)],
            [('Buffer desktop', lambda: self.operation(lambda: self.controller.start_desktop())),
             ('Record desktop', lambda: self.operation(lambda: self.controller.start_desktop(recording=True)))],
            [('Stop capture', self.stop_capture), ('Pause recording', lambda: self.operation(lambda: self.controller.pause(True))),
             ('Resume recording', lambda: self.operation(lambda: self.controller.pause(False)))],
            [('Open data folder', lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.config.root)))]]:
            row = QHBoxLayout()
            for title, callback in buttons:
                button = QPushButton(title); button.clicked.connect(callback); row.addWidget(button)
            layout.addLayout(row)
        self.hotkey_label = QLabel('Global clip shortcut: '+self.config.hotkey)
        layout.addWidget(self.hotkey_label)
        layout.addWidget(QLabel('Automatic buffering begins once a selected application has a capturable window.\n'
                                'Shortcuts work while MasterCut is in the tray. Footage before startup is unavailable.'))
        layout.addStretch()
        tabs.addTab(controls, 'Capture')
        self.app_page(tabs)
        self.settings_page(tabs)
        self.library_page(tabs)
        self.tray = QSystemTrayIcon(self.style().standardIcon(QStyle.SP_ComputerIcon), self)
        menu = QMenu()
        for title, callback in [('Open MasterCut', self.showNormal), ('Save clip', self.save_clip),
                                ('Pause automatic monitoring', lambda: self.auto.setChecked(False)), ('Exit', self.exit_app)]:
            action = QAction(title, self); action.triggered.connect(callback); menu.addAction(action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.showNormal() if reason == QSystemTrayIcon.DoubleClick else None)
        self.tray.show()
        self.timer = QTimer(self); self.timer.timeout.connect(self.poll); self.timer.start(200)
        self.ticks = 0
        QTimer.singleShot(100, self.connect_engine)

    def app_page(self, tabs):
        page=QWidget(); layout=QVBoxLayout(page)
        layout.addWidget(QLabel('Enabled applications are checked. List order determines priority when idle.'))
        self.apps=QListWidget(); self.apps.itemChanged.connect(self.app_toggled)
        layout.addWidget(self.apps)
        row=QHBoxLayout()
        for title, callback in [('Add running app', self.add_running), ('Browse executable', self.add_file),
                                ('Remove selected', self.remove_app), ('Move up', self.move_up)]:
            button=QPushButton(title); button.clicked.connect(callback); row.addWidget(button)
        layout.addLayout(row)
        layout.addWidget(QLabel('Window capture is the default. Game capture is available when adding an app.\n'
                                'Launcher programs may differ from the executable that owns the game window.'))
        tabs.addTab(page,'Applications'); self.refresh_apps()

    def refresh_apps(self):
        self.apps.blockSignals(True); self.apps.clear()
        for app in self.config.applications:
            item=QListWidgetItem(f'{app.name}  [{app.kind}]\n{app.path}')
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if app.enabled else Qt.Unchecked)
            self.apps.addItem(item)
        self.apps.blockSignals(False)

    def edit_allowed(self):
        if self.future is not None:
            self.message.setText('Wait for the current operation to finish.'); return False
        return True

    def persist_apps(self):
        try:
            self.config.save(self.path)
            if self.controller: self.controller.config=self.config
            self.refresh_apps()
        except Exception as error: self.error(error)

    def app_toggled(self, item):
        if not self.edit_allowed(): self.refresh_apps(); return
        self.config.applications[self.apps.row(item)].enabled=item.checkState()==Qt.Checked
        self.persist_apps()

    def add_path(self, path):
        self.editing=True
        try:mode, ok=QInputDialog.getItem(self,'Capture method','Choose how to capture this app:', ['Window capture','Game capture'],0,False)
        finally:self.editing=False
        if not ok: return
        candidate=Application(str(Path(path).resolve()),Path(path).stem,kind='window_capture' if mode=='Window capture' else 'game_capture')
        old=self.config.applications[:]
        self.config.applications.append(candidate)
        try: self.config.validate()
        except Exception as error:
            self.config.applications=old;self.error(error);return
        self.persist_apps()

    def add_running(self):
        if not self.edit_allowed(): return
        rows={p['path']:p for p in running_processes()}
        choices=sorted(rows)
        if not choices: self.error('No accessible running applications found.');return
        self.editing=True
        try:choice,ok=QInputDialog.getItem(self,'Running applications','Select the executable that owns the game/app window:',choices,0,False)
        finally:self.editing=False
        if ok:self.add_path(choice)

    def add_file(self):
        if not self.edit_allowed(): return
        self.editing=True
        try:path,_=QFileDialog.getOpenFileName(self,'Add application','','Executables (*.exe)')
        finally:self.editing=False
        if path:self.add_path(path)

    def remove_app(self):
        if not self.edit_allowed(): return
        index=self.apps.currentRow()
        if index>=0:self.config.applications.pop(index);self.persist_apps()

    def move_up(self):
        if not self.edit_allowed(): return
        i=self.apps.currentRow()
        if i>0:
            self.config.applications[i-1],self.config.applications[i]=self.config.applications[i],self.config.applications[i-1]
            self.persist_apps();self.apps.setCurrentRow(i-1)

    def settings_page(self,tabs):
        page=QWidget();form=QFormLayout(page)
        def number(low,high,value):
            item=QSpinBox();item.setRange(low,high);item.setValue(value);return item
        self.duration=number(1,600,self.config.clip_seconds);form.addRow('Saved clip duration (seconds)',self.duration)
        self.ram=number(32,2048,self.config.buffer_mb);form.addRow('Replay-buffer memory limit (MB)',self.ram)
        self.resolution=QComboBox();self.resolution.addItems(['1280x720','1920x1080','2560x1440']);self.resolution.setCurrentText(f'{self.config.width}x{self.config.height}');form.addRow('Resolution',self.resolution)
        self.fps=QComboBox();self.fps.addItems(['30','60']);self.fps.setCurrentText(str(self.config.fps));form.addRow('FPS',self.fps)
        self.bitrate=number(500,100000,self.config.bitrate_kbps);form.addRow('Video bitrate (kbps)',self.bitrate)
        self.encoder=QComboBox();self.encoder.addItem(self.config.encoder);form.addRow('Available H.264 encoder',self.encoder)
        self.shortcut=QKeySequenceEdit(self.config.hotkey);form.addRow('Global Save Clip shortcut',self.shortcut)
        hotkey_button=QPushButton('Apply shortcut now (keep recording)');hotkey_button.clicked.connect(self.apply_hotkey);form.addRow(hotkey_button)
        self.audio=QComboBox();self.audio.addItems(['Selected application audio','All system audio']);self.audio.setCurrentIndex(0 if self.config.application_audio else 1);form.addRow('Audio while capturing applications',self.audio)
        self.mic=QCheckBox('Include default microphone on a separate track');self.mic.setChecked(self.config.microphone);form.addRow(self.mic)
        self.folder=QLineEdit(self.config.root);form.addRow('Data folder',self.folder)
        self.tray_setting=QCheckBox('Closing the window keeps MasterCut in the tray');self.tray_setting.setChecked(self.config.close_to_tray);form.addRow(self.tray_setting)
        form.addRow(QLabel('Desktop recording always uses system audio. Application-only audio requires\na compatible Windows capture path; it is never silently replaced by system sound.'))
        form.addRow(QLabel('Replay memory is only part of total application memory. Changes require an idle\ncapture engine. Stop capture before applying settings.'))
        button=QPushButton('Apply settings');button.clicked.connect(self.apply_settings);form.addRow(button)
        tabs.addTab(page,'Settings')

    def apply_hotkey(self):
        if not self.edit_allowed():return
        text=self.shortcut.keySequence().toString()
        candidate=replace(self.config,hotkey=text)
        try:candidate.validate()
        except Exception as error:self.error(error);return
        def bind():
            previous=self.config.hotkey
            self.shortcuts.bind(text)
            try:candidate.save(self.path)
            except Exception:
                self.shortcuts.bind(previous);raise
            self.config=candidate
            if self.controller:self.controller.config=candidate
            return text
        self.submit(bind,lambda value:(self.hotkey_label.setText('Global clip shortcut: '+value),self.message.setText('Shortcut updated; capture was not restarted.')))

    def apply_settings(self):
        if not self.edit_allowed():return
        if not self.ready:self.error('Connect the engine before applying settings.');return
        if self.media_future is not None:self.error('Wait for the export before changing settings.');return
        width,height=map(int,self.resolution.currentText().split('x'))
        candidate=replace(self.config,root=str(Path(self.folder.text()).resolve()),clip_seconds=self.duration.value(),
                          buffer_mb=self.ram.value(),width=width,height=height,fps=int(self.fps.currentText()),
                          bitrate_kbps=self.bitrate.value(),encoder=self.encoder.currentText(),
                          hotkey=self.shortcut.keySequence().toString(),application_audio=self.audio.currentIndex()==0,
                          microphone=self.mic.isChecked(),close_to_tray=self.tray_setting.isChecked())
        try:candidate.validate()
        except Exception as error:self.error(error);return
        def apply():
            state=self.controller.status()
            if state['buffer_active'] or state['recording_active']:raise RuntimeError('Stop capture before applying settings.')
            self.shortcuts.bind(candidate.hotkey)
            try:candidate.save(self.path)
            except Exception:
                self.shortcuts.bind(self.config.hotkey);raise
            self.ready=False
            self.controller.close()
            self.controller=None
            self.config=candidate
            self.storage=Storage(candidate.root,candidate.min_free_mb)
            self.create_engine()
            self.ready=True
            return self.controller.status()
        self.submit(apply,lambda state:(self.update_status(state),self.hotkey_label.setText('Global clip shortcut: '+self.config.hotkey),self.refresh_library()))

    def library_page(self,tabs):
        page=QWidget();layout=QVBoxLayout(page)
        self.filter=QLineEdit();self.filter.setPlaceholderText('Filter by application or date (YYYY-MM-DD)');self.filter.textChanged.connect(self.refresh_library);layout.addWidget(self.filter)
        self.clips=QListWidget();self.clips.currentRowChanged.connect(self.select_clip);layout.addWidget(self.clips,1)
        self.video=QVideoWidget();self.video.setMinimumHeight(190);layout.addWidget(self.video,2)
        self.player=QMediaPlayer(self);self.audio_out=QAudioOutput(self);self.player.setAudioOutput(self.audio_out);self.player.setVideoOutput(self.video)
        self.start=QDoubleSpinBox();self.end=QDoubleSpinBox()
        for value in (self.start,self.end):value.setRange(0,86400);value.setDecimals(2)
        self.player.durationChanged.connect(lambda ms:self.end.setValue(ms/1000))
        row=QHBoxLayout()
        for title,callback in [('Play',self.player.play),('Pause',self.player.pause),('Refresh',self.refresh_library),('Import / preview',self.import_file)]:
            button=QPushButton(title);button.clicked.connect(callback);row.addWidget(button)
        layout.addLayout(row)
        row=QHBoxLayout();row.addWidget(QLabel('Trim start (s)'));row.addWidget(self.start);row.addWidget(QLabel('End (s)'));row.addWidget(self.end);layout.addLayout(row)
        self.tracks=QLineEdit();self.tracks.setPlaceholderText('Audio tracks: all, none, or zero-based indices such as 0,1');self.tracks.setText('all');layout.addWidget(self.tracks)
        row=QHBoxLayout()
        for title,callback in [('Export full MP4',lambda:self.export(False)),('Export trimmed MP4',lambda:self.export(True))]:
            button=QPushButton(title);button.clicked.connect(callback);row.addWidget(button)
        layout.addLayout(row);tabs.addTab(page,'Library / Trim');self.refresh_library()

    def refresh_library(self,*_):
        self.player.stop() if hasattr(self,'player') else None
        search=self.filter.text().casefold()
        self.clip_rows=[row for row in self.storage.list() if search in (row['application']+' '+row['created_at']).casefold()]
        self.clips.clear()
        for row in self.clip_rows:self.clips.addItem(f'{row["application"] or "Imported"} | {row["created_at"][:19]} | {Path(row["path"]).name}')

    def select_clip(self,index):
        if 0<=index<len(self.clip_rows):self.player.setSource(QUrl.fromLocalFile(self.clip_rows[index]['path']));self.start.setValue(0)

    def import_file(self):
        path,_=QFileDialog.getOpenFileName(self,'Preview/import video','','Video (*.mkv *.mp4 *.mov)')
        if path:self.player.setSource(QUrl.fromLocalFile(path));self.start.setValue(0)

    def export(self,trim):
        source=self.player.source().toLocalFile()
        if not source:return
        try:
            text=self.tracks.text().strip().lower()
            tracks=None if text=='all' else [] if text=='none' else [int(x.strip()) for x in text.split(',')]
        except ValueError:self.error('Use all, none, or comma-separated audio track numbers.');return
        start,end=(self.start.value(),self.end.value()) if trim else (None,None)
        if self.media_future is not None:self.error('An export is already in progress.');return
        media=MediaService(self.config,self.storage)
        self.media_future=self.media_pool.submit(media.export,source,start,end,tracks)
        self.message.setText('Exporting in background; capture and shortcuts remain available.')

    def set_monitoring(self,enabled):
        if self.future is not None:
            self.auto.blockSignals(True);self.auto.setChecked(self.config.auto_monitor);self.auto.blockSignals(False)
            self.message.setText('Wait for the current operation.');return
        self.config.auto_monitor=enabled
        try:self.config.save(self.path)
        except Exception as error:self.error(error);return
        if self.controller:
            self.controller.enabled=enabled
            if not enabled and self.controller.active:self.operation(self.controller.stop)

    def stop_capture(self):
        if self.future is not None:return
        # Explicit Stop also pauses automatic monitoring to prevent immediate restart.
        self.auto.setChecked(False)
        if self.future is None:self.operation(lambda:self.controller.stop())

    def create_engine(self):
        client=CaptureClient(self.path,Path(self.config.root)/'capture.log')
        self.capabilities=client.capabilities
        self.controller=Controller(self.config,self.storage,client)

    def connect_engine(self):
        if self.future is not None:return
        def connect():
            if self.controller:
                try:self.controller.close()
                except Exception:pass  # Client.close terminates a failed native worker.
            self.controller=None
            self.create_engine()
            return self.controller.tick()
        def done(state):
            self.ready=True;self.update_status(state)
            existing=self.config.encoder
            self.encoder.clear()
            choices=[x for x in self.capabilities['encoders'] if 'h264' in x or 'x264' in x or x in ('obs_qsv11_v2','jim_nvenc')]
            self.encoder.addItems(choices or [existing]);self.encoder.setCurrentText(existing)
            try:self.shortcuts.bind(self.config.hotkey)
            except Exception as error:self.error(error)
        self.ready=False;self.submit(connect,done)

    def submit(self,function,callback=None,quiet=False):
        if self.future is not None:
            if not quiet:self.message.setText('An operation is already in progress.');return
            return
        self.future=(self.pool.submit(function),callback,quiet)
        if not quiet:self.message.setText('Working...')

    def operation(self,function):
        if not self.ready:self.error('Capture engine is not ready. Check capture.log and reconnect.');return
        def work():
            value=function();return value,self.controller.status()
        def done(value):
            result,state=value;self.update_status(state)
            if isinstance(result,dict) and 'path' in result:self.saved(result)
        self.submit(work,done)

    def save_clip(self):
        self.operation(lambda:self.controller.save_clip())

    def saved(self,row):
        self.message.setText('Saved: '+row['path']);self.refresh_library()
        self.tray.showMessage('MasterCut','Saved '+Path(row['path']).name,QSystemTrayIcon.Information,2500)

    def update_status(self,state):
        self.status.setText(f'Buffer: {"ON" if state["buffer_active"] else "off"} | Recording: {"ON" if state["recording_active"] else "off"} | {state.get("application","")}')
        text=state.get('message','Ready')
        if state.get('buffer_active'):
            elapsed=state.get('elapsed_seconds',0)
            text+=f' — warming up' if elapsed<3 else f' — {int(elapsed)} s since capture started (history capped by duration and memory)'
        self.message.setText(text)

    def error(self,error):
        self.message.setText(str(error));QMessageBox.warning(self,'MasterCut',str(error))

    def poll(self):
        if self.media_future is not None and self.media_future.done():
            future=self.media_future;self.media_future=None
            try:self.saved(future.result())
            except Exception as error:self.error(error)
        if self.future and self.future[0].done():
            future,callback,quiet=self.future;self.future=None
            try:
                result=future.result()
                if callback:callback(result)
            except Exception as error:
                if quiet:self.message.setText(str(error))
                else:self.error(error)
        while not self.events.empty():
            self.events.get_nowait()
            if self.future is None and self.ready:self.save_clip()
        self.ticks+=1
        if self.ticks%5==0 and self.ready and not self.exiting and not self.editing and self.future is None:
            self.submit(self.controller.tick,self.update_status,quiet=True)

    def closeEvent(self,event):
        if not self.exiting and self.config.close_to_tray and QSystemTrayIcon.isSystemTrayAvailable():
            self.hide();event.ignore();self.tray.showMessage('MasterCut','Still monitoring in the tray. Use Exit to stop.',QSystemTrayIcon.Information,2000)
        else:
            event.ignore();self.exit_app()

    def exit_app(self):
        if self.future is not None or self.media_future is not None:self.message.setText('Wait for the current operation before exiting.');return
        if QMessageBox.question(self,'Exit MasterCut','Stop capture and discard unsaved replay history? Saved files remain.')!=QMessageBox.Yes:return
        self.exiting=True
        def finish():
            self.shortcuts.close()
            try:
                if self.controller:self.controller.close()
            except Exception as error:
                return str(error)
            return None
        def done(error):
            if error:QMessageBox.warning(self,'Capture shutdown',error+'\nThe capture worker was terminated. Check saved files before retrying.')
            self.tray.hide();self.timer.stop();self.pool.shutdown(wait=False);self.media_pool.shutdown(wait=False);QApplication.quit()
        self.submit(finish,done)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);args=parser.parse_args()
    app=QApplication(sys.argv);app.setQuitOnLastWindowClosed(False)
    lock=QLockFile(str(Path(args.config).resolve())+'.lock')
    if not lock.tryLock(0):
        QMessageBox.information(None,'MasterCut','MasterCut is already running for this configuration. Check the system tray.')
        return 1
    window=Window(args.config);window.show()
    result=app.exec();lock.unlock();return result


if __name__=='__main__':raise SystemExit(main())
