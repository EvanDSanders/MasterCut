from threading import RLock


class RecordingService:
    """Serializes commands from a UI, watcher, or hotkey worker."""
    def __init__(self, engine, storage):
        self.engine, self.storage = engine, storage
        self._lock = RLock()
        self._application = ""

    def status(self):
        with self._lock, self.storage.command_lock():
            return self.engine.status()

    def start_buffer(self, scene, application=""):
        with self._lock, self.storage.command_lock():
            self.storage.check_space()
            self.engine.start_buffer(scene)
            self._application = application

    def stop_buffer(self):
        with self._lock, self.storage.command_lock():
            self.engine.stop_buffer()
            self._application = ""

    def save_clip(self):
        with self._lock, self.storage.command_lock():
            self.storage.check_space()
            return self.storage.register(self.engine.save_clip(), self._application)

    def start_recording(self, scene):
        with self._lock, self.storage.command_lock():
            self.storage.check_space()
            self.engine.start_recording(scene)

    def stop_recording(self):
        with self._lock, self.storage.command_lock():
            return self.storage.register(self.engine.stop_recording(), kind="recording")


class ApplicationMonitor:
    """First matching executable wins; active sessions are never switched mid-recording."""
    def __init__(self, service, applications):
        self.service = service
        self.applications = applications
        self.active = None

    def tick(self, running_names):
        names = {name.casefold() for name in running_names}
        if self.active is not None:
            if self.active.casefold() not in names:
                self.service.stop_buffer()
                self.active = None
            return
        if any(self.service.status().values()):
            return
        for executable, scene in self.applications.items():
            if executable.casefold() in names:
                self.service.start_buffer(scene, executable)
                self.active = executable
                return

    def close(self):
        if self.active is not None:
            self.service.stop_buffer()
            self.active = None


def running_applications():
    import psutil
    names = set()
    for process in psutil.process_iter(["name"]):
        try:
            if process.info["name"]:
                names.add(process.info["name"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return names
