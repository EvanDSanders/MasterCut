import os
from pathlib import Path
import time


def key(path):
    return os.path.normcase(str(Path(path).resolve())).casefold()


def running_processes():
    import psutil
    result = []
    for process in psutil.process_iter(['pid','name','exe']):
        try:
            data = process.info
            if data['exe']:
                result.append({'pid':data['pid'],'name':data['name'] or Path(data['exe']).name,'path':data['exe']})
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            pass
    return result


def choose_target(app, processes, windows):
    matching = [p for p in processes if key(p['path']) == key(app.path)]
    if not matching:
        return None
    basename = Path(app.path).name.casefold()
    # The plugin window selector encodes executable name rather than a full path.
    # Refuse a same-name/different-path ambiguity instead of recording the wrong app.
    if any(Path(p['path']).name.casefold() == basename and key(p['path']) != key(app.path) for p in processes):
        raise RuntimeError(f'Ambiguous executable name: {basename}. Close the other application before recording.')
    for window in windows:
        if window['value'].rsplit(':',1)[-1].casefold() == basename:
            return {'kind':app.kind,'window':window['value']}
    return None


class Controller:
    def __init__(self, config, storage, client):
        self.config, self.storage, self.client = config, storage, client
        self.active = None
        self.manual = False
        self.enabled = config.auto_monitor
        self.retry_after = 0
        self.message = 'Watching for selected applications' if self.enabled else 'Automatic monitoring paused'

    def status(self):
        result = self.client.call('status')
        result.update(application=self.active.name if self.active else 'Desktop' if self.manual else '', message=self.message)
        return result

    def tick(self, processes=None):
        processes = running_processes() if processes is None else processes
        state = self.client.call('status')
        if state['buffer_active'] or state['recording_active']:
            try:
                self.storage.check_space()
            except OSError:
                self.stop()
                self.enabled = False
                raise RuntimeError('Capture stopped because disk space is low. Free space, then enable monitoring.')
            selected = {key(app.path) for app in self.config.applications if app.enabled}
            if self.active and (key(self.active.path) not in selected or not any(key(p['path']) == key(self.active.path) for p in processes)):
                self.stop()
                self.message = 'Application exited; unsaved replay history discarded'
            return self.status()
        if self.active or self.manual:
            self.stop()
            self.retry_after = time.monotonic()+10
            raise RuntimeError('Capture stopped unexpectedly; see capture.log')
        if not self.enabled:
            self.message = 'Automatic monitoring paused'
            return self.status()
        if time.monotonic() < self.retry_after:
            return self.status()
        waiting = False
        for app in self.config.applications:
            if not app.enabled or not any(key(p['path']) == key(app.path) for p in processes):
                continue
            try:
                target = choose_target(app, processes, self.client.call('windows', kind=app.kind))
                if target is None:
                    self.message = f'Waiting for a capturable window: {app.name}'
                    waiting = True
                    continue
                self.storage.check_space()
                self.client.call('start', target=target)
                self.active = app
                self.message = f'Automatically buffering {app.name}'
                return self.status()
            except Exception:
                self.retry_after = time.monotonic()+10
                raise
        if not waiting:
            self.message = 'Watching for selected applications'
        return self.status()

    def start_desktop(self, recording=False, monitor=0):
        state = self.client.call('status')
        if state['buffer_active'] or state['recording_active']:
            raise RuntimeError('Stop the active capture before selecting desktop recording')
        self.storage.check_space()
        self.client.call('start', target={'kind':'monitor_capture','monitor':monitor}, recording=recording)
        self.manual = True
        self.message = 'Recording desktop' if recording else 'Buffering desktop'

    def save_clip(self):
        self.storage.check_space()
        path = self.client.call('save')
        return self.storage.register(path, self.active.name if self.active else 'Desktop')

    def stop(self):
        path = self.client.call('stop')
        if path:
            self.storage.register(path, self.active.name if self.active else 'Desktop', 'recording')
        self.active = None
        self.manual = False
        self.message = 'Capture stopped'

    def pause(self, paused):
        return self.client.call('pause', paused=paused)

    def close(self):
        try:
            self.stop()
        finally:
            self.client.close()
