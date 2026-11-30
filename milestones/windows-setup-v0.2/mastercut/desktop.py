"""Small backend control panel; the planned PySide6 editor remains separate."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from .bootstrap import prepare, connect_or_launch, configure_desktop
from .media import MediaService
from .service import RecordingService, ApplicationMonitor, running_applications


class Panel:
    def __init__(self, root, args):
        self.root, self.args = root, args
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.job = None
        self.closed = False
        self.engine = self.service = self.monitor = None
        self.state = {'buffer_active': False, 'recording_active': False}
        root.title('MasterCut - Recording Controls')
        root.geometry('680x510')
        root.minsize(620, 480)
        root.protocol('WM_DELETE_WINDOW', self.close)
        frame = ttk.Frame(root, padding=24)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='MasterCut', font=('Segoe UI', 24, 'bold')).pack(anchor='w')
        ttk.Label(frame, text='Desktop clips and recordings', font=('Segoe UI', 11)).pack(anchor='w', pady=(0, 14))
        self.status = tk.StringVar(value='Preparing your recording setup...')
        ttk.Label(frame, textvariable=self.status, wraplength=610).pack(anchor='w', pady=(0, 12))
        grid = ttk.Frame(frame)
        grid.pack(fill='x')
        self.buttons = []
        actions = [
            ('Connect / Check Setup', self.connect),
            ('Start Clip Buffer', lambda: self.action(lambda: self.service.start_buffer(self.settings.desktop_scene))),
            ('Save Clip Now', lambda: self.action(self.service.save_clip if self.service else None)),
            ('Stop Clip Buffer', lambda: self.action(self.service.stop_buffer if self.service else None)),
            ('Start Desktop Recording', lambda: self.action(lambda: self.service.start_recording(self.settings.desktop_scene))),
            ('Stop Recording', lambda: self.action(self.service.stop_recording if self.service else None)),
            ('Export File to MP4', self.export),
            ('Open Recordings Folder', self.open_folder),
        ]
        for index, (label, command) in enumerate(actions):
            button = ttk.Button(grid, text=label, command=command)
            button.grid(row=index // 2, column=index % 2, sticky='ew', padx=4, pady=5, ipady=6)
            self.buttons.append(button)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)
        self.watch = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame, text='Watch configured games (requires game scenes)', variable=self.watch,
                        command=self.toggle_watch).pack(anchor='w', pady=12)
        ttk.Label(frame, text='Default: first display, system sound, 720p / 30 FPS, up to 3 minutes.\n'
                  'Microphone is off. Press Ctrl+Alt+S to save while the buffer is running.\n'
                  'This panel does not start recording until you choose Start.',
                  wraplength=610).pack(anchor='w')
        self.last = tk.StringVar(value='First launch may take a minute while OBS opens.')
        ttk.Label(frame, textvariable=self.last, wraplength=610).pack(anchor='w', pady=12)
        self.hotkeys = None
        root.bind('<<ClipHotkey>>', lambda _: self.action(self.service.save_clip if self.service else None))
        root.after(100, self.connect)
        root.after(150, self.poll)

    def submit(self, function, success=None, quiet=False):
        if self.job is not None:
            return
        self.job = (self.worker.submit(function), success, quiet)
        for button in self.buttons:
            button.state(['disabled'])
        if not quiet:
            self.status.set('Working...')

    def connect(self):
        def setup():
            self.service = None
            if self.engine is not None:
                self.engine.close()
            self.settings, self.storage, password = prepare(
                self.args.runtime, self.args.obs, self.args.ffmpeg, self.args.ffprobe)
            self.engine = connect_or_launch(self.settings, self.storage, password, self.args.obs)
            configure_desktop(self.engine)
            self.service = RecordingService(self.engine, self.storage)
            self.monitor = ApplicationMonitor(self.service, self.settings.applications)
            return self.service.status()
        def ready(state):
            self.state = state
            self.last.set('Ready. OBS is running with a separate MasterCut configuration.')
            if self.hotkeys is None:
                try:
                    from pynput.keyboard import GlobalHotKeys
                    # Listener only sets a flag; all Tk operations stay on the main thread.
                    self.clip_requested = False
                    self.hotkeys = GlobalHotKeys({self.settings.hotkey: self.request_clip})
                    self.hotkeys.start()
                except Exception as error:
                    self.last.set(f'Buttons work; global hotkey unavailable: {error}')
        self.submit(setup, ready)

    def request_clip(self):
        self.clip_requested = True

    def action(self, function):
        if not self.service or function is None:
            messagebox.showinfo('MasterCut', 'Connect successfully before recording.')
            return
        def work():
            result = function()
            return result, self.service.status()
        def done(value):
            result, self.state = value
            self.last.set(f'Saved: {result["path"]}' if isinstance(result, dict) and 'path' in result else 'Done.')
        self.submit(work, done)

    def export(self):
        if not self.service:
            return
        source = filedialog.askopenfilename(title='Select video to export', filetypes=[('Video', '*.mkv *.mp4 *.mov'), ('All files', '*.*')])
        if source:
            self.submit(lambda: MediaService(self.settings, self.storage).export(source),
                        lambda result: self.last.set(f'Exported: {result["path"]}'))

    def open_folder(self):
        if self.service:
            os.startfile(self.settings.root)

    def toggle_watch(self):
        if not self.monitor:
            self.watch.set(False)
            return
        if self.watch.get() and not self.settings.applications:
            self.watch.set(False)
            messagebox.showinfo('No games configured', 'Desktop recording is ready. To watch a game, add its OBS scene and an applications mapping in mastercut.json. See START-HERE.txt.')
        elif not self.watch.get():
            self.action(self.monitor.close)

    def poll(self):
        if self.job is not None and self.job[0].done():
            future, success, quiet = self.job
            self.job = None
            for button in self.buttons:
                button.state(['!disabled'])
            try:
                result = future.result()
                if success:
                    success(result)
                if self.closed:
                    return
            except Exception as error:
                self.last.set(str(error))
                self.watch.set(False)
                if not quiet:
                    messagebox.showerror('MasterCut', str(error))
            self.status.set(f'Buffer: {"ON" if self.state["buffer_active"] else "off"}    '
                            f'Recording: {"ON" if self.state["recording_active"] else "off"}')
        if getattr(self, 'clip_requested', False):
            self.clip_requested = False
            if self.job is None and self.service:
                self.action(self.service.save_clip)
        if self.watch.get() and self.job is None and self.monitor:
            def tick():
                self.storage.check_space()
                self.monitor.tick(running_applications())
                return self.service.status()
            self.submit(tick, lambda state: setattr(self, 'state', state), quiet=True)
        self.root.after(250, self.poll)

    def close(self):
        if self.job is not None:
            messagebox.showinfo('MasterCut', 'Wait for the current operation to finish before closing.')
            return
        if self.service:
            def finish():
                state = self.service.status()
                if state['recording_active']:
                    self.service.stop_recording()
                if state['buffer_active']:
                    self.service.stop_buffer()
                self.engine.close()
            if not messagebox.askyesno('Close MasterCut?', 'Stop recording and discard unsaved replay history? Saved clips will remain. The separate OBS window stays open.'):
                return
            self.submit(finish, lambda _: self.destroy())
        else:
            self.destroy()

    def destroy(self):
        self.closed = True
        if self.hotkeys:
            self.hotkeys.stop()
        self.worker.shutdown(wait=False)
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser()
    for name in ('runtime', 'obs', 'ffmpeg', 'ffprobe'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    root = tk.Tk()
    Panel(root, args)
    root.mainloop()


if __name__ == '__main__':
    main()
