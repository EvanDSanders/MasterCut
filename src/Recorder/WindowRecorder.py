"""One explicitly armed, video-only window capture for the backend proof."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp

from .MediaTools import isolated_process_options, media_tool, start_capture_process


def window_input(window_id, platform, display=None, backend="gdi", fps=30):
    if window_id <= 0:
        raise ValueError("Capture requires a nonzero native window ID.")
    if backend == "wgc":
        if platform != "win32":
            raise ValueError("Windows Graphics Capture requires Windows.")
        graph = (f"gfxcapture=hwnd={window_id}:capture_cursor=0:max_framerate={fps},"
                 "hwdownload,format=bgra,format=yuv420p")
        return ["-f", "lavfi", "-i", graph]
    if platform == "win32":
        return ["-f", "gdigrab", "-framerate", str(fps), "-draw_mouse", "0",
                "-i", f"hwnd={window_id}"]
    if platform.startswith("linux") and display:
        return ["-f", "x11grab", "-framerate", str(fps), "-draw_mouse", "0",
                "-window_id", str(window_id), "-i", display]
    raise ValueError("Window recording requires Windows or an X11 display.")


def isolated_window_input(window_id, backend, fps):
    if sys.platform == "win32":
        if backend == "wgc":
            from .Diagnostics import require_wgc
            require_wgc(media_tool("ffmpeg"))
        return window_input(window_id, sys.platform, backend=backend, fps=fps), {}
    from src.Platforms.LinuxX11.WindowFrames import geometry
    width, height = geometry(window_id)
    source = ["-f", "rawvideo", "-pixel_format", "bgr0", "-video_size", f"{width}x{height}",
              "-framerate", str(fps), "-i", "MASTER_CUT_X_PIXMAP"]
    return source, {"MASTERCUT_XPIXMAP": json.dumps([window_id, width, height, fps])}


class WindowRecorder:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.process = None
        self.session = None
        self.ffmpeg = media_tool("ffmpeg")
        self.ffprobe = media_tool("ffprobe")

    def start(self, window_id, backend="gdi"):
        source, env = isolated_window_input(window_id, backend, 30)
        self.start_input(source, env)

    def start_input(self, source, worker_env=None):
        if self.process is not None:
            raise RuntimeError("A capture is already open.")
        self.root.mkdir(parents=True, exist_ok=True)
        self.session = Path(mkdtemp(prefix="capture-", dir=self.root))
        self.partial = self.session / "recording.partial.mkv"
        self.log = self.session / "ffmpeg.log"
        command = [self.ffmpeg, "-hide_banner", "-loglevel", "warning", "-nostats", "-n",
                   *source, "-map", "0:v:0", "-an", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                   "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                   "-b:v", "8M", "-g", "60", "-f", "matroska", str(self.partial)]
        with self.log.open("wb") as log:
            # The parent owns Ctrl+C and asks FFmpeg to write the MKV trailer.
            self.process = start_capture_process(command, stdout=subprocess.DEVNULL, stderr=log,
                                                 env={**os.environ, **(worker_env or {})})

    def finish(self):
        process = self.process
        if process is None:
            raise RuntimeError("No open capture.")
        try:
            try:
                process.communicate(b"q\n", timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                raise RuntimeError(f"Recorder timed out. Inspect {self.session}")
            if process.returncode:
                raise RuntimeError(f"FFmpeg exited with {process.returncode}. See {self.log}")
            probe = subprocess.run(
                [self.ffprobe, "-v", "error", "-select_streams", "v:0",
                 "-read_intervals", "%+#10", "-show_entries", "frame=width",
                 "-of", "csv=p=0", str(self.partial)],
                capture_output=True, timeout=10, **isolated_process_options())
            if probe.returncode or not probe.stdout.strip():
                raise RuntimeError(f"No decodable video frame. See {self.log}")
            output = self.session / "recording.mkv"
            self.partial.rename(output)
            return output
        finally:
            self.process = None
