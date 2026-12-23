"""LocalSource: the photo-source protocol (``base.py``) over folders on disk, no server and no credentials.

- Photos: image files under the folders the user loaded (``imageio`` extensions, a RAW twin of a JPG is dropped),
  sorted by capture date then name, rows shaped like Facet's. ``path`` is the resolved path with forward slashes.
- Truth is beside the photo: tags and sky labels in ``<photo>.astro-id.json`` (``localstore``); the database is an
  index plus the user's albums and recent loads. The site of a folder stays in its ``astro-id.toml``.
- Safety: the page server is the boundary (loopback plus a secret URL); this source adds a guard so a page bug or
  a crafted path cannot reach outside the folders the user chose. Only ``allow_root(path)`` grants a folder (or one
  image); every read, thumbnail and write needs its path inside a granted root, else a 403 ``FacetError`` (``photo``
  answers None). ``list_photos(path_prefix=...)`` never grants anything. Non-image files are refused (415).
- A sidecar that exists but cannot be used (damaged, a link, from a newer version) is never overwritten: writes to
  that photo fail with a 409 that names the file, reads flag it as ``sidecar_problem``.
- A folder that cannot be written answers writes with a 403 ``FacetError`` that says so; reads keep working.
"""
from __future__ import annotations

import hashlib
import io
import logging
import os
import re
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from PIL import ExifTags, Image

from .. import config as cfgmod
from .. import photoinfo
from ..core.image import open_image
from ..imageio import DIRECT_EXT, RAW_EXT, camera_name, exif_gps, load_rgb_preview, select_inputs
from .base import FacetError
from .localstore import LIBRARY, LocalStore, load_sidecar, sidecar_path, sidecar_stamp, write_sidecar

log = logging.getLogger("astro_id.sources.local")

MAX_PHOTOS = 2000
THUMB_VERSION = 2   # part of the cached name; 2: portrait RAW files are not turned any more (0.15.0)
THUMB_MIN, THUMB_MAX, THUMB_DEFAULT = 16, 1600, 320   # 1600: the viewer's large photo
IMAGE_EXT = DIRECT_EXT | RAW_EXT
_DRIVE = re.compile(r"^[A-Za-z]:")


def normalize_path(text: str) -> str:
    """One spelling of a path: backslashes to ``/``, no duplicate or trailing slash, ``\\\\?\\`` prefix dropped,
    ``\\\\host\\share`` kept as ``//host/share``. Does not touch the disk."""
    s = str(text or "").strip()
    if not s or "\0" in s:
        raise ValueError("empty or invalid path")
    s = s.replace("\\", "/")
    if s.startswith("//?/UNC/"):
        s = "//" + s[8:]
    elif s.startswith("//?/"):
        s = s[4:]
    unc = s.startswith("//") and not s.startswith("///")
    s = re.sub(r"/{2,}", "/", s)
    if unc:
        s = "/" + s
    if len(s) > 1 and s.endswith("/") and not re.fullmatch(r"[A-Za-z]:/", s):
        s = s.rstrip("/")
    return s


def _resolve(text: str) -> Path:
    p = Path(normalize_path(text))
    try:
        return p.resolve()
    except OSError:
        return Path(os.path.abspath(p))


def _key(p: Path) -> str:
    return p.as_posix()


def _inside(child: Path, root: Path) -> bool:
    try:
        child.relative_to(root)
        return True
    except ValueError:
        return False


def _dir_writable(folder: Path) -> bool:
    """Can a file be created in ``folder``? Tried for real (permission bits lie on Windows and network shares)."""
    probe = folder / f".astro-id-write-test-{os.getpid()}"
    try:
        probe.write_bytes(b"")
    except OSError:
        return False
    try:
        probe.unlink()
    except OSError:
        pass
    return True


def _gps(ex) -> list | None:
    """EXIF GPS IFD -> [lat, lon] or [lat, lon, elev_m] (``imageio.exif_gps``, 0.13.0: one reader for the engine too)."""
    return exif_gps(ex)


def _num(v) -> float | None:
    """An EXIF number (int, rational or a one-item tuple) as a positive float, else None."""
    if isinstance(v, (tuple, list)):
        v = v[0] if v else None
    try:
        f = float(v) if v is not None else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return f if f and f > 0 else None


