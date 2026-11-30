from typing import Protocol
from pathlib import Path
import os
import time


class CaptureEngine(Protocol):
    def validate(self): ...
    def status(self) -> dict: ...
    def start_buffer(self, scene: str): ...
    def stop_buffer(self): ...
    def save_clip(self) -> Path: ...
    def start_recording(self, scene: str): ...
    def stop_recording(self) -> Path: ...


class ObsCapture:
    """Controls an explicitly configured local OBS instance; never rewrites its profile."""

    def __init__(self, settings, storage, client=None, save_timeout=30):
        self.settings, self.storage = settings, storage
        self.save_timeout = save_timeout
        if client is None:
            import obsws_python
            client = obsws_python.ReqClient(
                host="127.0.0.1", port=settings.obs_port,
                password=os.environ.get("MASTERCUT_OBS_PASSWORD", ""), timeout=5)
        self.client = client

    def call(self, request, **data):
        return self.client.send(request, data or None, raw=True) or {}

    def param(self, category, name):
        value = self.call("GetProfileParameter", parameterCategory=category, parameterName=name)
        return value.get("parameterValue") or value.get("defaultParameterValue")

    def validate_identity(self):
        s = self.settings
        if self.call("GetProfileList")["currentProfileName"] != s.profile:
            raise RuntimeError("Select the dedicated MasterCut OBS profile")
        if self.call("GetSceneCollectionList")["currentSceneCollectionName"] != s.scene_collection:
            raise RuntimeError("Select the dedicated MasterCut scene collection")

    def validate(self):
        self.validate_identity()
        s = self.settings
        if self.param("Output", "Mode") != "Simple":
            raise RuntimeError("Prototype requires OBS Simple output mode")
        path = self.param("SimpleOutput", "FilePath")
        if not path or Path(path).resolve() != self.storage.recordings:
            raise RuntimeError(f"Set OBS recording path to {self.storage.recordings}")
        if self.param("SimpleOutput", "RecFormat2") != "mkv":
            raise RuntimeError("Set OBS recording format to MKV")
        if str(self.param("Video", "AutoRemux")).lower() in ("true", "1"):
            raise RuntimeError("Disable OBS automatic remux; use MasterCut export")
        if str(self.param("SimpleOutput", "RecRB")).lower() not in ("true", "1"):
            raise RuntimeError("Enable OBS Replay Buffer")
        if int(self.param("SimpleOutput", "RecRBTime") or 0) != s.clip_seconds:
            raise RuntimeError(f"Set OBS replay duration to {s.clip_seconds} seconds")
        names = {scene["sceneName"] for scene in self.call("GetSceneList")["scenes"]}
        needed = {s.desktop_scene, *s.applications.values()}
        if not needed <= names:
            raise RuntimeError(f"Missing OBS scenes: {sorted(needed - names)}")
        self.storage.check_space()

    def status(self):
        return {"buffer_active": self.call("GetReplayBufferStatus")["outputActive"],
                "recording_active": self.call("GetRecordStatus")["outputActive"]}

    def select_scene(self, scene):
        self.validate()
        if scene not in {self.settings.desktop_scene, *self.settings.applications.values()}:
            raise ValueError("Scene is not configured in MasterCut")
        if any(self.status().values()):
            raise RuntimeError("Stop active recording/buffer before changing capture source")
        self.call("SetCurrentProgramScene", sceneName=scene)

    def start_buffer(self, scene):
        self.select_scene(scene)
        self.call("StartReplayBuffer")

    def stop_buffer(self):
        self.validate_identity()
        self.call("StopReplayBuffer")

    def last_replay(self):
        return self.call("GetLastReplayBufferReplay").get("savedReplayPath", "")

    def save_clip(self):
        self.validate()
        if not self.status()["buffer_active"]:
            raise RuntimeError("Replay buffer is not running")
        previous = self.last_replay()
        self.call("SaveReplayBuffer")
        deadline = time.monotonic() + self.save_timeout
        while time.monotonic() < deadline:
            current = self.last_replay()
            if current and current != previous:
                path = self.storage.inside(current)
                if path.suffix.lower() != ".mkv":
                    raise RuntimeError("OBS returned a non-MKV clip")
                if path.is_file() and path.stat().st_size:
                    return path
            time.sleep(0.1)
        raise TimeoutError("OBS did not confirm a new replay file; check OBS before retrying")

    def start_recording(self, scene):
        self.select_scene(scene)
        self.call("StartRecord")

    def stop_recording(self):
        self.validate_identity()
        path = self.storage.inside(self.call("StopRecord")["outputPath"])
        return path

    def close(self):
        self.client.disconnect()
