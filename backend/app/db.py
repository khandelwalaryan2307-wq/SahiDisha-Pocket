"""Tiny SQLite layer (no ORM, so it's easy to read and explain in a viva)."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    road TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    recorded_at TEXT,
    status TEXT NOT NULL,            -- needs_zones | queued | processing | live | done | error
    progress REAL DEFAULT 0,
    message TEXT,
    mode TEXT NOT NULL,              -- auto | manual
    video_file TEXT,
    width INTEGER, height INTEGER, orig_width INTEGER, orig_height INTEGER,
    fps REAL, duration REAL,
    cam_lat REAL, cam_lon REAL, uturn_lat REAL, uturn_lon REAL,
    shortcut_m REAL,
    zones_json TEXT,
    summary_json TEXT,
    recommendation_json TEXT,
    output_video TEXT,
    flow_preview TEXT,
    clean_video TEXT,
    privacy INTEGER DEFAULT 1,
    source_type TEXT,                -- file | webcam | stream | replay
    source TEXT,
    evaluation_json TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    track_id INTEGER, cls TEXT, t REAL, zone_id TEXT,
    entry_json TEXT, exit_json TEXT, path_json TEXT,
    snapshot TEXT, duration_s REAL, min_cos REAL,
    speed_kmh REAL, max_speed_kmh REAL, near_miss_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_analysis ON events(analysis_id);
"""

JSON_FIELDS = {"zones_json": "zones", "summary_json": "summary", "recommendation_json": "recommendation",
               "evaluation_json": "evaluation"}

# Columns added after the first release: added automatically to older databases.
MIGRATIONS = {
    "clean_video": "TEXT",
    "privacy": "INTEGER DEFAULT 1",
    "source_type": "TEXT",
    "source": "TEXT",
    "evaluation_json": "TEXT",
}
EVENT_MIGRATIONS = {"speed_kmh": "REAL", "max_speed_kmh": "REAL", "near_miss_json": "TEXT"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init_db() -> None:
    with connect() as con:
        con.executescript(SCHEMA)
        have = {r[1] for r in con.execute("PRAGMA table_info(analyses)").fetchall()}
        for col, typ in MIGRATIONS.items():
            if col not in have:
                con.execute(f"ALTER TABLE analyses ADD COLUMN {col} {typ}")
        have_ev = {r[1] for r in con.execute("PRAGMA table_info(events)").fetchall()}
        for col, typ in EVENT_MIGRATIONS.items():
            if col not in have_ev:
                con.execute(f"ALTER TABLE events ADD COLUMN {col} {typ}")
        # Jobs that were running when the server stopped can never finish.
        con.execute("UPDATE analyses SET status='error', message='Server restarted while processing. Press Re-run.' "
                    "WHERE status IN ('queued','processing','live')")


def _row_to_analysis(row: sqlite3.Row) -> dict:
    d = dict(row)
    for col, key in JSON_FIELDS.items():
        raw = d.pop(col, None)
        d[key] = json.loads(raw) if raw else None
    return d


def insert_analysis(data: dict) -> None:
    cols = ", ".join(data.keys())
    qs = ", ".join("?" for _ in data)
    with connect() as con:
        con.execute(f"INSERT INTO analyses ({cols}) VALUES ({qs})", list(data.values()))


def update_analysis(aid: str, **fields) -> None:
    if not fields:
        return
    vals = []
    sets = []
    for k, v in fields.items():
        if k in ("zones", "summary", "recommendation", "evaluation"):
            k = f"{k}_json"
            v = json.dumps(v) if v is not None else None
        sets.append(f"{k} = ?")
        vals.append(v)
    vals.append(aid)
    with connect() as con:
        con.execute(f"UPDATE analyses SET {', '.join(sets)} WHERE id = ?", vals)


def get_analysis(aid: str) -> dict | None:
    with connect() as con:
        row = con.execute("SELECT * FROM analyses WHERE id = ?", (aid,)).fetchone()
    return _row_to_analysis(row) if row else None


def list_analyses() -> list[dict]:
    with connect() as con:
        rows = con.execute("SELECT * FROM analyses ORDER BY created_at DESC").fetchall()
    out = []
    for r in rows:
        d = _row_to_analysis(r)
        d.pop("zones", None)
        out.append(d)
    return out


def delete_analysis(aid: str) -> None:
    with connect() as con:
        con.execute("DELETE FROM events WHERE analysis_id = ?", (aid,))
        con.execute("DELETE FROM analyses WHERE id = ?", (aid,))


def replace_events(aid: str, events: list[dict]) -> None:
    with connect() as con:
        con.execute("DELETE FROM events WHERE analysis_id = ?", (aid,))
        con.executemany(
            "INSERT INTO events (analysis_id, track_id, cls, t, zone_id, entry_json, exit_json, path_json, "
            "snapshot, duration_s, min_cos, speed_kmh, max_speed_kmh, near_miss_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(aid, e["track_id"], e["cls"], e["t"], e.get("zone_id"), json.dumps(e.get("entry")),
              json.dumps(e.get("exit")), json.dumps(e.get("path")), e.get("snapshot"),
              e.get("duration_s"), e.get("min_cos"), e.get("speed_kmh"), e.get("max_speed_kmh"),
              json.dumps(e.get("near_miss"))) for e in events],
        )


def get_events(aid: str) -> list[dict]:
    with connect() as con:
        rows = con.execute("SELECT * FROM events WHERE analysis_id = ? ORDER BY t", (aid,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for k in ("entry", "exit", "path", "near_miss"):
            raw = d.pop(f"{k}_json", None)
            d[k] = json.loads(raw) if raw else None
        out.append(d)
    return out
