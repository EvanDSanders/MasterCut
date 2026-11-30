"""Monitor window focus, record one window, or save its recent video."""
import argparse
import signal
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", help="window title substring, class, or glob to match")
    parser.add_argument("--match", choices=("substring", "class", "glob"), default="substring")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--record", metavar="DIRECTORY", help="record the first matched window until Ctrl+C")
    modes.add_argument("--replay", metavar="DIRECTORY", help="buffer the first matched window for replay saves")
    modes.add_argument("--demo", metavar="DIRECTORY", help="save a generated 3-second replay and exit")
    parser.add_argument("--clip-seconds", type=int, choices=(15, 30, 60, 180))
    parser.add_argument("--history-minutes", type=int, help="rolling retention in minutes (1–120, default 60)")
    parser.add_argument("--windows-capture", choices=("gdi", "wgc"),
                        help="Windows capture method: gdi (default) or wgc for game windows")
    parser.add_argument("--game-audio", action="store_true", help="include isolated Windows game audio in replays")
    args = parser.parse_args()
    if args.game_audio and (sys.platform != "win32" or not args.replay):
        parser.error("--game-audio requires a Windows replay session")
    if args.windows_capture and (sys.platform != "win32" or not (args.record or args.replay)):
        parser.error("--windows-capture requires a Windows --record or --replay session")
    if (args.record or args.replay) and not args.target:
        parser.error("window recording requires --target")
    if (args.clip_seconds is not None or args.history_minutes is not None) and not args.replay:
        parser.error("replay settings require --replay")
    minutes = 60 if args.history_minutes is None else args.history_minutes
    seconds = args.clip_seconds or 30
    if not 1 <= minutes <= 120 or seconds > minutes * 60:
        parser.error("history must be 1–120 minutes and at least as long as the replay")
    if args.demo:
        from src.Recorder.Demo import run_demo
        try:
            return run_demo(args.demo)
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            parser.exit(1, f"{exc}\n")

    from PySide6.QtCore import QCoreApplication, QTimer
    from src.Configuration.DataTypes.Window import Window
    from src.Platforms import create_detector
    from src.Recorder.ReplayBuffer import FPS, ReplayBuffer
    from src.Recorder.ReplayControls import ReplayControls
    from src.Recorder.WindowRecorder import WindowRecorder

    app = QCoreApplication([sys.argv[0]])
    rules = [Window(match_type=args.match, pattern=args.target, name=args.target)] if args.target else []
    recorder = controls = None
    try:
        detector = create_detector(rules)
        if args.replay:
            recorder = ReplayBuffer(args.replay, seconds, minutes * 60)
            controls = ReplayControls()
        elif args.record:
            recorder = WindowRecorder(args.record)
    except (OSError, RuntimeError) as exc:
        parser.exit(1, f"{exc}\n")

    exit_code = 0

    def fail(exc):
        nonlocal exit_code
        exit_code = 1
        print(exc, file=sys.stderr, flush=True)
        app.quit()

    def show_window(info):
        print(f"Focus: {info.title!r}  [{info.wm_class}]  {info.executable}"
              if info else "Focus: no active window", flush=True)

    def start_capture(rule, info):
        if recorder.process is not None or exit_code:
            return
        try:
            backend = args.windows_capture or "gdi"
            if sys.platform == "win32":
                print(f"Windows capture method: {backend}", flush=True)
            if args.game_audio:
                print(f"Game audio selected: {info.executable} (PID {info.pid})", flush=True)
                recorder.start(info.id, backend, (info.pid, info.executable))
            else:
                recorder.start(info.id, backend)
            print(f"Starting capture of {info.title!r} (ID {info.id}).", flush=True)
        except (ValueError, OSError, RuntimeError) as exc:
            fail(exc)

    def tick():
        try:
            if controls:
                for event in controls.poll():
                    if event in ("save", "history"):
                        try:
                            interval = recorder.request_save(history=event == "history")
                            print(f"Save queued at video time {interval.end / FPS:.2f}s.", flush=True)
                        except ValueError as exc:
                            print(exc, flush=True)
                    else:
                        print(event, flush=True)
                for message in recorder.service():
                    print(message, flush=True)
            if recorder and recorder.process and recorder.process.poll() is not None:
                print("Capture input ended.", flush=True)
                app.quit()
        except (OSError, RuntimeError) as exc:
            fail(exc)

    if recorder:
        detector.windowFocused.connect(start_capture)
    detector.focusChanged.connect(show_window)
    detector.windowFocused.connect(lambda rule, info: print(f"Entered target: {rule.name}", flush=True))
    detector.windowUnfocused.connect(lambda rule: print(f"Left target: {rule.name}", flush=True))
    heartbeat = QTimer()
    heartbeat.timeout.connect(tick)
    heartbeat.start(30 if controls else 250)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    try:
        if controls:
            controls.start()
            if sys.platform == "win32":
                print("Press H in this terminal to save the full available history.", flush=True)
            print(f"Replay armed. Press Enter in this terminal to save up to {seconds}s. "
                  "Ctrl+C finishes queued saves and exits.", flush=True)
        detector.start()
        print("Monitoring foreground windows. Press Ctrl+C to quit.", flush=True)
        if not exit_code:
            app.exec()
    except (OSError, RuntimeError) as exc:
        fail(exc)
    finally:
        if controls:
            controls.close()
        detector.stop()
        if recorder and recorder.process is not None:
            try:
                if controls:
                    for message in recorder.finish():
                        print(message, flush=True)
                    if recorder.failed_saves:
                        exit_code = 1
                else:
                    print(f"Saved {recorder.finish()}", flush=True)
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                fail(exc)
    return exit_code


if __name__ == "__main__":
    if sys.argv[1:2] == ["--capture-worker"]:
        from src.Recorder.CaptureWorker import run_worker
        from src.Recorder.MediaTools import media_tool
        sys.exit(run_worker([media_tool("ffmpeg"), *sys.argv[2:]]))
    sys.exit(main())
