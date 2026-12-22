"""LocalStore: what the local photo source keeps outside the photo folders, plus the sidecar file I/O.

Truth lives beside the photos: sky labels and tags in ``<photo file name>.astro-id.json`` (see ANNOTATIONS.md,
"Local sidecar"). The SQLite file ``local-library.sqlite`` in :func:`astro_id.ledger.data_dir` is only

- the user's own lists: albums (and their items), recent loads (newest 20), a few ``meta`` values; these live
  nowhere else, and
- an index of the sidecars (tags, labels) so a listing does not open every file: it is rebuilt from the sidecars
  whenever a sidecar's modified time differs from the indexed one, so a lost or moved database costs only the lists.

Location: argument > ``$ASTRO_ID_LOCAL_DB`` > ``data_dir()/local-library.sqlite``. The sync ledger (what astro-id
wrote) is a separate file, ``local-ledger.sqlite`` (``$ASTRO_ID_LOCAL_LEDGER``), library key :data:`LIBRARY`.
"""
from __future__ import annotations

import json
import os
import sqlite3
import stat
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ..fileio import write_atomic
from ..ledger import Ledger, data_dir

LIBRARY = "local"
DB_NAME = "local-library.sqlite"
LEDGER_NAME = "local-ledger.sqlite"
SIDECAR_SUFFIX = ".astro-id.json"
SIDECAR_VERSION = 1
RECENT_CAP = 20
SITES_KEY = "sites"        # meta key: the saved locations list (JSON)
SITES_CAP = 50
_REPARSE = 0x400          # FILE_ATTRIBUTE_REPARSE_POINT (symlinks and junctions on Windows)


def default_db_path() -> Path:
    env = os.environ.get("ASTRO_ID_LOCAL_DB")
    return Path(env) if env else data_dir() / DB_NAME


def default_ledger_path() -> Path:
    env = os.environ.get("ASTRO_ID_LOCAL_LEDGER")
    return Path(env) if env else data_dir() / LEDGER_NAME


def open_ledger(path: str | Path | None = None) -> Ledger:
    """The sync ledger of the local source: its own file, never the Facet ledger."""
    return Ledger(path or default_ledger_path())


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ sidecars ---

def sidecar_path(photo: Path) -> Path:
    return photo.with_name(photo.name + SIDECAR_SUFFIX)


def _why(exc: BaseException) -> str:
    """Plain words for why a file could not be read (never a Python class name)."""
    if isinstance(exc, ValueError):
        return "is not valid JSON (damaged)"
    if isinstance(exc, PermissionError):
        return "cannot be opened (no permission)"
    return "cannot be read"


def load_sidecar(photo: Path) -> tuple[dict | None, str | None]:
    """``(doc, problem)``. Absent: ``(None, None)``. Readable: the doc as ``{"version", "annotations": {source:
    payload}, "tags": [..]}``. Present but not usable (a link, unreadable, bad JSON, not an object, written by a
    newer version): ``(None, why)``; a write must then be refused so the file is never overwritten."""
    p = sidecar_path(photo)
    try:
        st = p.lstat()
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        return None, _why(exc)
    if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & _REPARSE or p.is_junction():
        return None, "is a link, which astro-id does not follow"
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, _why(exc)
    if not isinstance(doc, dict):
        return None, "is not a JSON object"
    ver = doc.get("version", SIDECAR_VERSION)
    if not isinstance(ver, int) or isinstance(ver, bool) or ver > SIDECAR_VERSION:
        return None, f"was written by a newer astro-id (version {ver!r})"
    raw = doc.get("annotations")
    ann: dict = raw if isinstance(raw, dict) else {}
    tags = [t for t in (doc.get("tags") or []) if isinstance(t, str)]
    return {"version": SIDECAR_VERSION, "annotations": {k: v for k, v in ann.items() if isinstance(v, dict)},
            "tags": tags}, None


def read_sidecar(photo: Path) -> dict | None:
    """The sidecar's content, or None when absent or unusable (see :func:`load_sidecar`)."""
    return load_sidecar(photo)[0]


