"""Recover an accepted replay save from the segments in its original session."""
import json
import os
from pathlib import Path
import re
import shutil

import psutil

from src.Media.ClipAssembler import assemble


SESSION_FILE = "mastercut-session.json"
PART = re.compile(r"session-[a-z0-9_]{8}/buffer/part-[0-9]{8}\.mkv")
CLIP = re.compile(r"(?:clip|history)-[0-9]{8}-[0-9]{6}-[0-9a-f]{32}\.mkv")


def checked_path(path):
    path = Path(path).absolute()
    if path.resolve() != path:
        raise ValueError(f"Choose a folder without a redirected link or junction: {path}")
    return path


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as stream:
        json.dump(data, stream)
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)


def mark_session(cache, media_root):
    owner = psutil.Process()
    write_json(cache / SESSION_FILE, {"version": 1, "pid": owner.pid, "started": owner.create_time(),
                                      "media_root": str(media_root)})


def publish_intent(cache, intent, media_root, library, reserve):
    spec = json.loads(checked_path(intent).read_text(encoding="utf-8"))
    relative = Path(spec["output"])
    valid_folder = relative.parent == Path("clips") or (
        len(relative.parts) == 4 and relative.parts[:2] == ("Clips", "Apps")
        and relative.parent.name.startswith("App-"))
    if not valid_folder or not CLIP.fullmatch(relative.name):
        raise ValueError("Invalid destination in saved replay request.")
    output = checked_path(media_root / relative)
    if not spec["parts"] or not all(PART.fullmatch(p) for p in spec["parts"]):
        raise ValueError("Invalid segment list in saved replay request.")
    parts = [checked_path(cache / p) for p in spec["parts"]]
    receipt = output.with_suffix(".pending.json")
    record = spec["record"]
    if not output.exists():
        output.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(output.parent).free < reserve:
            raise RuntimeError(f"Clip volume needs {reserve//1024**2} MiB of free space.")
        write_json(receipt, record)
        # A previous process may have stopped during FFmpeg output.
        checked_path(output.with_suffix(".partial.mkv")).unlink(missing_ok=True)
        assemble(parts, cache, output, spec["offset"], spec["count"], spec["fps"], spec["tracks"])
    library.add(output, **record)
    receipt.unlink(missing_ok=True)
    intent.unlink()
    return output


def _owner_alive(marker):
    try:
        return psutil.Process(marker["pid"]).create_time() == marker["started"]
    except psutil.NoSuchProcess:
        return False


def _clean_abandoned(cache):
    # Only delete the recorder's named files. Leave diagnostics and unknown files intact.
    for part in cache.glob("session-*/buffer/part-*.mkv"):
        if PART.fullmatch(part.relative_to(cache).as_posix()):
            checked_path(part).unlink()
    for span in cache.glob("session-*"):
        if not re.fullmatch(r"session-[a-z0-9_]{8}", span.name):
            continue
        span = checked_path(span)
        buffer = checked_path(span / "buffer")
        if buffer.is_dir() and not any(buffer.iterdir()):
            buffer.rmdir()
        log = checked_path(span / "capture.log")
        if log.is_file() and log.stat().st_size == 0:
            log.unlink()
        if not any(span.iterdir()):
            span.rmdir()
    (cache / SESSION_FILE).unlink()
    if not any(cache.iterdir()):
        cache.rmdir()


def recover_saves(profile, library):
    """Return a user-readable result for each retry or failure; a live session stays owned."""
    results = []
    for cache in checked_path(profile.cache_root).glob("mastercut-*"):
        try:
            path = checked_path(cache / SESSION_FILE)
            if not path.is_file():
                continue
            marker = json.loads(path.read_text(encoding="utf-8"))
            if marker["version"] != 1 or marker["media_root"] != str(profile.media_root) or _owner_alive(marker):
                continue
            for intent in sorted(cache.glob("save-*.json")):
                try:
                    output = publish_intent(cache, intent, profile.media_root, library, profile.disk_reserve)
                    results.append(f"Recovered {output}")
                except Exception as exc:
                    results.append(f"Could not recover {intent.name} at {cache}: {exc}")
            if not any(cache.glob("save-*.json")):
                _clean_abandoned(cache)
        except Exception as exc:
            results.append(f"Recovery needs attention at {cache}: {exc}")
    return results
