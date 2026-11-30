"""Stop FFmpeg when the controller exits, including loss of the control pipe."""
import json
import os
import subprocess
import sys
import threading


def run_worker(command):
    # FFmpeg receives its own stdin. The parent's pipe is exclusively a lifetime
    # signal: an explicit q and an EOF from a crashed parent both end capture.
    audio = None
    settings = os.environ.pop("MASTERCUT_AUDIO_PIPE", None)
    if settings:
        if __package__:
            from .GameAudio import GameAudioPipe
        else:
            from GameAudio import GameAudioPipe
        audio = GameAudioPipe(*json.loads(settings))
    child = subprocess.Popen(command, stdin=subprocess.PIPE)
    stop = threading.Event()

    def watch_controller():
        try:
            while True:
                byte = os.read(0, 1)
                if not byte or byte == b"q":
                    return
        finally:
            stop.set()

    threading.Thread(target=watch_controller, daemon=True).start()
    try:
        while not stop.wait(0.05):
            if audio and audio.error:
                print(f"Game audio failed: {audio.error}", file=sys.stderr, flush=True)
                break
            if child.poll() is not None:
                return child.returncode
        if audio:
            audio.stop.set()
        if child.poll() is None:
            try:
                child.stdin.write(b"q\n")
                child.stdin.flush()
            except OSError:
                pass
        try:
            result = child.wait(timeout=6)
            return 1 if audio and audio.error else result
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            return 1
    finally:
        child.stdin.close()


if __name__ == "__main__":
    sys.exit(run_worker(sys.argv[1:]))
