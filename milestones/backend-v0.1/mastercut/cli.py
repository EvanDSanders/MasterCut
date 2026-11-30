import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from .settings import Settings
from .storage import Storage
from .capture import ObsCapture
from .media import MediaService
from .service import RecordingService, ApplicationMonitor, running_applications


def main():
    parser = argparse.ArgumentParser(description="MasterCut backend prototype")
    parser.add_argument("--config", default="mastercut.json")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--root", required=True)
    for name in ("doctor", "status", "buffer-stop", "clip", "record-stop", "watch", "hotkeys", "apps"):
        sub.add_parser(name)
    for name in ("buffer-start", "record-start"):
        sub.add_parser(name).add_argument("--scene")
    sub.add_parser("list").add_argument("--application")
    export = sub.add_parser("export")
    export.add_argument("source")
    export.add_argument("--start", type=float)
    export.add_argument("--end", type=float)
    export.add_argument("--audio", type=int, nargs="*")
    args = parser.parse_args()
    engine = None
    try:
        if args.command == "init":
            if Path(args.config).exists():
                raise ValueError("Config already exists; edit it instead of overwriting")
            settings = Settings(root=str(Path(args.root).resolve()))
            settings.save(args.config)
            Storage(settings.root)
            print("Created config. Complete OBS setup in README.md before recording.")
            return
        if args.command == "apps":
            print(json.dumps(sorted(running_applications()), indent=2))
            return
        settings = Settings.load(args.config)
        storage = Storage(settings.root, settings.min_free_mb)
        if args.command == "list":
            result = storage.list(args.application)
        elif args.command == "export":
            result = MediaService(settings, storage).export(args.source, args.start, args.end, args.audio)
        else:
            engine = ObsCapture(settings, storage)
            service = RecordingService(engine, storage)
            if args.command == "doctor":
                engine.validate()
                result = {"configuration": "passed", "status": service.status(),
                          "note": "Capture correctness and performance need a Windows recording test"}
            elif args.command == "status":
                result = service.status()
            elif args.command == "buffer-start":
                result = service.start_buffer(args.scene or settings.desktop_scene)
            elif args.command == "buffer-stop":
                result = service.stop_buffer()
            elif args.command == "clip":
                result = service.save_clip()
            elif args.command == "record-start":
                result = service.start_recording(args.scene or settings.desktop_scene)
            elif args.command == "record-stop":
                result = service.stop_recording()
            elif args.command == "watch":
                engine.validate()
                monitor = ApplicationMonitor(service, settings.applications)
                print("Watching configured applications; Ctrl+C stops watcher-owned buffer.")
                try:
                    while True:
                        storage.check_space()
                        monitor.tick(running_applications())
                        time.sleep(1)
                finally:
                    monitor.close()
            elif args.command == "hotkeys":
                from pynput.keyboard import GlobalHotKeys
                engine.validate()
                print(f"Clip hotkey: {settings.hotkey}. Start buffer first. Ctrl+C to exit.")
                with ThreadPoolExecutor(max_workers=1) as worker:
                    pending = None
                    def save():
                        try:
                            print(json.dumps(service.save_clip()))
                        except Exception as error:
                            print(f"Clip failed: {error}")
                    def enqueue():
                        nonlocal pending
                        if pending is None or pending.done():
                            pending = worker.submit(save)
                    with GlobalHotKeys({settings.hotkey: enqueue}) as listener:
                        listener.join()
            else:
                raise ValueError("Unknown command")
            if args.command in ("watch", "hotkeys"):
                return
        print(json.dumps(result if result is not None else {"ok": True}, indent=2))
    except KeyboardInterrupt:
        print("Stopped")
    except Exception as error:
        parser.exit(1, f"MasterCut: {error}\n")
    finally:
        if engine is not None:
            engine.close()
