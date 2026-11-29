"""Rolling buffer of MKV chunks on disk. Qt-free."""

from collections import Counter
import math
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

CHUNK_PATTERN: re.Pattern[str] = re.compile(r"^buf_(\d+)_(\d+)\.mkv$")
"""``buf_<session start in ms>_<index>.mkv``."""


@dataclass(frozen=True)
class Chunk:
    """One finished or in-progress buffer file.

    Attributes:
        path: File path.
        start: Start time, seconds since the epoch.
        end: End time, seconds since the epoch (a chunk is ``chunk_s`` long).
        session: Recording session (encoder run) that wrote it. Chunks of different
            sessions may differ in resolution or tracks and are never joined.
    """

    path: Path
    start: float
    end: float
    session: int = 0


class Buffer:
    """The folder of buffer chunks: lists, selects and prunes them.

    Chunk names carry the session start and an index, so a chunk's start time is
    ``session + index * chunk_s``. The newest chunk is still being written while
    recording and is never selected for a clip.
    """

    def __init__(self, directory: Path, chunkSeconds: int, historySeconds: int, pins: Optional[Counter] = None) -> None:
        """Create the buffer view.

        Args:
            directory: Folder holding the chunks.
            chunkSeconds: Length of each chunk.
            historySeconds: How much footage to keep.
        """
        self.directory: Path = directory
        self.chunkSeconds: int = chunkSeconds
        self.historySeconds: int = historySeconds
        self._pinned = pins if pins is not None else Counter()

    def ensure(self) -> None:
        """Create the folder if it does not exist."""
        self.directory.mkdir(parents=True, exist_ok=True)

    def chunks(self) -> list[Chunk]:
        """Return every chunk file, oldest first."""
        found: list[Chunk] = []
        if not self.directory.is_dir():
            return found
        for path in self.directory.iterdir():
            match: Optional[re.Match[str]] = CHUNK_PATTERN.match(path.name)
            if match is None:
                continue
            start: float = int(match.group(1)) / 1000 + int(match.group(2)) * self.chunkSeconds
            found.append(Chunk(path, start, start + self.chunkSeconds, int(match.group(1))))
        return sorted(found, key=lambda c: c.start)

    def complete(self, recording: bool) -> list[Chunk]:
        """Return the chunks that are safe to read.

        Args:
            recording: True while an encoder is writing; its newest chunk is then excluded.
        """
        chunks: list[Chunk] = self.chunks()
        return chunks[:-1] if recording and chunks else chunks

    def lastChunks(self, seconds: int, recording: bool) -> list[Chunk]:
        """Return the newest chunks that cover ``seconds``, oldest first.

        Only the newest unbroken run of one session is used, so a gap (recording stopped
        for a while) or a restart of the encoder ends the selection.

        Args:
            seconds: Wanted footage length.
            recording: True while an encoder is writing.

        Returns:
            ``ceil(seconds / chunk_s)`` chunks or fewer if the buffer is shorter.
        """
        wanted: int = max(1, math.ceil(seconds / self.chunkSeconds))
        run: list[Chunk] = []
        for chunk in reversed(self.complete(recording)):
            if run and (run[0].start - chunk.end > self.chunkSeconds * 1.5 or run[0].session != chunk.session):
                break
            run.insert(0, chunk)
            if len(run) == wanted:
                break
        return run

    def pin(self, chunks: Iterable[Chunk]) -> None:
        """Protect chunks from pruning while a clip is being built."""
        self._pinned.update(c.path for c in chunks)

    def unpin(self, chunks: Iterable[Chunk]) -> None:
        """Release chunks protected by ``pin``."""
        for chunk in chunks:
            if self._pinned[chunk.path] <= 1:
                self._pinned.pop(chunk.path, None)
            else:
                self._pinned[chunk.path] -= 1

    def prune(self, now: Optional[float] = None) -> list[Path]:
        """Delete chunks older than the history length, except pinned ones.

        Args:
            now: Current time in seconds since the epoch; defaults to the clock.

        Returns:
            The deleted files.
        """
        limit: float = (time.time() if now is None else now) - self.historySeconds
        removed: list[Path] = []
        for chunk in self.chunks():
            if chunk.end < limit and chunk.path not in self._pinned:
                try:
                    chunk.path.unlink()
                    removed.append(chunk.path)
                except OSError:
                    pass
        return removed

    def clear(self) -> None:
        """Delete every unpinned chunk (e.g. leftovers of a crashed session)."""
        for chunk in self.chunks():
            if chunk.path not in self._pinned:
                chunk.path.unlink(missing_ok=True)
