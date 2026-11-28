"""Build explicit native video/audio inputs for a capture worker."""
import json
import os
import subprocess
import sys
from uuid import uuid4

from .WindowRecorder import isolated_window_input


def _pulse_input(pid):
    def entries(kind):
        result = subprocess.run(["pactl", "--format=json", "list", kind], capture_output=True,
                                text=True, timeout=4, check=True)
        return json.loads(result.stdout)
    streams = [s for s in entries("sink-inputs") if
               str(s.get("properties", {}).get("application.process.id")) == str(pid)]
    if not pid or len(streams) != 1:
        raise ValueError("Game audio requires one active PulseAudio stream from the selected PID.")
    stream = streams[0]
    sink = next((s for s in entries("sinks") if str(s["index"]) == str(stream["sink"])), None)
    if not sink:
        raise ValueError("The selected application's audio sink disappeared.")
    return [str(stream["index"]), sink["name"] + ".monitor"]


def capture_inputs(profile, info=None, screen=None, backend="wgc"):
    fps = profile.fps
    env = {}
    if screen is not None:
        x, y, w, h = screen
        if min(w, h) < 2:
            raise ValueError("The selected display is unavailable.")
        if sys.platform == "win32":
            video = ["-f", "gdigrab", "-framerate", str(fps), "-offset_x", str(x), "-offset_y",
                     str(y), "-video_size", f"{w}x{h}", "-i", "desktop"]
        else:
            video = ["-f", "x11grab", "-framerate", str(fps), "-video_size", f"{w}x{h}",
                     "-i", f"{os.environ['DISPLAY']}+{x},{y}"]
    else:
        video, env = isolated_window_input(info.id, backend, fps)

    inputs, names, pipe = [], [], None
    if profile.audio != "off":
        system = profile.audio == "system"
        if not system and (not info or not info.pid):
            raise ValueError("Select an application with an active audio session, or choose a different audio source.")
        if sys.platform == "win32":
            if not system and (not info.executable or "," in info.executable):
                raise ValueError("Game audio requires one identifiable executable.")
            path = '\\\\.\\pipe\\mastercut-' + uuid4().hex
            pipe = (path, 0 if system else info.pid, "" if system else info.executable, system)
        elif system:
            result = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True, check=True, timeout=4)
            inputs.append(["-f", "pulse", "-i", result.stdout.strip() + ".monitor"])
        else:
            env["MASTERCUT_PULSE_STREAM"] = json.dumps(_pulse_input(info.pid))
            path = "MASTER_CUT_PULSE_STREAM"
        if sys.platform == "win32" or not system:
            inputs.append(["-probesize", "32", "-analyzeduration", "0", "-f", "s16le", "-ar", "48000",
                           "-ac", "2", "-i", path])
        names.append("System audio" if system else "Game audio")
    if profile.microphone:
        device = profile.microphone
        inputs.append(["-f", "dshow", "-i", "audio=" + device] if sys.platform == "win32"
                      else ["-f", "pulse", "-i", device])
        names.append("Microphone")
    if inputs:
        clock = ["-thread_queue_size", "128", "-use_wallclock_as_timestamps", "1"]
        video = clock + video
        inputs = [clock + ["-isync", "0"] + a for a in inputs]
    return video, dict(extra_audio=inputs, track_names=tuple(names), pipe_config=pipe, worker_env=env)
