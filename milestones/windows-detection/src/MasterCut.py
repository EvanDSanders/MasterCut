"""Run the MasterCut foreground-window monitor."""
import argparse
import signal
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", help="window title substring, class, or glob to match")
    parser.add_argument("--match", choices=("substring", "class", "glob"), default="substring")
    args = parser.parse_args()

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
    heartbeat.timeout.connect(lambda: None)
    heartbeat.start(250)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    detector.start()
    try:
        print("Monitoring foreground windows. Press Ctrl+C to quit.", flush=True)
        return app.exec()
    finally:
        detector.stop()


if __name__ == "__main__":
    sys.exit(main())
