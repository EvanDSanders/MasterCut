"""Combines buffer chunks into a clip file. Qt-free."""

import os
import re
import subprocess
import tempfile
from pathlib import Path

from src.Media.ClipInfo import ClipInfo, metadataArgs
from src.Recorder.Buffer import Chunk

_UNSAFE: re.Pattern[str] = re.compile(r"[^\w\-. ()]+")
MAX_FOLDER_NAME: int = 64


def safeName(name: str) -> str:
    """Make ``name`` usable as a folder name.

    Args:
        name: Any text, e.g. a window setting name.

    Returns:
        The text with unsafe characters replaced, trimmed, at most 64 characters; ``Unknown`` if nothing is left.
    """
    cleaned: str = _UNSAFE.sub("_", name).strip(" ._")[:MAX_FOLDER_NAME].strip(" ._")
    return cleaned or "Unknown"


def clipPath(appsDir: Path, game: str, info: ClipInfo) -> Path:
    """Return where a clip is stored: ``<Apps>/<game>/Clip<ID>.mkv``.

    Args:
        appsDir: The ``Clips/Apps`` folder.
        game: Game folder name (sanitised here).
        info: The clip's metadata, which supplies the ID.
    """
    return appsDir / safeName(game) / f"Clip{info.id}.mkv"


def assemble(chunks: list[Chunk], info: ClipInfo, dest: Path) -> Path:
    """Join chunks into one MKV and store ``info`` in it. No re-encoding.

    The result is written to a temporary file in the destination folder and renamed
    into place, so a failed or interrupted save never leaves a partial clip.

    Args:
        chunks: Chunks in order. They are only read.
        info: Metadata to store.
        dest: Final file path; its folder is created.

    Returns:
        ``dest``.

    Raises:
        ValueError: If ``chunks`` is empty.
        RuntimeError: If ffmpeg fails.
    """
    if not chunks:
        raise ValueError("No footage in the buffer yet.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp: Path = dest.with_name(dest.stem + ".part.mkv")
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as listing:
        for chunk in chunks:
            listing.write("file '" + chunk.path.resolve().as_posix().replace("'", "'\\''") + "'\n")
    try:
        command: list[str] = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", listing.name,
            "-map", "0", "-c", "copy", *metadataArgs(info), "-f", "matroska", str(tmp),
        ]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "ffmpeg failed")
        os.replace(tmp, dest)
    finally:
        os.unlink(listing.name)
        tmp.unlink(missing_ok=True)
    return dest
