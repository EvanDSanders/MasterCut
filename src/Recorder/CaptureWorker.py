"""Own native capture streams and release them when the controller pipe closes."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def run_worker(command):
    from src.Recorder.GameAudio import GameAudioPipe

    stop = threading.Event()
    pump_done = threading.Event()
    errors = []
    audio = pulse = child = None
    read_fds = []
    owned_streams = []
    try:
        settings = os.environ.pop("MASTERCUT_AUDIO_PIPE", None)
        if settings:
            audio = GameAudioPipe(*json.loads(settings))
        options = {}
        spec = os.environ.pop("MASTERCUT_XPIXMAP", None)
        if spec:
            from src.Platforms.LinuxX11.WindowFrames import capture
            reader, writer = os.pipe()
            read_fds.append(reader)
            sink = os.fdopen(writer, "wb", buffering=0)
            command[command.index("MASTER_CUT_X_PIXMAP")] = f"pipe:{reader}"
            def pump():
                try:
                    capture(json.loads(spec), sink, stop)
                except BrokenPipeError:
                    pass
                except Exception as exc:
                    errors.append(str(exc))
                finally:
                    pump_done.set()
            threading.Thread(target=pump, daemon=True).start()
        stream = os.environ.pop("MASTERCUT_PULSE_STREAM", None)
        if stream:
            index, monitor = json.loads(stream)
            pulse = subprocess.Popen(["parec", "--raw", "--format=s16le", "--rate=48000", "--channels=2",
                                      "--device", monitor, "--monitor-stream=" + index],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
            owned_streams.append(pulse.stdout)
            command[command.index("MASTER_CUT_PULSE_STREAM")] = f"pipe:{pulse.stdout.fileno()}"
        if read_fds or owned_streams:
            options["pass_fds"] = (*read_fds, *(s.fileno() for s in owned_streams))
        child = subprocess.Popen(command, stdin=subprocess.PIPE, **options)
        for fd in read_fds:
            os.close(fd)
        read_fds.clear()
        for s in owned_streams:
            s.close()

        def watch_controller():
            try:
                while os.read(0, 1) not in (b"", b"q"):
                    pass
            finally:
                stop.set()

        threading.Thread(target=watch_controller, daemon=True).start()
        while not stop.wait(0.035):
            if audio and audio.error:
                errors.append(audio.error)
                break
            if pulse and pulse.poll() is not None:
                errors.append("Selected application audio stream ended.")
                break
            if pump_done.is_set() or child.poll() is not None:
                break
        stop.set()
        if audio:
            audio.stop.set()
        if pulse and pulse.poll() is None:
            pulse.terminate()
        if child.poll() is None:
            try:
                child.stdin.write(b"q\n")
                child.stdin.flush()
            except OSError:
                pass
        try:
            result = child.wait(timeout=7)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            errors.append("Timed out stopping FFmpeg.")
            result = 1
        if errors:
            print("; ".join(errors), file=sys.stderr, flush=True)
        return 1 if errors else result
    finally:
        stop.set()
        for fd in read_fds:
            os.close(fd)
        for s in owned_streams:
            s.close()
        if audio:
            audio.stop.set()
        if pulse is not None:
            if pulse.poll() is None:
                pulse.kill()
            pulse.wait()
        if child is not None:
            child.stdin.close()


if __name__ == "__main__":
    sys.exit(run_worker(sys.argv[1:]))
