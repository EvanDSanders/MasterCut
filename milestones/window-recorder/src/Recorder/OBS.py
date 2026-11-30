"""One silent Windows window recording, owned by the Qt event-loop thread."""
from pathlib import Path
import tempfile
import threading
import time

from pylibobs import AudioEncoder, BoundsType, OBSContext, Output, Scene, Source, VideoEncoder
from pylibobs._ffi import ffi, get_lib
from pylibobs._lib import get_bundled_modules
import av


def window_selector(info):
    if not all((info.title, info.wm_class, info.executable)):
        raise ValueError("OBS needs a readable window title, class, and executable.")
    # OBS win-capture uses escaped title:class:executable fields.
    return ":".join(field.replace("#", "#22").replace(":", "#3A")
                    for field in (info.title, info.wm_class, info.executable))


def load_capture_modules():
    # Skip OBS Studio frontend plugins in this headless Qt process.
    required = {"win-capture", "obs-ffmpeg", "obs-x264"}
    lib = get_lib()
    for name, binary, data in get_bundled_modules():
        if name not in required:
            continue
        module = ffi.new("obs_module_t **")
        if lib.obs_open_module(module, binary.encode(), data.encode()) or not lib.obs_init_module(module[0]):
            raise RuntimeError(f"Could not load the OBS plugin {name}.")
        required.remove(name)
    if required:
        raise RuntimeError(f"Missing OBS plugins: {', '.join(sorted(required))}")
    lib.obs_post_load_modules()


def verify_video(path):
    with av.open(str(path)) as media:
        if "matroska" not in media.format.name or not media.streams.video:
            raise RuntimeError("Output is missing a Matroska video stream.")
        if next(media.decode(video=0), None) is None:
            raise RuntimeError("Output contains no decodable video frames.")


class WindowRecording:
    def __init__(self, destination):
        self.destination = Path(destination).resolve()
        if self.destination.suffix.lower() != ".mkv":
            raise ValueError("Choose a recording filename ending in .mkv.")
        if self.destination.exists():
            raise FileExistsError(f"File already exists: {self.destination}")
        self.context = OBSContext()
        self.source = None
        self.output = None
        self.started = False
        self.partial = None
        self.stopped = threading.Event()

    def select(self, info, read_window):
        """Latch the first match. Later focus changes never update the OBS source."""
        if self.source is not None:
            return
        self.context.startup()
        self.context.set_video(width=1280, height=720, fps_num=30)
        self.context.set_audio()
        load_capture_modules()
        # Startup can take long enough for a launch window's title to change.
        current = read_window(info.id)
        if current is None or current.pid != info.pid:
            raise RuntimeError("The selected window closed before recording could start.")
        selector = window_selector(current)
        self.selected = current
        self.read_window = read_window
        scene = Scene.create("MasterCut")
        self.source = Source.create("window_capture", "Selected window", {
            "window": selector, "priority": 0, "method": 2, "capture_audio": False,
        })
        item = scene.add(self.source)
        item.bounds_type = BoundsType.SCALE_INNER
        item.bounds = (1280, 720)
        # pylibobs 32 exposes the global program channel through its CFFI binding.
        get_lib().obs_set_output_source(0, scene.as_source()._ptr)
        self.deadline = time.monotonic() + 15

    def poll(self):
        """Wait for a usable source before creating the file. Called on each Qt tick."""
        if self.source is None:
            return
        current = self.read_window(self.selected.id)
        if current is None or current.pid != self.selected.pid:
            if self.started:
                return True  # Finalize the clip when the original window closes.
            raise RuntimeError("The window closed before OBS could capture it.")
        if self.started:
            if self.stopped.is_set():
                raise RuntimeError(self.output.last_error or "OBS stopped unexpectedly.")
            return
        if self.source.width and self.source.height:
            self._start_output()
            print(f"Recording to {self.destination}. Press Ctrl+C to save.", flush=True)
        elif current.title != self.selected.title:
            # Follow title changes on this same HWND during initial acquisition.
            self.selected = current
            self.source.update({"window": window_selector(current)})
        if not self.started and time.monotonic() >= self.deadline:
            raise RuntimeError("OBS received no window frames. Restore the target window and retry.")

    def _start_output(self):
        self.destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.destination.parent, prefix=self.destination.stem + "-",
                                         suffix=".partial.mkv", delete=False) as pending:
            self.partial = Path(pending.name)
        self.output = Output.create("ffmpeg_muxer", "MasterCut recording", {"path": str(self.partial)})
        self.output.set_video_encoder(VideoEncoder.create("obs_x264", "H.264", {
            "rate_control": "CRF", "crf": 22, "preset": "veryfast",
        }))
        # The muxer uses an audio encoder. No microphone or desktop source is attached.
        self.output.set_audio_encoder(AudioEncoder.create("ffmpeg_aac", "Silent AAC", {"bitrate": 128}))
        self.output.connect_signal("stop", lambda _: self.stopped.set())
        if not self.output.start():
            raise RuntimeError(self.output.last_error or "OBS could not start the MKV output.")
        self.started = True

    def close(self, *, publish):
        """Publish only a finished recording. Retain nonempty partial files on failure."""
        try:
            if self.started:
                if self.stopped.is_set():
                    raise RuntimeError(self.output.last_error or "Recording stopped before finalization.")
                self.output.stop(wait=False)
                if not self.stopped.wait(15):
                    self.output.force_stop()
                    raise RuntimeError("Timed out finalizing the recording.")
                if self.output.last_error:
                    raise RuntimeError(self.output.last_error)
                if not self.output.total_frames:
                    raise RuntimeError("No video frames were written.")
        finally:
            self.context.shutdown()
            if self.partial and self.partial.exists() and self.partial.stat().st_size == 0:
                self.partial.unlink()
        if self.started and publish:
            if not self.partial.exists():
                raise RuntimeError("OBS produced no recording file.")
            verify_video(self.partial)
            # Windows rename refuses to replace a destination created by another run.
            self.partial.rename(self.destination)
            print(f"Saved {self.destination}", flush=True)
