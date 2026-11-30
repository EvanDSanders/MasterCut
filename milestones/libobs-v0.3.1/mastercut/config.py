from dataclasses import asdict, dataclass, field
from pathlib import Path
import json
import os
import tempfile


@dataclass
class Application:
    path: str
    name: str
    enabled: bool = True
    kind: str = 'window_capture'

    def validate(self):
        if not Path(self.path).is_absolute() or not self.name.strip():
            raise ValueError('Applications require an absolute executable path and a name')
        if self.kind not in ('window_capture', 'game_capture'):
            raise ValueError('Unsupported capture method')


@dataclass
class Config:
    root: str
    runtime: str
    ffmpeg: str = 'ffmpeg'
    ffprobe: str = 'ffprobe'
    applications: list[Application] = field(default_factory=list)
    auto_monitor: bool = True
    clip_seconds: int = 180
    buffer_mb: int = 512
    fps: int = 30
    width: int = 1280
    height: int = 720
    bitrate_kbps: int = 8000
    encoder: str = 'obs_x264'
    hotkey: str = 'Ctrl+Alt+S'
    min_free_mb: int = 1024
    application_audio: bool = True
    microphone: bool = False
    close_to_tray: bool = True

    def validate(self):
        if not Path(self.root).is_absolute() or not Path(self.runtime).is_absolute():
            raise ValueError('Data and runtime directories must be absolute')
        if not 1 <= self.clip_seconds <= 600 or not 32 <= self.buffer_mb <= 2048:
            raise ValueError('Clip duration must be 1–600 seconds and buffer memory 32–2048 MB')
        if self.fps not in (30, 60) or (self.width, self.height) not in ((1280,720), (1920,1080), (2560,1440)):
            raise ValueError('Unsupported FPS or resolution')
        if not 500 <= self.bitrate_kbps <= 100000 or self.min_free_mb < 0:
            raise ValueError('Invalid bitrate or disk reserve')
        seen = set()
        for app in self.applications:
            app.validate()
            key = os.path.normcase(str(Path(app.path).resolve())).casefold()
            if key in seen:
                raise ValueError('That application is already in the list')
            seen.add(key)
        from .hotkeys import parse_hotkey
        parse_hotkey(self.hotkey)

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        data['applications'] = [Application(**item) for item in data.get('applications', [])]
        config = cls(**data)
        config.validate()
        return config

    def save(self, path):
        self.validate()
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                json.dump(asdict(self), stream, indent=2)
            os.replace(name, path)
        finally:
            Path(name).unlink(missing_ok=True)
