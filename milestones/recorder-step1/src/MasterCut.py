"""Run the MasterCut foreground-window monitor."""
import argparse
import signal
import sys
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", help="window title substring, class, or glob to match")
    parser.add_argument("--match", choices=("substring", "class", "glob"), default="substring")
    parser.add_argument("--record", metavar="DIRECTORY",
                        help="record the first matched window until Ctrl+C")
    args = parser.parse_args()
    if args.record and not args.target:
        parser.error("--record requires --target")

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

    recorder = None
    if args.record:
        from src.Recorder.WindowRecorder import WindowRecorder
        try:
            recorder = WindowRecorder(args.record)
        except RuntimeError as exc:
            parser.exit(1, f"{exc}\n")

    exit_code = 0

    def start_capture(rule, info):
        nonlocal exit_code
        if recorder.process is not None or exit_code:
            return
        try:
            recorder.start(info.id)
            print(f"Starting capture of {info.title!r} (ID {info.id}). Press Ctrl+C to save.", flush=True)
        except (ValueError, OSError, RuntimeError) as exc:
            print(exc, file=sys.stderr)
            exit_code = 1
            app.quit()

    def tick():
        if recorder and recorder.process and recorder.process.poll() is not None:
            print("Capture input ended.", flush=True)
            app.quit()

    if recorder:
        detector.windowFocused.connect(start_capture)
    detector.focusChanged.connect(show_window)
    detector.windowFocused.connect(lambda rule, info: print(f"Entered target: {rule.name}", flush=True))
    detector.windowUnfocused.connect(lambda rule: print(f"Left target: {rule.name}", flush=True))
    # Give Python a chance to dispatch Ctrl+C even when the X11 desktop is idle.
    heartbeat = QTimer()
    heartbeat.timeout.connect(tick)
    heartbeat.start(250)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    try:
        detector.start()
        print("Monitoring foreground windows. Press Ctrl+C to quit.", flush=True)
        if not exit_code:
            exit_code = app.exec()
    finally:
        detector.stop()
        if recorder and recorder.process is not None:
            try:
                print(f"Saved {recorder.finish()}", flush=True)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                print(exc, file=sys.stderr)
                exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
