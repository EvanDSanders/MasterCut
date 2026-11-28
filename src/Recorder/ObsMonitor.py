"""Run the MasterCut foreground-window monitor."""
import argparse
from datetime import datetime
from pathlib import Path
import signal
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", help="window title substring, class, or glob to match")
    parser.add_argument("--match", choices=("substring", "class", "glob"), default="substring")
    parser.add_argument("--record", nargs="?", const="", metavar="FILE.mkv",
                        help="record the first matched window until Ctrl+C (Windows)")
    args = parser.parse_args(argv)
    recording = None
    if args.record is not None:
        if sys.platform != "win32" or not args.target:
            parser.error("--record requires Windows and --target")
        destination = args.record or Path("Recordings") / datetime.now().strftime("Clip-%Y%m%d-%H%M%S-%f.mkv")
        try:
            from src.Recorder.OBS import WindowRecording
            recording = WindowRecording(destination)
        except ImportError as exc:
            parser.exit(1, f"Recorder dependency unavailable: {exc}. Install requirements-obs.txt.\n")
        except (OSError, ValueError) as exc:
            parser.exit(1, f"{exc}\n")

    from PySide6.QtCore import QCoreApplication, QTimer
    from src.Configuration.DataTypes.Window import Window

    from src.Platforms import create_detector

    app = QCoreApplication([sys.argv[0]])
    rules = [Window(match_type=args.match, pattern=args.target, name=args.target)] if args.target else []
    try:
        detector = create_detector(rules)
    except RuntimeError as exc:
        parser.exit(1, f"{exc}\n")

    def show_window(info):
        print(f"Focus: {info.title!r}  [{info.wm_class}]  {info.executable}"
              if info else "Focus: no active window", flush=True)

    detector.focusChanged.connect(show_window)
    detector.windowFocused.connect(lambda rule, info: print(f"Entered target: {rule.name}", flush=True))
    detector.windowUnfocused.connect(lambda rule: print(f"Left target: {rule.name}", flush=True))
    # Give Python a chance to dispatch Ctrl+C even when the X11 desktop is idle.
    heartbeat = QTimer()
    failed = False

    def fail(exc):
        nonlocal failed
        failed = True
        print(f"Recording failed: {exc}", file=sys.stderr, flush=True)
        app.quit()

    def select_window(rule, info):
        try:
            recording.select(info, detector.windowInfo)
        except Exception as exc:
            fail(exc)

    def tick():
        if recording and not failed:
            try:
                if recording.poll():
                    app.quit()
            except Exception as exc:
                fail(exc)

    if recording:
        detector.windowFocused.connect(select_window)
        print(f"Waiting for {args.target!r}. Focus the window to start recording.", flush=True)
    heartbeat.timeout.connect(tick)
    heartbeat.start(250)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    try:
        detector.start()
        if not failed:
            if not recording:
                print("Monitoring foreground windows. Press Ctrl+C to quit.", flush=True)
            app.exec()
    finally:
        detector.stop()
        if recording:
            try:
                recording.close(publish=not failed)
            except Exception as exc:
                fail(exc)
            if recording.partial and recording.partial.exists():
                print(f"Unfinalized recording: {recording.partial}", file=sys.stderr)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
