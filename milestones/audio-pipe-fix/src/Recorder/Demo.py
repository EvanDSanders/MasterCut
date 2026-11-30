"""Exercise the real rolling media pipeline with a generated moving test image."""
import time

from .ReplayBuffer import FPS, ReplayBuffer


def run_demo(directory):
    recorder = ReplayBuffer(directory, clip_seconds=3)
    recorder.start_input(["-re", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30"])
    try:
        deadline = time.monotonic() + 20
        while recorder.frames < 4 * FPS:
            recorder.service()
            if recorder.process.poll() is not None:
                raise RuntimeError(f"Demo source exited early. See {recorder.log}")
            if time.monotonic() > deadline:
                raise RuntimeError(f"No timely demo frames. See {recorder.log}")
            time.sleep(0.025)
        recorder.request_save()
    finally:
        messages = recorder.finish()
    for message in messages:
        print(message)
    return int(bool(recorder.failed_saves))
