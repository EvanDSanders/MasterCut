"""Report capture prerequisites without opening a recording or registering a shortcut."""
from functools import lru_cache
from importlib import import_module
import os
import platform
import re
import shutil
import subprocess
import sys

from .MediaTools import media_tool


def ffmpeg_help(program, *args):
    result = subprocess.run([program, "-hide_banner", *args], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=10)
    return result.stdout.decode(errors="replace")


@lru_cache(maxsize=4)
def require_wgc(program):
    help_text = ffmpeg_help(program, "-h", "filter=gfxcapture")
    if not re.search(r"^\s*hwnd\s+<", help_text, re.MULTILINE):
        raise RuntimeError("This FFmpeg lacks gfxcapture with hwnd input. Install a Windows FFmpeg build "
                           "that lists hwnd in 'ffmpeg -hide_banner -h filter=gfxcapture', then restart MasterCut.")


def doctor():
    print(f"MasterCut  |  {platform.system()} {platform.release()}  |  Python {platform.python_version()}")
    missing = []
    for name in ("ffmpeg", "ffprobe"):
        try:
            program = media_tool(name)
            print(f"OK  {ffmpeg_help(program, '-version').splitlines()[0]}")
            if name == "ffmpeg":
                encoders = ffmpeg_help(program, "-encoders")
                for encoder in ("libx264", "aac"):
                    if not re.search(r"^\s*\S{6}\s+" + encoder + r"\s", encoders, re.MULTILINE):
                        missing.append(f"The FFmpeg build needs the {encoder} encoder.")
                if sys.platform == "win32":
                    require_wgc(program)
                    print("OK  Windows Graphics Capture with a selected HWND")
        except (OSError, IndexError, RuntimeError, subprocess.SubprocessError) as exc:
            missing.append(str(exc))
    if sys.platform == "win32":
        try:
            import_module("winaudio")
            audio_ready = sys.getwindowsversion().build >= 20348
        except (OSError, ImportError):
            audio_ready = False
        print("Optional process audio  " + ("available for a live test" if audio_ready else
              "needs Windows build 20348 or later and the game audio dependency"))
    elif sys.platform.startswith("linux"):
        try:
            if not os.getenv("DISPLAY") or os.getenv("XDG_SESSION_TYPE") == "wayland":
                raise RuntimeError("Open an X11 desktop session to run window recording.")
            from Xlib import display
            connection = display.Display()
            try:
                if not connection.has_extension("Composite"):
                    raise RuntimeError("Enable the X11 Composite extension for isolated window capture.")
            finally:
                connection.close()
            print("OK  X11 Composite window capture")
        except Exception as exc:
            missing.append(str(exc))
        print("Optional app audio  " + ("PulseAudio tools found" if all(shutil.which(n) for n in ("pactl","parec"))
                                        else "install pactl and parec for per-app audio"))
    else:
        missing.append("Window recording supports Windows and Linux/X11.")
    for problem in missing:
        print(f"NEEDS ATTENTION  {problem}")
    if not missing:
        print("Video prerequisites passed. Test an actual game to check live capture.")
    return int(bool(missing))