def write_sidecar(photo: Path, doc: dict) -> None:
    """Write (or, when it holds nothing, delete) the photo's sidecar. Raises OSError (read-only folder, ...)."""
    p = sidecar_path(photo)
    if not doc.get("tags") and not doc.get("annotations"):
        try:
            p.unlink()
        except FileNotFoundError:
            pass
        return
    body = {"version": SIDECAR_VERSION, "tags": sorted(set(doc.get("tags") or [])),
            "annotations": doc.get("annotations") or {}}
    write_atomic(p, json.dumps(body, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def sidecar_stamp(photo: Path) -> int:
    """Modified time (ns) of the sidecar, 0 when there is none."""
    try:
        return sidecar_path(photo).lstat().st_mtime_ns or 1
    except OSError:
        return 0


# --------------------------------------------------------------------- store ---

class LocalStore:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.path), timeout=30, check_same_thread=False)
        self.conn.execute("PRAGMA busy_timeout = 30000")
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS albums (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                setup_json TEXT NOT NULL DEFAULT '{}', created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS album_items (
                album_id INTEGER NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
                path TEXT NOT NULL, is_folder INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (album_id, path));
            CREATE TABLE IF NOT EXISTS recent (
                id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT NOT NULL, kind TEXT NOT NULL,
                scope_json TEXT NOT NULL, loaded_at TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS tags (
                path TEXT NOT NULL, tag TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY (path, tag));
            CREATE TABLE IF NOT EXISTS annotations (
                path TEXT NOT NULL, source TEXT NOT NULL, payload_json TEXT NOT NULL, PRIMARY KEY (path, source));
            CREATE TABLE IF NOT EXISTS sidecar_index (path TEXT PRIMARY KEY, stamp INTEGER NOT NULL, problem TEXT);
            CREATE TABLE IF NOT EXISTS exif_cache (
                path TEXT PRIMARY KEY, mtime_ns INTEGER NOT NULL, size INTEGER NOT NULL, date_taken TEXT,
                gps TEXT);
            CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
        """)
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(exif_cache)")}
        if "gps" not in cols:            # version 1: dates only; re-read every photo once to pick up its GPS
            self.conn.execute("ALTER TABLE exif_cache ADD COLUMN gps TEXT")
            self.conn.execute("DELETE FROM exif_cache")
        if "exposure" not in {r[1] for r in self.conn.execute("PRAGMA table_info(exif_cache)")}:
            # version 3 (0.4.0): the exposure time, for "not a sky photo" (re-read every photo once)
            self.conn.execute("ALTER TABLE exif_cache ADD COLUMN exposure REAL")
            self.conn.execute("DELETE FROM exif_cache")
        if "shot" not in {r[1] for r in self.conn.execute("PRAGMA table_info(exif_cache)")}:
            # version 4 (0.5.0): ISO, focal length and f-number for the photo list (re-read every photo once)
            self.conn.execute("ALTER TABLE exif_cache ADD COLUMN shot TEXT")
            self.conn.execute("DELETE FROM exif_cache")
        if (self.conn.execute("PRAGMA user_version").fetchone() or [0])[0] < 5:
            # version 5 (0.12.19): the camera name rides in ``shot`` (the clock offset is per camera); re-read once
            self.conn.execute("DELETE FROM exif_cache")
        elif self.conn.execute("PRAGMA user_version").fetchone()[0] < 6:
            # version 6 (0.15.0): ``shot`` says when the date is only the file's last change; re-read once
            self.conn.execute("DELETE FROM exif_cache")
        self.conn.execute("PRAGMA user_version = 6")
        self.conn.commit()

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ------------------------------------------------------------------ meta ---
    def get_meta(self, key: str) -> str | None:
        with self.lock:
            r = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return r[0] if r else None

    def set_meta(self, key: str, value: str | None) -> None:
        with self.lock, self.conn:
            if value is None:
                self.conn.execute("DELETE FROM meta WHERE key = ?", (key,))
            else:
                self.conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) "
                                  "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))

    # ---------------------------------------------------------------- albums ---
    def create_album(self, name: str, setup: dict | None = None) -> int:
        name = (name or "").strip()
        if not name:
            raise ValueError("an album needs a name")
        with self.lock, self.conn:
            try:
                cur = self.conn.execute("INSERT INTO albums (name, setup_json, created) VALUES (?, ?, ?)",
                                        (name, json.dumps(setup or {}), _now()))
            except sqlite3.IntegrityError:
                raise ValueError(f"an album named {name!r} exists") from None
            assert cur.lastrowid is not None
            return int(cur.lastrowid)

    def rename_album(self, album_id: int, name: str) -> bool:
        name = (name or "").strip()
        if not name:
            raise ValueError("an album needs a name")
        with self.lock, self.conn:
            try:
                cur = self.conn.execute("UPDATE albums SET name = ? WHERE id = ?", (name, int(album_id)))
            except sqlite3.IntegrityError:
                raise ValueError(f"an album named {name!r} exists") from None
            return cur.rowcount > 0

    def delete_album(self, album_id: int) -> bool:
        with self.lock, self.conn:
            return self.conn.execute("DELETE FROM albums WHERE id = ?", (int(album_id),)).rowcount > 0

    def albums(self) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT a.id, a.name, a.created, (SELECT COUNT(*) FROM album_items i WHERE i.album_id = a.id) "
                "FROM albums a ORDER BY a.name COLLATE NOCASE").fetchall()
        return [{"id": r[0], "name": r[1], "created": r[2], "photo_count": r[3]} for r in rows]

    def has_album(self, album_id) -> bool:
        with self.lock:
            return self.conn.execute("SELECT 1 FROM albums WHERE id = ?", (int(album_id),)).fetchone() is not None

    def add_album_items(self, album_id: int, items: list[tuple[str, bool]]) -> int:
        """Add ``(path, is_folder)`` pairs; returns how many were new."""
        n = 0
        with self.lock, self.conn:
            for path, is_folder in items:
                n += self.conn.execute("INSERT OR IGNORE INTO album_items (album_id, path, is_folder) VALUES (?, ?, ?)",
                                       (int(album_id), path, 1 if is_folder else 0)).rowcount
        return n

    def remove_album_items(self, album_id: int, paths: list[str]) -> int:
        with self.lock, self.conn:
            return sum(self.conn.execute("DELETE FROM album_items WHERE album_id = ? AND path = ?",
                                         (int(album_id), p)).rowcount for p in paths)

    def album_items(self, album_id: int) -> list[tuple[str, bool]]:
        with self.lock:
            rows = self.conn.execute("SELECT path, is_folder FROM album_items WHERE album_id = ? ORDER BY path",
                                     (int(album_id),)).fetchall()
        return [(r[0], bool(r[1])) for r in rows]

    def album_setup(self, album_id: int) -> dict:
        with self.lock:
            r = self.conn.execute("SELECT setup_json FROM albums WHERE id = ?", (int(album_id),)).fetchone()
        try:
            doc = json.loads(r[0]) if r else {}
        except ValueError:
            doc = {}
        return doc if isinstance(doc, dict) else {}

    def save_album_setup(self, album_id: int, setup: dict) -> None:
        with self.lock, self.conn:
            self.conn.execute("UPDATE albums SET setup_json = ? WHERE id = ?", (json.dumps(setup or {}), int(album_id)))

    # ---------------------------------------------------------------- recents ---
    def add_recent(self, label: str, kind: str, scope: dict, count: int = 0) -> int:
        """Record a load; the same ``(kind, scope)`` again moves to the top. Keeps the newest RECENT_CAP."""
        sj = json.dumps(scope or {}, sort_keys=True)
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM recent WHERE kind = ? AND scope_json = ?", (kind, sj))
            cur = self.conn.execute("INSERT INTO recent (label, kind, scope_json, loaded_at, count) VALUES (?,?,?,?,?)",
                                    (label, kind, sj, _now(), int(count)))
            self.conn.execute("DELETE FROM recent WHERE id NOT IN (SELECT id FROM recent ORDER BY id DESC LIMIT ?)",
                              (RECENT_CAP,))
            assert cur.lastrowid is not None
            return int(cur.lastrowid)

    def recent(self) -> list[dict]:
        with self.lock:
            rows = self.conn.execute("SELECT id, label, kind, scope_json, loaded_at, count FROM recent "
                                     "ORDER BY id DESC").fetchall()
        return [{"id": r[0], "label": r[1], "kind": r[2], "scope": json.loads(r[3]), "loaded_at": r[4],
                 "count": r[5]} for r in rows]

    def get_recent(self, recent_id: int) -> dict | None:
        return next((r for r in self.recent() if r["id"] == int(recent_id)), None)

    def remove_recent(self, recent_id: int) -> bool:
        """Forget one entry of Previous runs (the folder itself is never touched). False when there is no such id."""
        with self.lock, self.conn:
            return self.conn.execute("DELETE FROM recent WHERE id = ?", (int(recent_id),)).rowcount > 0

    def clear_recent(self) -> None:
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM recent")

    # ---------------------------------------------- index of the sidecars ---
    def indexed_stamp(self, path: str) -> int | None:
        with self.lock:
            r = self.conn.execute("SELECT stamp FROM sidecar_index WHERE path = ?", (path,)).fetchone()
        return r[0] if r else None

    def index_sidecar(self, path: str, stamp: int, doc: dict | None, problem: str | None = None) -> None:
        """Replace the indexed tags and labels of ``path`` with the sidecar's content (None = no sidecar, or an
        unusable one: then ``problem`` says why)."""
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM tags WHERE path = ?", (path,))
            self.conn.execute("DELETE FROM annotations WHERE path = ?", (path,))
            for t in (doc or {}).get("tags", []):
                self.conn.execute("INSERT OR IGNORE INTO tags (path, tag, created) VALUES (?, ?, ?)", (path, t, _now()))
            for s, payload in ((doc or {}).get("annotations") or {}).items():
                self.conn.execute("INSERT OR REPLACE INTO annotations (path, source, payload_json) VALUES (?,?,?)",
                                  (path, s, json.dumps(payload)))
            self.conn.execute("INSERT OR REPLACE INTO sidecar_index (path, stamp, problem) VALUES (?, ?, ?)",
                              (path, stamp, problem))

    def sidecar_problem(self, path: str) -> str | None:
        with self.lock:
            r = self.conn.execute("SELECT problem FROM sidecar_index WHERE path = ?", (path,)).fetchone()
        return r[0] if r else None

    def tags(self, path: str) -> list[str]:
        with self.lock:
            return [r[0] for r in self.conn.execute("SELECT tag FROM tags WHERE path = ? ORDER BY tag", (path,))]

    def paths_with_tag(self, tag: str) -> set[str]:
        with self.lock:
            return {r[0] for r in self.conn.execute("SELECT path FROM tags WHERE tag = ?", (tag,))}

    def annotations(self, path: str) -> list[dict]:
        with self.lock:
            rows = self.conn.execute("SELECT source, payload_json FROM annotations WHERE path = ? ORDER BY source",
                                     (path,)).fetchall()
        return [{"source": s, "payload": json.loads(p)} for s, p in rows]

    def labeled_count(self, folder: str, source: str) -> int:
        """How many photos directly in ``folder`` (no subfolders) have a ``source`` label payload in the index."""
        base = str(folder).rstrip("/") + "/"
        pat = base.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        with self.lock:
            rows = self.conn.execute("SELECT path FROM annotations WHERE source = ? AND path LIKE ? ESCAPE '!'",
                                     (source, pat)).fetchall()
        return sum(1 for (p,) in rows if "/" not in p[len(base):])

    # -------------------------------------------------------------- exif cache ---
    def cached_exif(self, path: str, mtime_ns: int, size: int):
        """(hit, date_taken, gps): gps is [lat, lon] or [lat, lon, elev_m] from the photo's EXIF, or None."""
        with self.lock:
            r = self.conn.execute("SELECT mtime_ns, size, date_taken, gps FROM exif_cache WHERE path = ?",
                                  (path,)).fetchone()
        if not (r and r[0] == mtime_ns and r[1] == size):
            return False, None, None
        try:
            gps = json.loads(r[3]) if r[3] else None
        except ValueError:
            gps = None
        return True, r[2], gps if isinstance(gps, list) else None

    def cache_exif(self, path: str, mtime_ns: int, size: int, date_taken: str | None, gps: list | None,
                   exposure: float | None = None, shot: dict | None = None) -> None:
        with self.lock, self.conn:
            self.conn.execute("INSERT OR REPLACE INTO exif_cache (path, mtime_ns, size, date_taken, gps, exposure, shot) "
                              "VALUES (?,?,?,?,?,?,?)", (path, mtime_ns, size, date_taken, json.dumps(gps) if gps else None,
                                                         exposure, json.dumps(shot) if shot else None))

    def cached_shot(self, path: str) -> dict:
        """``{iso, focal_mm, f}`` cached with the photo's EXIF (only those the photo records), or ``{}``."""
        with self.lock:
            r = self.conn.execute("SELECT shot FROM exif_cache WHERE path = ?", (path,)).fetchone()
        try:
            d = json.loads(r[0]) if r and r[0] else {}
        except ValueError:
            return {}
        return {k: d[k] for k in ("iso", "focal_mm", "f") if isinstance(d.get(k), (int, float)) and d[k] > 0}

    def cached_camera(self, path: str) -> str | None:
        """The camera name (``imageio.camera_name``) cached with the photo's EXIF, or None."""
        with self.lock:
            r = self.conn.execute("SELECT shot FROM exif_cache WHERE path = ?", (path,)).fetchone()
        try:
            d = json.loads(r[0]) if r and r[0] else {}
        except ValueError:
            return None
        cam = d.get("camera") if isinstance(d, dict) else None
        return cam if isinstance(cam, str) and cam else None

    def cached_edit_time(self, path: str) -> bool:
        """The cached date is only the time the file was last changed (EXIF DateTime), not a capture time."""
        with self.lock:
            r = self.conn.execute("SELECT shot FROM exif_cache WHERE path = ?", (path,)).fetchone()
        try:
            d = json.loads(r[0]) if r and r[0] else {}
        except ValueError:
            return False
        return isinstance(d, dict) and d.get("edit_time") is True

    def cached_exposure(self, path: str) -> float | None:
        """The exposure time (seconds) cached with the photo's EXIF, or None."""
        with self.lock:
            r = self.conn.execute("SELECT exposure FROM exif_cache WHERE path = ?", (path,)).fetchone()
        return float(r[0]) if r and isinstance(r[0], (int, float)) else None

    # ------------------------------------------------------------ saved sites ---
    def sites(self) -> list[dict]:
        """Saved locations, newest first: ``{name, lat, lon[, elev_m]}``."""
        try:
            doc = json.loads(self.get_meta(SITES_KEY) or "[]")
        except ValueError:
            doc = []
        return [s for s in doc if isinstance(s, dict) and {"name", "lat", "lon"} <= set(s)] if isinstance(doc, list) else []

    def save_site(self, name: str, lat: float, lon: float, elev_m: float | None = None) -> list[dict]:
        """Add (or move to the top, by name, case-insensitive) one saved location. Keeps the newest SITES_CAP."""
        name = str(name or "").strip()[:80]
        if not name:
            raise ValueError("a saved location needs a name")
        site = {"name": name, "lat": float(lat), "lon": float(lon)}
        if elev_m is not None:
            site["elev_m"] = float(elev_m)
        with self.lock:
            rest = [s for s in self.sites() if s["name"].casefold() != name.casefold()]
            out = ([site] + rest)[:SITES_CAP]
            self.set_meta(SITES_KEY, json.dumps(out))
        return out

    def remove_site(self, name: str) -> list[dict]:
        with self.lock:
            out = [s for s in self.sites() if s["name"].casefold() != str(name or "").strip().casefold()]
            self.set_meta(SITES_KEY, json.dumps(out))
        return out
