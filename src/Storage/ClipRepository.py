"""SQLite library with a single path per clip and ordered per-game frame ranges."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import os
import sqlite3
import sys

from src.Media.ClipInfo import readInfo
from src.Media.Probe import probe


def indexPath():
    if sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "MasterCut/State"
    else:
        root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "MasterCut"
    return root / "clips.sqlite3"


class ClipRepository:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS clips (
                    id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, created TEXT NOT NULL,
                    duration REAL NOT NULL, name TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS spans (
                    clip INTEGER NOT NULL REFERENCES clips(id) ON DELETE CASCADE,
                    app TEXT NOT NULL, start_ms INTEGER NOT NULL, end_ms INTEGER NOT NULL,
                    PRIMARY KEY (clip, start_ms)
                );
                CREATE INDEX IF NOT EXISTS by_app ON spans(app, clip);
                CREATE INDEX IF NOT EXISTS by_date ON clips(created);
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def index(self, path, info=None):
        path = Path(path)
        info = info or readInfo(path)
        duration = probe(str(path)).durationMs / 1000
        if info is None:
            return self.add(path, duration)
        spans = [(s.game, round(s.start_s * 1000), round(s.end_s * 1000)) for s in info.spans
                 if round(s.end_s * 1000) > round(s.start_s * 1000)]
        return self.add(path, duration, spans or [(info.game, 0, round(duration * 1000))],
                        info.created.isoformat(), info.name)

    def add(self, path, duration, spans=(), created=None, name=None):
        path = Path(path).resolve(strict=True)
        created = created or datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        if duration <= 0:
            raise ValueError("Clip has no playable duration.")
        with self.connection() as db:
            db.execute("""INSERT INTO clips(path, created, duration, name) VALUES(?,?,?,?)
                          ON CONFLICT(path) DO UPDATE SET duration=excluded.duration, name=excluded.name, created=excluded.created""",
                       (str(path), created, duration, name or path.stem))
            clip = db.execute("SELECT id FROM clips WHERE path=?", (str(path),)).fetchone()[0]
            if spans:
                db.execute("DELETE FROM spans WHERE clip=?", (clip,))
                db.executemany("INSERT INTO spans VALUES(?,?,?,?)",
                               [(clip, app, start, end) for app, start, end in spans])
        return clip

    def apps(self):
        with self.connection() as db:
            return [row[0] for row in db.execute("SELECT DISTINCT app FROM spans ORDER BY app COLLATE NOCASE")]

    def list(self, app=None, day=None, newest=True):
        query = "SELECT c.*, (SELECT group_concat(DISTINCT app) FROM spans WHERE clip=c.id) AS apps FROM clips c WHERE 1"
        values = []
        if app:
            query += " AND EXISTS(SELECT 1 FROM spans WHERE clip=c.id AND app=?)"
            values.append(app)
        if day:
            query += " AND date(c.created, 'localtime')=?"
            values.append(day)
        order = "DESC" if newest else "ASC"
        with self.connection() as db:
            return [dict(row) for row in db.execute(query + f" ORDER BY c.created {order}, c.id {order}", values)]
