from dataclasses import dataclass, field, asdict
from pathlib import Path
import json
import os
import tempfile


@dataclass(frozen=True)
class Settings:
    root: str
    profile: str = "MasterCut"
    scene_collection: str = "MasterCut"
    desktop_scene: str = "MasterCut Desktop"
    clip_seconds: int = 180
    min_free_mb: int = 1024
    obs_port: int = 4455
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"
    hotkey: str = "<ctrl>+<alt>+s"
    applications: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        if not Path(self.root).is_absolute():
            raise ValueError("root must be an absolute directory")
        if not 1 <= self.clip_seconds <= 600:
            raise ValueError("This prototype supports clips from 1 to 600 seconds")
        if self.min_free_mb < 0 or not 1 <= self.obs_port <= 65535:
            raise ValueError("Invalid disk reserve or OBS port")
        if not self.profile or not self.scene_collection or not self.desktop_scene:
            raise ValueError("OBS profile, collection and desktop scene are required")
        if any(not k or not v for k, v in self.applications.items()):
            raise ValueError("Application mappings require executable and scene names")

    @classmethod
    def load(cls, path):
        return cls(**json.loads(Path(path).read_text(encoding="utf-8")))

    def save(self, path):
        path = Path(path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(asdict(self), file, indent=2)
            os.replace(temp, path)
        finally:
            Path(temp).unlink(missing_ok=True)
