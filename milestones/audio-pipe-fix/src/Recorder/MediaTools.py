"""Media tool lookup and child lifetime for the source and portable builds."""
from pathlib import Path
import shutil
import subprocess
import sys


def media_tool(name):
    if getattr(sys, "frozen", False) and sys.platform == "win32":
        bundled = Path(sys.executable).parent / "media" / (name + ".exe")
        if bundled.is_file():
            return str(bundled)
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"Install {name} and add it to PATH.")
    return path


def start_capture_process(command, **options):
    if getattr(sys, "frozen", False):
        worker = [sys.executable, "--capture-worker"]
        command = command[1:]
    else:
        worker = [sys.executable, str(Path(__file__).with_name("CaptureWorker.py").resolve())]
    return subprocess.Popen([*worker, *command], stdin=subprocess.PIPE,
                            **options, **isolated_process_options())


def isolated_process_options():
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}
