from pathlib import Path
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone


class Storage:
    def __init__(self, root, min_free_mb=1024):
        self.root = Path(root).resolve()
        self.min_free_mb = min_free_mb
        self.root.mkdir(parents=True, exist_ok=True)
        self.recordings = self.inside(self.root / "recordings")
        self.exports = self.inside(self.root / "exports")
        self.recordings.mkdir(exist_ok=True)
        self.exports.mkdir(exist_ok=True)
        self.db_path = self.inside(self.root / "clips.sqlite3")
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS clips (
                id TEXT PRIMARY KEY, path TEXT UNIQUE NOT NULL,
                application TEXT NOT NULL, created_at TEXT NOT NULL,
                kind TEXT NOT NULL)""")

    def inside(self, path):
        path = Path(path).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Path is outside the configured data root")
        return path

    def check_space(self):
        free = shutil.disk_usage(self.root).free
        if free < self.min_free_mb * 1024**2:
            raise OSError("Disk free space is below the configured reserve")
        return free

    def connect(self):
        db = sqlite3.connect(self.db_path)
        db.row_factory = sqlite3.Row
        return db

    def register(self, path, application="", kind="clip"):
        path = self.inside(path)
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError("Media file is missing or empty")
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO clips VALUES (?, ?, ?, ?, ?)",
                       (uuid.uuid4().hex, str(path), application,
                        datetime.now(timezone.utc).isoformat(), kind))
            return dict(db.execute("SELECT * FROM clips WHERE path=?", (str(path),)).fetchone())

    def list(self, application=None):
        with self.connect() as db:
            if application is None:
                rows = db.execute("SELECT * FROM clips ORDER BY created_at DESC")
            else:
                rows = db.execute("SELECT * FROM clips WHERE application=? ORDER BY created_at DESC", (application,))
            return [dict(row) for row in rows]

    def command_lock(self):
        return CommandLock(self.inside(self.root / "capture.lock"))


class CommandLock:
    """Prevents separate MasterCut processes from issuing overlapping capture commands."""
    def __init__(self, path):
        self.path = path

    def __enter__(self):
        import os
        self.file = open(self.path, "a+b")
        if self.file.seek(0, 2) == 0:
            self.file.write(b"0")
            self.file.flush()
        self.file.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            self.file.close()
            raise RuntimeError("Another MasterCut capture command is in progress") from error
        return self

    def __exit__(self, *_):
        import os
        try:
            self.file.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_UN)
        finally:
            self.file.close()