def _capture_exif(path: Path) -> tuple[str | None, list | None, float | None, dict]:
    """EXIF capture time as Facet's naive ``YYYY:MM:DD HH:MM:SS`` (Pillow only, also for most RAW), the GPS
    position the camera or phone recorded, the exposure time in seconds, and the other shot settings
    ``{iso, focal_mm, f}`` (0.5.0, columns of the photo list) plus ``camera`` (0.12.19, ``imageio.camera_name``);
    each None or left out when absent."""
    try:
        with open_image(path) as im:
            ex = im.getexif()
            sub = ex.get_ifd(ExifTags.IFD.Exif) if ex else {}
            taken = sub.get(36867) or sub.get(36868)
            raw = taken or (ex.get(306) if ex else None)
            gps = _gps(ex)
            exp = sub.get(33434)
            shot = {k: _num(sub.get(t)) for k, t in (("iso", 34855), ("focal_mm", 37386), ("f", 33437))}
            cam = camera_name(ex.get(271), ex.get(272)) if ex else None
    except Exception:
        return None, None, None, {}
    exposure = _num(exp)
    shot = {k: (round(v) if k == "iso" else round(v, 1)) for k, v in shot.items() if v}
    if cam:
        shot["camera"] = cam     # 0.12.19: kept with the shot settings (the clock offset is per camera)
    if not raw:
        return None, gps, exposure, shot
    if not taken:
        shot["edit_time"] = True     # 0.15.0 (#15): only when the file was last changed, not the camera's time
    try:
        return (datetime.strptime(str(raw).strip("\x00 "), "%Y:%m:%d %H:%M:%S").strftime("%Y:%m:%d %H:%M:%S"), gps,
                exposure, shot)
    except ValueError:
        return None, gps, exposure, shot


def _photos_below(d: Path, depth: int = 4, budget: int = 2000) -> int:
    """Photos further down in ``d``'s subfolders (up to ``depth`` levels, at most ``budget`` entries looked at), so a
    parent whose nights are deeper still names the way to them (H02). Export and hidden folders are skipped."""
    n, todo, seen = 0, [(d, 0)], 0
    while todo and seen < budget:
        cur, lvl = todo.pop()
        try:
            entries = list(os.scandir(cur))
        except OSError:
            continue
        for e in entries:
            seen += 1
            if e.name.startswith("."):
                continue
            if e.is_dir(follow_symlinks=False):
                if lvl < depth and not is_export_folder(Path(e.path)):
                    todo.append((Path(e.path), lvl + 1))
            elif lvl > 0 and Path(e.name).suffix.lower() in IMAGE_EXT:
                n += 1
    return n


SKY_SOURCE = "astro-id"   # the annotation source of astro-id's sky labels (``facet.sync.ANNOTATION_SOURCE``)


def listed_photos(d: Path) -> list[Path]:
    """The photos a load of folder ``d`` lists: directly in it, not hidden, one per stem (``select_inputs``: a JPG
    beats its RAW twin). Raises OSError when the folder cannot be read."""
    found = [d / f for f in sorted(os.listdir(d))
             if not f.startswith(".") and Path(f).suffix.lower() in IMAGE_EXT and (d / f).is_file()]
    return select_inputs(found)


def _sync_index(store: LocalStore, p: Path) -> None:
    """Make the database index of photo ``p`` agree with its sidecar (the sidecar wins); a sidecar whose stamp did
    not change is not read again."""
    k, stamp = _key(p), sidecar_stamp(p)
    if store.indexed_stamp(k) != stamp:
        doc, problem = load_sidecar(p) if stamp else (None, None)
        store.index_sidecar(k, stamp, doc, problem)


def has_sky_labels(p: Path, store: LocalStore | None = None) -> bool:
    """Is photo ``p`` solved: does its sidecar hold astro-id's sky labels (the ``astro-id`` annotation payload, which
    a save writes only for a solved frame)? A sidecar with only the "plate-solve failed" status tag is not.
    ``store``: through its index (the step 3 rows read the same index), else the sidecar is read."""
    if not sidecar_stamp(p):
        return False
    if store is None:
        doc = load_sidecar(p)[0]
        return isinstance(((doc or {}).get("annotations") or {}).get(SKY_SOURCE), dict)
    p = p.resolve()
    _sync_index(store, p)
    return any(r.get("source") == SKY_SOURCE and isinstance(r.get("payload"), dict)
               for r in store.annotations(_key(p)))


