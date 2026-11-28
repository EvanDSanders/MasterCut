"""Terminal adapter for the same recording service used by the desktop app."""
from functools import partial
from pathlib import Path
import queue
import signal
import sys

from PySide6.QtCore import QCoreApplication, QTimer

from src.Configuration.Config.Profile import Profile, state_dir
from src.Platforms import create_detector
from src.Storage.ClipRepository import ClipRepository
from .Inputs import capture_inputs
from .RecordingService import RecordingService
from .ReplayControls import ReplayControls


def replay(args, rules, minutes, seconds):
    root = Path(args.replay).resolve()
    profile = Profile(media_root=root, cache_root=root, history_minutes=minutes, clip_seconds=seconds,
                      audio="game" if args.game_audio else "off", height=1080)
    qt = QCoreApplication(sys.argv[:1])
    detector = create_detector(rules)
    library = ClipRepository(state_dir()/"clips.sqlite3")
    controls = ReplayControls()
    capture = partial(capture_inputs, backend=args.windows_capture or "gdi")
    service = RecordingService(library, inputs=capture, clips_dir=root/"clips")
    last = None
    exit_code = 0
    def reports():
        nonlocal last, exit_code
        while True:
            try:
                event, value = service.events.get_nowait()
            except queue.Empty:
                return
            if event == "saved":
                print(f"Saved {value}", flush=True)
            elif event == "state":
                if value.label != last:
                    print(value.label, flush=True)
                    last = value.label
            elif event == "library":
                pass
            else:
                print(value, flush=True)
                if event == "error":
                    exit_code = 1
                    qt.quit()
    def tick():
        for event in controls.poll():
            if event in ("save", "history"):
                service.send(event)
            else:
                print(event, flush=True)
        reports()
    detector.focusChanged.connect(lambda info: service.send("focus", info))
    timer = QTimer()
    timer.timeout.connect(tick)
    signal.signal(signal.SIGINT, lambda *_: qt.quit())
    try:
        service.send("recover", profile)
        service.send("rules", rules)
        service.send("arm", profile)
        controls.start()
        detector.start()
        print("Enter saves a replay. H saves available history. Ctrl+C finishes accepted saves.", flush=True)
        timer.start(30)
        qt.exec()
    finally:
        controls.close()
        detector.stop()
        service.close()
        reports()
    return exit_code