def solved_beside_photos(d: Path, store: LocalStore | None = None, failed: set[str] | frozenset = frozenset()) -> int:
    """B-L2 (0.12.12): how many of the photos a load of ``d`` lists are solved, the same count as step 3's
    "k / n solved": a photo is solved when its sidecar holds sky labels (:func:`has_sky_labels`) and its latest solve
    did not fail (``failed``: the resolved paths the folder's last run did not solve; their sidecar may still hold an
    earlier solve's labels, which a failed photo never overwrites). A leftover sidecar of a deleted photo and the
    sidecar of a RAW whose JPG is listed do not count either (the recents line said "9 of 9" for 6 / 9)."""
    try:
        return sum(1 for p in listed_photos(d) if _key(p.resolve()) not in failed and has_sky_labels(p, store))
    except OSError:
        return 0


def is_export_folder(d: Path) -> bool:
    """``<name>-annotated``: where Export writes labeled copies, never a night of its own."""
    return d.name.lower().endswith("-annotated")


class LocalSource:
    kind = "local"
    name = "Local folders"
    start_folder: str | None = None     # the first command-line folder: the page loads it at once
    url = ""

    def __init__(self, folders=None, *, store: LocalStore | None = None, db_path: str | Path | None = None):
        self.store = store or LocalStore(db_path)
        self.roots: list[Path] = []
        self._lock = threading.RLock()       # read-change-write-reindex of a sidecar, and the root list
        for f in folders or []:
            self.allow_root(f)

    # ------------------------------------------------------------ identity ---
    @property
    def key(self) -> str:
        return LIBRARY

    @property
    def can_write(self) -> bool:
        """True unless every loaded folder is read-only (nothing loaded yet counts as writable)."""
        dirs = [r if r.is_dir() else r.parent for r in self.roots]
        return not dirs or any(_dir_writable(d) for d in dirs)

    def server_version(self) -> str | None:
        return "local"

    def features(self) -> dict:
        return {"albums": True, "tags": True, "gps": True, "annotations_put": True, "annotations_read": True,
                "annotations_batch": False, "annotation_summary": False, "plugin_tags": False, "model_d": False,
                "standalone": True}

    @contextmanager
    def job(self):
        yield self

    def photo_page_url(self, path: str) -> str | None:
        return None

    # --------------------------------------------------------------- roots ---
    def allow_root(self, folder) -> Path:
        """Grant reads and writes under ``folder`` (a folder, or one image file). Called for what the user chose
        (a command-line folder, a folder pick); nothing else grants. Raises FacetError 404 when it is missing."""
        try:
            p = _resolve(str(folder))
        except ValueError as exc:
            raise FacetError(str(exc), 400) from None
        if not p.exists():
            raise FacetError(f"no such folder: {_key(p)}", 404)
        with self._lock:
            if not any(p == r or _inside(p, r) for r in self.roots):
                self.roots = [r for r in self.roots if not _inside(r, p)] + [p]
        return p

    def root_keys(self) -> list[str]:
        """The granted roots, as path keys (forward slashes)."""
        return [_key(r) for r in list(self.roots)]

    def _in_roots(self, p: Path) -> bool:
        return any(p == r or _inside(p, r) for r in list(self.roots))

    def granted(self, text: str) -> bool:
        """Whether ``text`` lies inside a granted folder (or is a granted photo), so reads and writes of it are
        allowed. An invalid path is not granted. #31: a restart keeps only the command-line folders."""
        try:
            return self._in_roots(_resolve(text))
        except ValueError:
            return False

    def _dir_allowed(self, d: Path) -> bool:
        """``d`` is a granted folder or inside one (a file root does not grant its parent folder)."""
        return any(r.is_dir() and (d == r or _inside(d, r)) for r in list(self.roots))

    def _allowed(self, text: str, *, must_exist: bool = True) -> Path:
        try:
            p = _resolve(text)
        except ValueError as exc:
            raise FacetError(str(exc), 400) from None
        if not self._in_roots(p):
            raise FacetError("that path is outside the folders you chose", 403)
        if must_exist and not p.exists():
            raise FacetError(f"not found: {_key(p)}", 404)
        return p

    def _photo_file(self, text: str) -> Path:
        """The resolved image path; 403 outside the granted roots, 404 when missing, 415 when not an image."""
        p = self._allowed(text)
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXT:
            raise FacetError("not a photo", 415)
        return p

    def _existing_photo(self, text: str) -> Path | None:
        """Like ``_photo_file`` but a path that does not exist is None (a tag on a missing photo changes nothing)."""
        try:
            if not _resolve(text).exists():
                return None
        except ValueError as exc:
            raise FacetError(str(exc), 400) from None
        return self._photo_file(text)

    @staticmethod
    def _album_id(album_id) -> int:
        try:
            return int(album_id)
        except (TypeError, ValueError):
            raise FacetError("no such album", 404) from None

    # ------------------------------------------------------------- listing ---
    def _scan(self, base: Path) -> list[Path]:
        if base.is_file():
            return [base] if base.suffix.lower() in IMAGE_EXT else []
        # the chosen folder only: subfolders are never loaded (load a subfolder by choosing it)
        found = [base / f for f in sorted(os.listdir(base))
                 if not f.startswith(".") and Path(f).suffix.lower() in IMAGE_EXT and (base / f).is_file()]
        out = []
        for f in select_inputs(found):
            r = f.resolve()
            if any(r == b or _inside(r, b) for b in self.roots):       # a symlink out of the folder is skipped
                out.append(r)
        return out

    @staticmethod
    def folder_state(folder: str | Path) -> dict | None:
        """What a folder holds now, read from disk (no grant needed: it is only counted, never listed or read):
        ``count`` photos directly in it (as a load would count them), whether its own ``astro-id.toml`` has a
        ``site`` and a ``clock_offset``. A single photo (loaded by itself) is ``{"count": 1, "photo": True}``. None
        when it is gone (moved or deleted)."""
        base = Path(folder)
        try:
            if base.is_file():
                return ({"count": 1, "photo": True, "site": False, "time": False, "setup": False}
                        if base.suffix.lower() in IMAGE_EXT else None)
            if not base.is_dir():
                return None
            n = len(listed_photos(base))
        except OSError:
            return None
        cfg = cfgmod.load_config(cfgmod.find_config(base))
        return {"count": n, "site": cfgmod.site_from_dict(cfg.get("site")) is not None,
                "time": "clock_offset" in cfg, "setup": bool(cfg)}

    def subfolders(self, folder: str | Path, limit: int = 20, failed_in=None) -> list[dict]:
        """The folders directly below ``folder`` that hold photos or their own ``astro-id.toml`` (nights kept one per
        subfolder), by name: ``[{name, path, count, setup, solved}]``. Export folders (``<name>-annotated`` beside
        ``<name>``) and hidden ones are left out. Used to point from a parent folder to its nights; never loaded
        (findings H01, H02). ``failed_in(folder) -> set``: the photos whose latest solve failed
        (:func:`solved_beside_photos`)."""
        base = Path(folder)
        out = []
        try:
            subs = sorted((d for d in base.iterdir() if d.is_dir() and not d.name.startswith(".")),
                          key=lambda d: d.name.lower())
        except OSError:
            return []
        for d in subs:
            if is_export_folder(d):
                continue
            st = self.folder_state(d)
            if st is None:
                continue
            below = 0 if (st["count"] or st["setup"]) else _photos_below(d)
            if not st["count"] and not st["setup"] and not below:
                continue
            key = d.resolve().as_posix()
            out.append({"name": d.name, "path": key, "count": st["count"], "setup": st["setup"],
                        "solved": solved_beside_photos(d, getattr(self, "store", None),
                                                     failed_in(key) if failed_in else frozenset()),
                        "below": below})
            if len(out) >= limit:
                break
        return out

    def _exif(self, p: Path) -> tuple[str | None, list | None]:
        """(date_taken, gps) from the photo's EXIF, cached in the store by mtime and size."""
        try:
            st = p.stat()
        except OSError:
            return None, None
        hit, date, gps = self.store.cached_exif(_key(p), st.st_mtime_ns, st.st_size)
        if hit:
            return date, gps
        date, gps, exposure, shot = _capture_exif(p)
        self.store.cache_exif(_key(p), st.st_mtime_ns, st.st_size, date, gps, exposure, shot)
        return date, gps

    def _date(self, p: Path) -> str | None:
        return self._exif(p)[0]

    def _sync_index(self, p: Path) -> None:
        """Make the database index agree with the sidecar (the sidecar wins)."""
        _sync_index(self.store, p)

    def _config_for(self, p: Path, cache: dict) -> Path | None:
        """The ``astro-id.toml`` the engine would use for ``p``: the one in ``p``'s own folder (``find_config``; parents
        are never searched), the same file the engine reads."""
        d = p.parent
        if d not in cache:
            cache[d] = cfgmod.find_config(d)
        return cache[d]

    def _site(self, p: Path, cache: dict) -> tuple[float, float] | None:
        """The site the engine would solve ``p`` with: the ``site`` of the ``astro-id.toml`` in ``p``'s folder, or
        nothing."""
        f = self._config_for(p, cache)
        site = cfgmod.site_from_dict(cfgmod.load_config(f).get("site")) if f else None
        return (site.lat, site.lon) if site else None

    def _own_position(self, p: Path, cache: dict) -> bool:
        """True when the solve takes ``p``'s position from the photo itself (its own astro-id.toml or ``[photos]``
        entry, its XMP, its EXIF GPS: ``photoinfo.list_site``), so a folder site does not reach it."""
        f = self._config_for(p, cache)
        if ("cfg", f) not in cache:
            cache[("cfg", f)] = cfgmod.load_config(f) if f else {}
        return photoinfo.list_site(p, cache[("cfg", f)], self._exif(p)[1], None)[1] is not None

    def _row(self, p: Path, cache: dict | None = None) -> dict:
        self._sync_index(p)
        k = _key(p)
        cache = {} if cache is None else cache
        site = self._site(p, cache)
        date, gps = self._exif(p)
        # 0.12.19 (owner 2026-12-18: the side panel said "no site" for a photo that carries GPS): a photo's own EXIF
        # GPS is its site; the folder's site fills only photos without one. 0.13.0: by the solve's one rule
        # (photoinfo.list_site): the photo's astro-id.toml or [photos] site, its XMP GPS, its EXIF GPS, the folder's.
        # gps_manually_set 1 = the folder's site; ``site_rule`` says which
        f = self._config_for(p, cache)
        if ("cfg", f) not in cache:
            cache[("cfg", f)] = cfgmod.load_config(f) if f else {}
        cfg = cache[("cfg", f)]
        pos, rule = photoinfo.list_site(p, cfg, gps, site)
        row = {"path": k, "filename": p.name, "date_taken": date, "date_manually_set": 0,
               "category": "astro", "gps_latitude": pos[0] if pos else None,
               "gps_longitude": pos[1] if pos else None, "gps_manually_set": 1 if rule == "folder" else 0,
               "site_rule": rule,
               "manual_tags": self.store.tags(k), "album_tags": [], "tags": [],
               # where the photo itself says it was taken ([lat, lon] or [lat, lon, elev_m]): its site for the solve
               # (with its elevation), and the page still offers it as the folder's site for the other photos
               "photo_gps": gps,
               # the camera that took it (EXIF Make + Model), for the per-camera clock offset (0.12.19)
               "camera": self.store.cached_camera(k),
               # ``date_taken`` is only when the file was last changed (0.15.0): never the camera's clock
               "edit_time": self.store.cached_edit_time(k),
               # the exposure time (s): a daytime shutter speed marks a photo as not a night-sky photo (0.4.0)
               "exposure_s": self.store.cached_exposure(k),
               # ISO, focal length (mm) and f-number: columns of the photo list, sortable (0.5.0)
               **self.store.cached_shot(k)}
        problem = self.store.sidecar_problem(k)
        if problem:
            row["sidecar_problem"] = f"{sidecar_path(p).name} {problem}"
        return row

    def list_photos(self, *, path_prefix: str | None = None, category: str | None = None, tag: str | None = None,
                    album_id: int | str | None = None, date_from: str | None = None, limit: int | None = None,
                    extra: dict | None = None) -> list[dict]:
        """Photos inside the granted roots. ``path_prefix`` (a folder or one image) must lie inside a granted root,
        else 403; an album's items that do not are skipped with a warning; with neither, everything granted.
        Nothing here grants a root."""
        bases: list[Path] = []
        if path_prefix not in (None, ""):
            base = self._allowed(path_prefix, must_exist=False)
            if base.exists():
                bases.append(base)     # a folder inside a granted root that is gone lists nothing
        elif album_id not in (None, ""):
            aid = self._album_id(album_id)
            if not self.store.has_album(aid):
                raise FacetError("no such album", 404)
            for item, _ in self.store.album_items(aid):
                try:
                    bases.append(self._allowed(item))
                except FacetError as exc:
                    log.warning("album item skipped (%s): %s", exc, item)
        else:
            bases = list(self.roots)
        if category not in (None, "", "astro"):
            return []
        seen: dict[str, Path] = {}
        for b in bases:
            for p in self._scan(b):
                seen.setdefault(_key(p), p)
        cache: dict = {}
        rows = [self._row(p, cache) for p in seen.values()]
        if tag:
            rows = [r for r in rows if tag in r["manual_tags"]]
        if date_from:
            df = str(date_from).replace("-", ":")
            rows = [r for r in rows if r["date_taken"] and r["date_taken"] >= df]
        rows.sort(key=lambda r: (r["date_taken"] or "9999", r["filename"].lower(), r["path"]))
        cap = min(int(limit), MAX_PHOTOS) if limit else MAX_PHOTOS
        return rows[:cap]

    def photo(self, path: str) -> dict | None:
        try:
            p = self._allowed(path, must_exist=False)
        except FacetError:
            return None                       # outside the granted folders (or an invalid path): not a photo here
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXT:
            return None
        return self._row(p)

    # ---------------------------------------------------------- thumbnails ---
    def thumbnail(self, path: str, size: int | None = None) -> tuple[bytes, str]:
        p = self._photo_file(path)
        px = max(THUMB_MIN, min(THUMB_MAX, int(size or THUMB_DEFAULT)))
        st = p.stat()
        cache_dir = self.store.path.parent / "thumbs"
        name = hashlib.sha256(f"{_key(p)}|{st.st_mtime_ns}|{st.st_size}|{px}|{THUMB_VERSION}".encode()).hexdigest()[:40] + ".jpg"
        cached = cache_dir / name
        try:
            return cached.read_bytes(), "image/jpeg"
        except OSError:
            pass
        try:
            im = load_rgb_preview(p, width=px)
            im.thumbnail((px, px), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.convert("RGB").save(buf, "JPEG", quality=82)
        except Exception as exc:
            raise FacetError(f"cannot read this image: {exc}", 422) from None
        data = buf.getvalue()
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(data)
        except OSError:
            pass
        return data, "image/jpeg"

    # ------------------------------------------------------ writes (sidecar) ---
    def _edit(self, p: Path, change) -> bool:
        """Read the sidecar, apply ``change(doc) -> bool`` (True = it changed something), write it, re-index.
        A write the folder refuses is a 403 with a plain message; nothing is half written."""
        with self._lock:
            doc, problem = load_sidecar(p)
            if problem:
                raise FacetError(f"{sidecar_path(p).name} {problem}; nothing was saved, fix or delete that file", 409)
            doc = doc or {"tags": [], "annotations": {}}
            if not change(doc):
                return False
            try:
                write_sidecar(p, doc)
            except OSError:
                raise FacetError("this folder is read-only, so nothing was saved", 403) from None
            stamp = sidecar_stamp(p)
            self.store.index_sidecar(_key(p), stamp, doc if stamp else None)
            return True

    def batch_add_tag(self, tag: str, paths: list[str]) -> int:
        tag = (tag or "").strip()
        if not tag:
            raise FacetError("empty tag", 400)
        files = [f for f in (self._existing_photo(x) for x in paths) if f is not None]
        n = 0
        for p in files:
            def add(doc):
                if tag in doc["tags"]:
                    return False
                doc["tags"] = [*doc["tags"], tag]
                return True
            n += bool(self._edit(p, add))
        return n

    def delete_tag(self, path: str, tag: str) -> bool:
        def drop(doc):
            if tag not in doc["tags"]:
                return False
            doc["tags"] = [t for t in doc["tags"] if t != tag]
            return True
        p = self._existing_photo(path)
        return p is not None and self._edit(p, drop)

    def batch_remove_tag(self, tag: str, paths: list[str]) -> dict:
        return {"affected": sum(1 for x in paths if self.delete_tag(x, tag)), "skipped_foreign": 0}

    def put_annotation(self, path: str, source: str, payload: dict) -> dict:
        if not source or not isinstance(payload, dict):
            raise FacetError("an annotation needs a source and an object payload", 422)
        p = self._photo_file(path)

        def put(doc):
            if doc["annotations"].get(source) == payload:
                return False
            doc["annotations"] = {**doc["annotations"], source: payload}
            return True
        self._edit(p, put)
        return {"path": _key(p), "source": source, "stored": True}

    def delete_annotation(self, path: str, source: str) -> bool:
        def drop(doc):
            if source not in doc["annotations"]:
                return False
            doc["annotations"] = {k: v for k, v in doc["annotations"].items() if k != source}
            return True
        return self._edit(self._photo_file(path), drop)

    def annotations(self, path: str) -> list[dict]:
        p = self._photo_file(path)
        self._sync_index(p)
        return self.store.annotations(_key(p))

    # -------------------------------------------------------------- albums ---
    def albums(self) -> list[dict]:
        return self.store.albums()

    def create_album(self, name: str, paths: list[str] | None = None) -> int:
        """A new album, optionally with folders or photos (each must be inside a granted root)."""
        try:
            aid = self.store.create_album(name)
        except ValueError as exc:
            raise FacetError(str(exc), 409) from None
        if paths:
            self.add_to_album(aid, paths)
        return aid

    def rename_album(self, album_id, name: str) -> bool:
        try:
            return self.store.rename_album(self._album_id(album_id), name)
        except ValueError as exc:
            raise FacetError(str(exc), 409) from None

    def delete_album(self, album_id) -> bool:
        return self.store.delete_album(self._album_id(album_id))

    def add_to_album(self, album_id, paths: list[str]) -> int:
        aid = self._album_id(album_id)
        if not self.store.has_album(aid):
            raise FacetError("no such album", 404)
        items = []
        for x in paths:
            p = self._allowed(x)
            items.append((_key(p), p.is_dir()))
        return self.store.add_album_items(aid, items)

    def grant_album(self, album_id) -> dict:
        """Grant every item of an album that still exists: only for an explicit user load of that album (a click
        on "load" or "load again"), never on a listing. Each item was inside a granted root when it was added
        (``add_to_album``). Returns ``{"granted": n, "missing": [paths]}``."""
        aid = self._album_id(album_id)
        if not self.store.has_album(aid):
            raise FacetError("no such album", 404)
        granted, gone = 0, []
        for item, _ in self.store.album_items(aid):
            try:
                self.allow_root(item)
                granted += 1
            except FacetError:
                gone.append(item)
        return {"granted": granted, "missing": gone}

    def remove_from_album(self, album_id, paths: list[str]) -> int:
        return self.store.remove_album_items(self._album_id(album_id), [_key(_resolve(x)) for x in paths])

    def album_setup(self, album_id) -> dict:
        return self.store.album_setup(self._album_id(album_id))

    def save_album_setup(self, album_id, setup: dict) -> None:
        aid = self._album_id(album_id)
        if not self.store.has_album(aid):
            raise FacetError("no such album", 404)
        self.store.save_album_setup(aid, setup)

    # ------------------------------------------------------------- recents ---
    def recent_loads(self) -> list[dict]:
        return self.store.recent()

    def add_recent(self, label: str, kind: str, scope: dict, count: int = 0) -> int:
        return self.store.add_recent(label, kind, scope, count)

    def remove_recent(self, recent_id: int) -> bool:
        return self.store.remove_recent(recent_id)

    # ------------------------------------------------------------ location ---
    def remove_site(self, path_prefix: str) -> dict:
        """#21 (2026-12-22): the folder's saved site removed, never replaced: its ``site`` dropped from the folder's own
        ``astro-id.toml`` (an older ``astro-id.json`` is read and moved on as every save does). Nothing else changes:
        its other settings, the photos' own GPS, XMP and per-photo sites, the saved locations list. ``removed`` False
        and nothing written when the folder has no site. The folder must be granted (403)."""
        folder = self._allowed(path_prefix)
        if not folder.is_dir():
            raise ValueError("a site is removed for a folder")
        if not self._dir_allowed(folder):
            raise FacetError("the folder of this photo was not chosen, only the photo; choose the folder", 403)
        with self._lock:
            found = cfgmod.find_config(folder)
            if not (found and "site" in cfgmod.load_config(found)):
                return {"removed": False, "written": []}
            try:
                path = cfgmod.update_config(folder, lambda cfg: cfg.pop("site", None))
            except OSError:
                raise FacetError("this folder is read-only, so the site was not removed", 403) from None
            except ValueError as exc:   # the folder's astro-id.toml has an error: never overwritten
                raise FacetError(str(exc), 409) from None
        return {"removed": True, "written": [_key(path)]}

    def set_location(self, lat: float, lon: float, *, path_prefix: str | None = None, album_id: int | None = None,
                     overwrite: bool = False, dry_run: bool = False) -> dict:
        """One site for a whole folder or album, never written outside what was chosen. Per changed photo the target
        is the ``astro-id.toml`` in the photo's own folder (the file the engine reads; parents are never searched),
        created if missing. In an album, a photo whose folder already has its own site is skipped unless
        ``overwrite``; a folder's own site is replaced when that folder is the scope (B-P22). ``skipped`` also counts
        the photos whose own position outranks a folder site in the solve (B-P32); a photo whose folder already has
        this very site is neither changed nor skipped. Every target must be
        inside a granted folder (a single-file root has none): checked, 403, before anything is written."""
        if (path_prefix is None) == (album_id is None):
            raise ValueError("a location is set for a folder or an album, exactly one")
        lat, lon = float(lat), float(lon)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"location out of range: {lat},{lon}")
        bases: list[Path] = []
        if path_prefix is not None:
            bases.append(self._allowed(path_prefix))
            scope = {"path_prefix": path_prefix}
        else:
            aid = self._album_id(album_id)
            if not self.store.has_album(aid):
                raise FacetError("no such album", 404)
            bases = [self._allowed(item) for item, _ in self.store.album_items(aid)]
            scope = {"album_id": aid}
        photos: dict[str, Path] = {}
        for b in bases:
            for p in self._scan(b):
                photos.setdefault(_key(p), p)
        cache: dict = {}
        changed = skipped = 0
        targets: dict[str, Path] = {}
        moved: set[str] = set()      # folders with a photo that gets the site
        held: set[str] = set()       # folders with a photo that keeps its own
        for p in photos.values():
            fk = _key(p).rsplit("/", 1)[0]
            # 0.15.1 (B-P22): for a folder, its own file's site is the very thing being set, so it never makes a
            # photo "keep its own" (the standalone page has no "also replace": the site could not be changed). An
            # album keeps another folder's own saved site, as previewed (B-P12).
            have = self._site(p, cache)
            if album_id is not None and have and not overwrite:
                skipped += 1
                held.add(fk)
                continue
            moved.add(fk)
            near = self._config_for(p, cache)
            # the photo's own folder's file (the one the solve reads), new if it has none
            target = (near if near is not None else p.parent / cfgmod.CONFIG_NAME).with_name(cfgmod.CONFIG_NAME)
            if not self._dir_allowed(target.parent):
                raise FacetError("the folder of this photo was not chosen, only the photo; choose the folder to set "
                                 "its location", 403)
            targets[_key(target)] = target
            if self._own_position(p, cache):
                skipped += 1     # 0.15.1 (B-P32): its own GPS, XMP or file outranks a folder site in the solve
            elif have is None or (round(have[0], 6), round(have[1], 6)) != (round(lat, 6), round(lon, 6)):
                changed += 1     # the same site again changes nothing (the source contract's "idempotent")
        if not dry_run:
            with self._lock:
                for t in targets.values():
                    cfg = cfgmod.load_config(cfgmod.find_config(t.parent))
                    site = {k: v for k, v in (cfg.get("site") or {}).items() if k == "name"}
                    cfg["site"] = {**site, "lat": lat, "lon": lon}
                    try:
                        cfgmod.write_config(t, cfg)
                    except OSError:
                        raise FacetError("this folder is read-only, so the location was not saved", 403) from None
                    except ValueError as exc:   # the folder's astro-id.toml has an error: never overwritten
                        raise FacetError(str(exc), 409) from None
        return {"scope": scope, "latitude": lat, "longitude": lon, "overwrite": bool(overwrite),
                "dry_run": bool(dry_run), "changed": changed, "skipped": skipped,
                "kept_folders": sorted(held - moved)}   # every photo of these keeps its own site: nothing may be written there
