"""``astro-id facet serve``: the astro session UI against a Facet library, standalone or as a Facet add-on.

Two modes share one ``App`` (the five-step session) and one static page:

- **standalone** (``facet serve``): binds 127.0.0.1 only; every URL carries a random per-start secret
  (``http://127.0.0.1:<port>/<secret>/``), any other path is 404, a request whose Host is not loopback is refused
  (DNS rebinding) and writes need a JSON body with no foreign Origin. Opens the page in a browser.
- **add-on** (``facet serve --addon``, started by Facet's supervisor, PLUGIN_BOUNDARY.md v0.2 §5/§8): reads
  ``FACET_URL``, ``FACET_TOKEN``, ``FACET_ADDON_ID``, ``FACET_LAUNCH_SECRET`` from the environment, binds
  127.0.0.1 port 0 (or ``FACET_PORT``) and prints exactly ``FACET_ADDON_PORT=<n>`` on stdout (everything else goes
  to stderr). ``GET /health?c=`` answers ``{"addon": id, "ack": hex HMAC-SHA256(secret, c)}``; every other request
  needs ``X-Facet-Launch: <secret>`` (403 otherwise). The page is served at ``/ui/`` and its API at ``/ui/api/...``
  with relative URLs only, because Facet's proxy mounts it at ``/addons/<id>/``. No cookies are set or read.
  The process Facet starts is a small keeper (keeper.py) and this server runs in its worker, so the add-on can
  restart itself on new code (``POST api/restart``) on the same port and launch secret, the session kept.

Flow (one page, two sections):

- **A. Setup for this folder or album**: photos (Facet's scope in add-on mode, else a folder or an album), location
  (one site for the folder / album, R-LOC), time offset, JPG/RAW. ``api/save-config`` writes it to every folder's
  ``astro-id.toml`` and, for an album, to the album setup store (the ledger's meta table, key ``album_setup:<id>``
  per Facet library).
- **B. Run**: plate solve (background thread, JSON-lines events; it writes **nothing** to Facet) -> the results
  review in the panel (``api/job`` ``done.review``) -> ``api/save`` writes object tags + sky labels (annotations) for the
  last solve's results -> culling (low priority; quality, keep/review/reject, re-cull without re-solving). The
  sky-label view (groups, min confidence, max magnitude, scores) is a display setting the panel sends to Facet over
  the bridge; ``api/annotations`` reads a photo's stored astro-id overlay so the panel can offer the controls.

Terms: **tags** = words that describe a photo (astro-id adds only 1-3 status tags); **object tags** = the sky objects
astro-id names in a photo (Facet's search and filters find them; an older Facet stores them as ordinary tags);
**sky labels** = names Facet draws over the photo (the
annotation payload); **labeled copies** = separate JPG files with the labels burned in (was "overlay images").
Facet's own reject / cull flags are never written.

**Local folders** (``astro-id serve --source local``, ``sources/serve_local.py``): the same standalone server and
``App`` over a ``LocalSource`` (no Facet). The source only reads and writes inside granted folders; a folder is
granted by a command-line argument or an explicit user action in the page (``api/pick/use``, an album "load", a
recent "load again"), never by a listing (``api/pick`` lists folder names only, ``api/photos`` never grants). Routes
only such a source has (``LOCAL_ROUTES``: ``api/pick``, ``api/pick/use``, ``api/local/albums``, ``api/recent``,
``api/recent/load``) answer 404 for a Facet source.
"""
from __future__ import annotations

import hmac
import json
import logging
import math
import os
import re
import secrets
import sys
import threading
import time
import webbrowser
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, parse_qsl, unquote, urlparse

from datetime import timezone

from .. import config as cfgmod
from .. import photoinfo
from .. import timeutil as tu
from ..cull import DEFAULT_RULE, merge_rule, validate_rule
from . import keeper
from .client import ALL_FRAMES, FacetClient, FacetError, addon_credentials, client_from_env, connect
from ..requirements import requirements_block
from ..ledger import Ledger
from .sync import (ANNOTATION_SOURCE, TAG_REVIEW, SyncContext, apply_results, facet_correction, facet_hints, gps_source,
                   parse_facet_date,
                   parse_path_map, to_local, undo as undo_saved)

if TYPE_CHECKING:
    from ..sources.base import PhotoSource

log = logging.getLogger("astro_id.facet")
STATIC = Path(__file__).with_name("static")
LAST_SITE = "last_site"
ALBUM_SETUP = "album_setup:"          # ledger meta key prefix: one album's saved setup (JSON), per Facet library
COPY_KEYS = ("on", "lines", "scores")
EXPORT_KEYS = ("lines", "scores", "legend")   # Export's plain-language options (panel step 6)
# The page/server contract version. index.html embeds the same string (const PAGE_VERSION); Facet's supervisor keeps
# an add-on process running while the page is read from disk on every load, so after an update the page can be newer
# than its server. The panel then asks the server to restart itself on the new code (api/restart, keeper.py); only
# a server too old for that gets the one-line "click Stop, then Open". Bump both together.
PAGE_VERSION = "2026-12-23.2"
# 0.13.0: a local row's site rule (photoinfo.list_site) -> the photo list's gps_source word
SITE_RULE_SOURCE = {"photo_file": "note", "folder_photo": "note", "xmp": "xmp", "exif_gps": "photo",
                    "folder": "folder-config"}
# The step 4 cut ("Save object tags at confidence >=", astro-id.toml ``min_confidence``) when nothing set one: the
# step 3 counts, the save and the job use it. The page's slider starts at the same value.
DEFAULT_MIN_CONFIDENCE = 65
PACKAGE = Path(__file__).resolve().parents[1]    # the astro_id package: its .py files are what a restart reloads
UPDATING = "Astro is updating: try again in a moment"
RELATIVE_PATH = ("Type the full path of the folder, starting with its drive letter (for example D:\\photos\\night one), "
                 "with \\\\server\\share, or with / on Linux and macOS")
BUSY_WORDS = {"solve": "a plate solve is running: try again when it ends",
              "export": "an export is running: try again when it ends",
              "save": "a save to Facet is running: try again when it ends",
              "undo": "an undo is running: try again when it ends"}


def code_stamp(root: Path = PACKAGE) -> str:
    """A fingerprint of the add-on's Python code on disk (keeper.code_stamp: every ``.py`` path, size and mtime)."""
    return keeper.code_stamp(root)


START_STAMP = code_stamp()   # taken when this module loaded, i.e. on the code this process runs


def build_info(root: Path = PACKAGE) -> dict:
    """What the page shows as its version: the package version, plus the git branch and short commit when the code
    runs from a checkout ("+" = uncommitted changes). Not at import: git would slow every add-on start and probe."""
    import subprocess

    from .. import __release__, __version__

    out: dict = {"version": __version__, "date": __release__, "branch": None, "commit": None}
    repo = root.parent
    if not (repo / ".git").exists():
        return out
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    def git(*a: str) -> str | None:
        try:
            r = subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, timeout=5,
                               creationflags=flags, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})   # never takes index.lock
        except (OSError, subprocess.SubprocessError):
            return None
        return r.stdout.strip() if r.returncode == 0 else None

    out["branch"] = git("rev-parse", "--abbrev-ref", "HEAD")
    commit = git("rev-parse", "--short", "HEAD")
    if commit and git("status", "--porcelain", "--untracked-files=no", "--", "astro_id"):
        commit += "+"
    out["commit"] = commit
    return out


_BUILD: dict | None = None


def debug_notes(cal: dict | None) -> dict | None:
    """0.12.8 owner "the debug should be tiered": the viewer's Debug notes and Copy debug info in three tiers
    (``steps.debug_info``), explained by this version (old sidecars too). None without notes; never raises."""
    if not isinstance(cal, dict) or not cal:
        return None
    from .. import __version__
    from ..steps import debug_info

    try:
        return debug_info(cal, __version__)
    except Exception as exc:  # noqa: BLE001 - the notes never cost the view
        log.warning("debug notes failed (%s)", exc)
        return None


def build_badge() -> dict:
    """build_info() once per process, on the first api/state (``build`` is the server builder below)."""
    global _BUILD
    if _BUILD is None:
        _BUILD = build_info()
    return _BUILD


def disk_page_version(path: Path | None = None) -> str | None:
    """The PAGE_VERSION of the page on disk now (what a panel opened or reloaded now gets), or None."""
    try:
        text = (path or STATIC / "index.html").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r'const PAGE_VERSION = "([^"]+)";', text)
    return m.group(1) if m else None


def restart_decision(supported: bool, code_changed: bool, busy: str | None, force: bool = False,
                     pending: bool = False, failed: dict | None = None) -> dict:
    """Whether the running add-on restarts itself now. ``code_changed``: new code on disk that passed its probe
    (keeper.UpdateGate). ``busy``: "solve" / "export" (a run in progress: never cut it, the panel asks again when it
    ends). New code that is still settling or being tried (``pending``) or that failed its probe (``failed``) is
    never restarted onto, not even with ``force`` (force only restarts on the code already running). Without new
    code on disk a restart would change nothing (``current``), unless ``force``."""
    if not supported:
        return {"restart": False, "reason": "unsupported"}
    if busy:
        return {"restart": False, "reason": "busy", "busy": busy}
    if failed:
        return {"restart": False, "reason": "update_failed", "update_failed": failed}
    if pending:
        return {"restart": False, "reason": "pending"}
    if not (code_changed or force):
        return {"restart": False, "reason": "current"}
    return {"restart": True}


def loaded_meta(body: dict, via: str) -> dict | None:
    """What a load is, as the panel names it (its ``loaded`` field: key, label, album) plus how to load it again
    (``via`` = "photos" | "scope" and the request body). Kept with the photo set, so a panel opened, reloaded or
    restarted later can say "Loaded: <label>" for the set this add-on still holds (B-P9). None when the page sent
    no valid ``loaded`` (an older page)."""
    m = body.get("loaded") if isinstance(body, dict) else None
    if not isinstance(m, dict):
        return None
    key, label = m.get("key"), m.get("label")
    if not (isinstance(key, str) and key and len(key) <= 200_000 and isinstance(label, str) and len(label) <= 300):
        return None
    album = m.get("album")
    if isinstance(album, dict) and str(album.get("id", "")).isdigit() and not isinstance(album.get("id"), bool):
        album = {"id": int(album["id"]), "name": str(album.get("name") or "")[:300]}
    else:
        album = None
    return {"key": key, "label": label, "album": album, "via": via,
            "body": {k: v for k, v in body.items() if k != "loaded"}}


def _plain(o):
    """json.dumps default for the handoff file: numpy scalars/arrays, paths and sets; anything else is refused."""
    if isinstance(o, (set, frozenset, tuple)):
        return list(o)
    if isinstance(o, Path):
        return str(o)
    if hasattr(o, "tolist"):
        return o.tolist()
    if hasattr(o, "item"):
        return o.item()
    raise TypeError(f"{type(o).__name__} is not JSON")


class SelfUpdate:
    """This server's view of its own code (add-on worker mode only): started on which code, may it restart."""

    def __init__(self, supported: bool, handoff: Path | None = None, root: Path = PACKAGE):
        self.supported = supported
        self.handoff = handoff
        self.root = root
        self.boot = secrets.token_hex(6)       # changes on every restart: the panel waits for a new one
        self.stamp = START_STAMP if root == PACKAGE else code_stamp(root)
        self.exit = None                       # callable: stop serving and exit with keeper.RESTART_EXIT
        self.gate: keeper.UpdateGate | None = None   # worker mode: settles and probes new code before offering it

    def code_changed(self) -> bool:
        """The code on disk differs from the code this process runs (not yet: whether it can serve)."""
        return code_stamp(self.root) != self.stamp

    def readiness(self) -> dict:
        """{ready, pending, failed}: may the add-on restart onto the code on disk (keeper.UpdateGate)? Without a
        gate (tests, standalone) any change counts as ready."""
        if not self.supported:
            return {"ready": False, "pending": False, "failed": None}
        if self.gate is None:
            return {"ready": self.code_changed(), "pending": False, "failed": None}
        return self.gate.status()

    def start_gate(self, argv: list[str], env: dict) -> None:
        """Worker mode: watch the code on disk; settle, then probe each new version once (keeper.py)."""
        self.gate = keeper.UpdateGate(self.stamp, lambda: keeper.probe(argv, env), settle=keeper.settle_seconds(env))
        threading.Thread(target=self.gate.run_forever, args=(keeper.watch_seconds(env),),
                         name="astro-update-watch", daemon=True).start()


def export_options(v) -> dict | None:
    """Saved Export options ({lines, scores, legend} booleans), or None."""
    return {k: v[k] for k in EXPORT_KEYS if isinstance(v.get(k), bool)} if isinstance(v, dict) else None


def _base(p) -> str:
    return str(p).replace(chr(92), "/").rsplit("/", 1)[-1]


def _fit_frames(results: dict, clock_camera: str | None) -> tuple[dict, str | None]:
    """0.12.19: the frames Auto may fit the clock from, and the camera that clock is. A frame whose folder offset was
    not applied (another camera, or no camera name) is left out: its fit is relative to no offset. With the folder's
    ``clock_camera``, only that camera's frames; without, the camera with the most frames that pin the time (ties:
    by name), so a fit is never taken from one camera for another (owner 2026-12-18, reviewed with Fable)."""
    from ..config import same_camera

    ok = {p: fr for p, fr in (results or {}).items() if isinstance(fr, dict)
          and ((fr.get("clock") or {}).get("note") not in ("other_camera", "camera_unknown", "edit_time"))}
    if clock_camera:
        return {p: fr for p, fr in ok.items() if same_camera(fr.get("camera"), clock_camera)}, clock_camera

    from ..session import _one_camera

    keep = {id(fr) for fr in _one_camera(list(ok.values()))}
    narrowed = {p: fr for p, fr in ok.items() if id(fr) in keep}
    cams = {fr.get("camera") or "" for fr in narrowed.values() if _pins(fr)}
    return narrowed, (next(iter(cams)) or None) if len(cams) == 1 else None


def _pins(fr: dict) -> bool:
    pf = fr.get("planet_fit")
    return bool(fr.get("solved") and fr.get("solver") != "stack-copy" and fr.get("time_source") not in ("facet", "sky")
                and ((isinstance(pf, dict) and pf.get("clear") and isinstance(pf.get("delta_min"), (int, float)))
                     or isinstance(fr.get("best_fit_delta_min"), (int, float))))


def time_fit(results: dict, offset, clock_camera: str | None = None) -> dict:
    """Auto time: what the sky says about the camera clock, from the frames whose result pins the time
    (``best_fit_delta_min``; today only the Moon does). The median shift is added to the offset the solve used and
    rounded to whole minutes; the tolerance covers the spread between those frames plus 2 min. Nothing is
    suggested when no frame pins the time.

    ``sky_below`` counts the solved frames whose own stars were below the horizon at the time used (result
    ``time_hint.code == "sky_below_horizon"``): the clock (or the site) is wrong there. It does not pin a time; the
    panel's Time step shows it so the user sets the offset or uses Auto."""
    import math
    from datetime import timedelta
    from statistics import median

    from ..timeutil import format_offset, parse_offset

    all_results = results
    results, camera = _fit_frames(results, clock_camera)
    pins = sorted((_base(p), float(fr["best_fit_delta_min"])) for p, fr in (results or {}).items()
                  if isinstance(fr, dict) and fr.get("solved") and fr.get("solver") != "stack-copy"
                  and isinstance(fr.get("best_fit_delta_min"), (int, float)))
    out = {"frames": len(pins), "pinned_by": "the Moon", "files": [f for f, _ in pins][:20], "offset": None,
           "delta_min": None, "spread_min": None, "tolerance_min": None}
    out["camera"] = camera
    below = sorted(_base(p) for p, fr in (all_results or {}).items()
                   if isinstance(fr, dict) and fr.get("solved") and isinstance(fr.get("time_hint"), dict)
                   and fr["time_hint"].get("code") == "sky_below_horizon")
    out.update(sky_below=len(below), sky_below_files=below[:20])
    try:
        base = parse_offset(offset if offset not in (None, "") else None)
    except ValueError:
        return out
    # 0.8.0 owner "for a set of the same date and location, express one time correction for all photos": when a
    # bright planet pins the clock too, the folder clock (session.folder_clock: planets and the Moon, outliers
    # rejected, weighted by each fit's uncertainty) is the suggestion; a Moon-only folder keeps the median below.
    from ..session import folder_clock

    fc = folder_clock([fr for fr in (results or {}).values() if isinstance(fr, dict)])
    if fc or pins:
        # 0.12.19: a fit from a photo whose zone was this PC's guess measures the zone difference too (the -9h41m of
        # 2026-12-18 was mostly the PC's -07:00 standing in for a European zone): Auto shows it, Use is refused
        used = set(fc.get("files") or []) if fc else {f for f, _ in pins}
        out["zone_guess"] = any(fr.get("zone_guess") for p, fr in results.items()
                                if isinstance(fr, dict) and (_base(p) in used or _base(fr.get("file") or "") in used))
    if fc and any(b != "Moon" for b in fc.get("sources") or {}):
        names = [("the Moon" if b == "Moon" else b) for b in fc["sources"]]
        out.update(frames=fc["n"], pinned_by=" and ".join(names), files=fc["files"], delta_min=round(fc["delta_min"], 1),
                   spread_min=round(fc["uncertainty_min"], 1), text=fc["text"], rejected=fc.get("rejected") or [],
                   offset=format_offset(base + timedelta(minutes=round(fc["delta_min"]))),
                   tolerance_min=int(math.ceil(fc["uncertainty_min"] + 2)))
        return out
    if not pins:
        return out
    ds = [d for _, d in pins]
    med = median(ds)
    spread = max(abs(d - med) for d in ds)
    out.update(delta_min=round(med, 1), spread_min=round(spread, 1),
               offset=format_offset(base + timedelta(minutes=round(med))), tolerance_min=int(math.ceil(spread + 2)))
    return out


def _offset_key(offset) -> str:
    """An offset in one spelling ("+00m" for none), to tell whether the clock changed since a warning."""
    from ..timeutil import format_offset, parse_offset

    try:
        return format_offset(parse_offset(offset if offset not in (None, "") else None))
    except ValueError:
        return str(offset)


def labeled_copies(d: dict) -> dict | None:
    """The labeled-copies settings of a folder / album setup; an older ``astro-id.json`` has them as ``overlay``."""
    v = d.get("labeled_copies")
    if not isinstance(v, dict):
        v = d.get("overlay")
    return {k: bool(v.get(k)) for k in COPY_KEYS if k in v} if isinstance(v, dict) else None


def skip_choice(v) -> dict | None:
    """The owner's per-photo solve choices for a folder (0.4.0): ``{"skip": [file names], "solve": [file names]}``
    ("skip" = never plate solve it; "solve" = solve it although it looks like a daytime photo)."""
    if not isinstance(v, dict):
        return None
    out = {}
    for k in ("skip", "solve"):
        names = v.get(k)
        if isinstance(names, list):
            out[k] = sorted({n for n in names if isinstance(n, str) and n and "/" not in n and "\\" not in n
                             and len(n) <= 255})[:5000]
    return out


def sky_view(v) -> dict | None:
    """A saved sky-label view (never ``visible``: labels always start hidden), keys and types checked."""
    if not isinstance(v, dict):
        return None
    out: dict = {}
    g = v.get("groups")
    if isinstance(g, dict):
        out["groups"] = {str(k)[:40]: x for k, x in list(g.items())[:20] if isinstance(x, bool)}
    if "score" in v and (v["score"] is None or (isinstance(v["score"], (int, float))
                                                and not isinstance(v["score"], bool))):
        out["score"] = v["score"]
    m = v.get("metrics")
    if isinstance(m, dict):
        out["metrics"] = {str(k)[:40]: x for k, x in list(m.items())[:10]
                          if isinstance(x, (int, float)) and not isinstance(x, bool)}
    for k in ("show_scores", "show_members"):
        if isinstance(v.get(k), bool):
            out[k] = v[k]
    sm = v.get("star_mag")
    if isinstance(sm, (int, float)) and not isinstance(sm, bool) and -2 <= sm <= 6.5:
        out["star_mag"] = sm
    o = v.get("order")   # label priority, first wins (export.label_order checks the ids against the payload)
    if isinstance(o, list):
        out["order"] = list(dict.fromkeys(str(k)[:40] for k in o[:20] if isinstance(k, str) and k))
    return out


def plain_error(exc: BaseException) -> str:
    """A program error in plain words for the page (bug hunt 2, R2-14): never a Python class name or a raw
    library message. ValueError and FacetError keep their own (already plain) text."""
    name = type(exc).__name__
    if name.startswith("LibRaw"):
        return "This RAW file cannot be read: its camera format is not supported."
    if isinstance(exc, PermissionError):
        return "astro-id is not allowed to read this folder or file (access denied)."
    if isinstance(exc, FileNotFoundError):
        return "This folder or file is not there any more (moved or deleted?)."
    if isinstance(exc, (ValueError, FacetError)):
        return str(exc)
    return f"Something went wrong ({name}): {exc}" if str(exc) else f"Something went wrong ({name})."


def review_rows(paths: list[str], results: dict) -> list[dict]:
    """The panel's results review: per photo solved?, grade, and the objects found (name, confidence, group),
    best first. Compact: no geometry."""
    from ..core.annotations import LEVEL_GROUP
    from .sync import normalize_tag

    rows = []
    for p in paths:
        fr = results.get(p) or {}
        # "items": how many sky-label items of this photo carry the name. Facet can only index a name that has one
        # (and accepts it as a tag-like word), so the panel counts searchable names from this, not from the objects.
        labels: dict[str, int] = {}
        for it in (fr.get("annotations") or {}).get("items") or []:
            if isinstance(it, dict) and isinstance(it.get("label"), str) and normalize_tag(it["label"]):
                labels[it["label"]] = labels.get(it["label"], 0) + 1
        objs = [{"name": o.get("name") or o.get("tag"), "confidence": o.get("confidence"),
                 "group": LEVEL_GROUP.get(o.get("level")), "tag": o.get("taggable", True) is not False,
                 "items": labels.get(o.get("name") or o.get("tag"), 0)}
                for o in fr.get("objects") or [] if isinstance(o, dict)]
        objs.sort(key=lambda o: (-(o["confidence"] or 0), str(o["name"])))
        status = "stack-copy" if fr.get("solver") == "stack-copy" else ("solved" if fr.get("solved") else "failed")
        rows.append({"path": p, "status": status, "grade": fr.get("grade"), "error": fr.get("error"),
                     "objects": objs})
    return rows


def _confidence(v) -> int | None:
    """A tag cut (0-100) from a page or a config file, or None when absent or not a number."""
    if isinstance(v, bool) or v in (None, ""):
        return None
    try:
        return max(0, min(100, int(float(v))))
    except (TypeError, ValueError):
        return None


def _cut(v) -> int:
    """The step 4 cut (``min_confidence``) from a page, a job file or a config: ``_confidence``, else the default.
    0 stays 0 (the old ``int(v or 65)`` read a 0 as 65)."""
    c = _confidence(v)
    return DEFAULT_MIN_CONFIDENCE if c is None else c


LOOPBACK = {"127.0.0.1", "localhost", "[::1]"}
ADDON_ID = "astro-id"
BRIDGE_MARKER = "<!--ASTRO_BRIDGE-->"
I18N_MARKER = "<!--ASTRO_I18N-->"     # i18n.js and the language bundles (static/i18n/*.json)
MAX_SCOPE_PHOTOS = 2000
MAX_SELECTION = 500
MAX_QUERY = 2048
MAX_PICK_DIRS = 2000                  # api/pick lists at most this many sub folders of one folder
# Gallery keys the sidecar overrides: it wants every frame of every set, in its own order and page size.
SCOPE_DROP = {"page", "per_page", "sort", "dir", "nonce"} | set(ALL_FRAMES)
RUN_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
PREFIX_RE = re.compile(r"^/addons/[a-z0-9][a-z0-9_-]{0,63}$")

STANDALONE_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                  "img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'")
# Mirrors the policy Facet's proxy sets (spec §8); the proxy drops ours and sets its own, this covers a direct load.
ADDON_CSP = ("sandbox allow-scripts; default-src 'none'; script-src 'self' 'unsafe-inline'; "
             "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; base-uri 'none'; "
             "form-action 'none'")


def i18n_bundles(folder: Path | None = None) -> dict:
    """Every language bundle in ``static/i18n`` (``<code>.json``, a two-letter code), as {code: words}. A bundle that
    cannot be read or is not a JSON object is left out (the page then shows English for that language)."""
    out: dict = {}
    for f in sorted((folder or STATIC / "i18n").glob("*.json")):
        if not re.fullmatch(r"[a-z]{2}", f.stem):
            continue
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            log.warning("language bundle %s not used: %s", f.name, e)
            continue
        if isinstance(doc, dict):
            out[f.stem] = doc
    return out


def i18n_script() -> str:
    """i18n.js and the bundles, as one inline script. ``<`` is written as ``\\u003c`` so no bundle text can end
    the script element (same JSON, same strings)."""
    js = (STATIC / "i18n.js").read_text(encoding="utf-8")
    data = json.dumps(i18n_bundles(), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return "<script>\n" + js + "\nwindow.ASTRO_I18N_BUNDLES = " + data + ";\n</script>"


def page_html(local: bool = False) -> bytes:
    """The page with the bridge script, i18n.js and the language bundles inlined (no second request, so nothing
    depends on whether ``script-src 'self'`` or a fetch resolves inside an opaque-origin sandbox; neither mode has a
    static file route). ``local`` (``--source local``): the body carries its mode from the first byte, so the
    standalone page never paints Facet's layout before api/state answers."""
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    bridge = (STATIC / "bridge.js").read_text(encoding="utf-8")
    if local:
        html = html.replace("<body>", '<body class="local">', 1)
    html = html.replace(BRIDGE_MARKER, "<script>\n" + bridge + "\n</script>", 1)
    return html.replace(I18N_MARKER, i18n_script(), 1).encode("utf-8")


def health_ack(secret: str, challenge: str) -> str:
    return hmac.new(secret.encode("utf-8"), challenge.encode("utf-8"), sha256).hexdigest()


def safe_rel_path(raw_path: str) -> str | None:
    """The request path decoded once, or None when it must be refused: ``..``/``.`` segments, a backslash, NUL,
    an empty segment (``//``) anywhere but a trailing slash, or a path that does not start with ``/``."""
    try:
        p = unquote(raw_path, errors="strict")
    except UnicodeDecodeError:
        return None
    if not p.startswith("/") or "\\" in p or "\x00" in p:
        return None
    segs = p[1:].split("/")
    if any(s in ("..", ".") for s in segs) or any(s == "" for s in segs[:-1]):
        return None
    return p


class StopSolve(BaseException):
    """Raised from the standalone solve's ``emit`` when the user asked to stop (a BaseException, so the engine's own
    ``except Exception`` handlers do not swallow it)."""


def sky_summary(payload, cut: int | None = DEFAULT_MIN_CONFIDENCE, tags: list[str] | None = None) -> dict | None:
    """One photo's saved sky labels in a line: ``found`` items, ``names`` at or above ``cut`` (the step 4
    ``min_confidence``; ``DEFAULT_MIN_CONFIDENCE`` when unset), ``cut`` itself, ``scores`` (each counted kind's item
    scores, so the page recounts at the step 4 slider without a round trip) and the legend; with ``tags`` (what is
    saved on the photo) also ``tags``, its object tags, and ``status``, its status tags, so every line of the page
    counts the same thing (finding N01). No grade: the quality (cull) grade belongs to Culling, the solve check to
    Debug notes (owner 2026-12-17). None without a payload."""
    if not isinstance(payload, dict):
        return None
    items = [it for it in payload.get("items") or [] if isinstance(it, dict)]
    cut = DEFAULT_MIN_CONFIDENCE if cut is None else cut
    out = {"found": len(items), "names": sum(1 for it in items if (it.get("score") or 0) >= cut),
           "cut": cut, "legend": payload.get("legend")}
    # 0.8.2 owner "0 object tags · 14 found means nothing; columns for stars, constellations, moon/planets":
    # names at or above the cut by kind (asterisms count with constellations, Messier/NGC/IC as deep-sky)
    kinds = {"star": "stars", "constellation": "constellations", "asterism": "constellations",
             "planet": "planets", "catalog": "deep_sky"}
    by = {"stars": 0, "constellations": 0, "planets": 0, "deep_sky": 0}
    scores: dict[str, list[int]] = {k: [] for k in by}
    for it in items:
        k = kinds.get(it.get("group"))
        if not k:
            continue
        sc = it.get("score") or 0
        scores[k].append(int(sc) if isinstance(sc, (int, float)) and not isinstance(sc, bool) else 0)
        if sc >= cut:
            by[k] += 1
    out["by_kind"] = by
    out["scores"] = scores
    if tags is not None:
        from .sync import STATUS_TAGS

        out["tags"] = sum(1 for t in tags if t not in STATUS_TAGS)
        out["status"] = sum(1 for t in tags if t in STATUS_TAGS)
    return out


class Job:
    """The one solve run of this server (a new solve replaces a finished one)."""

    def __init__(self):
        self.events: list[dict] = []
        self.running = False
        self.done: dict | None = None
        self.reports: list[dict] = []
        self.results: dict = {}           # facet path -> frame result
        self.error: str | None = None
        self.saved = False                 # "Save to Facet" ran for these results
        self.saved_paths: set[str] = set() # the photos it wrote (culling's review tag goes only on these)
        self.min_confidence = DEFAULT_MIN_CONFIDENCE
        self.stop = False                  # standalone: Stop was asked for (the run ends after the current photo)
        self.paths: list[str] = []         # the photos of this run, in order (a page reloaded mid-solve rejoins it)
        self.label = ""                    # what was loaded when it started (named when another load is refused)
        self.lock = threading.Lock()

    def emit(self, ev: dict) -> None:
        with self.lock:
            self.events.append(ev)

    def snapshot(self, after: int) -> dict:
        with self.lock:
            return {"running": self.running, "events": self.events[after:], "next": len(self.events),
                    "done": self.done, "reports": self.reports, "error": self.error, "saved": self.saved,
                    "paths": self.paths, "label": self.label, "stopping": self.stop}


class App:
    def __init__(self, client: FacetClient, ledger: Ledger, ctx: SyncContext, path_map, addon_id: str | None = None):
        self.client, self.ledger, self.ctx, self.path_map = client, ledger, ctx, path_map
        self.source = client                # the photo source (sources/base.py); ``client`` kept for the old code
        # a source that grants folders (LocalSource): the local routes (LOCAL_ROUTES) are on only for it
        self.grants = callable(getattr(client, "allow_root", None))
        self.addon_id = addon_id
        # standalone: the newest load the page asked for (its ``seq``); an older one that finishes later must not replace it
        self._load_lock = threading.Lock()
        self._last_load_seq = 0
        self.mount: str | None = None       # X-Forwarded-Prefix from Facet's proxy (informational)
        self.notes: list[str] = []          # start-up notes shown in the page (credential mode etc.)
        self.job = Job()
        # standalone F5 memory (owner 2026-12-05: the address is just the port, so it is not in the URL): where the
        # page was (its folder and open photo, an opaque "#folder=..&photo=.." string), kept in ``at_file`` beside
        # the ledger so a page refreshed after a restart finds it. Set by ``api/local/at``; shown in ``state.at``.
        self.at_file: Path | None = None
        self.runs_dir: Path | None = None   # standalone: the last run of each folder (R2-07), beside the ledger
        self.holder: dict | None = None     # standalone: {tab, seen} of the tab holding astro-id (R2-02)
        self._tab_lock = threading.Lock()
        self.at = ""
        self.photos: dict[str, dict] = {}   # last listing, by Facet path
        self.loaded: dict | None = None     # what that listing is (loaded_meta), for a panel opened later
        self.export_job: dict = {}          # the last Export run (progress for the panel)
        self._export_lock = threading.Lock()  # one export at a time: the check and the start are one step
        self.update = SelfUpdate(False)     # add-on worker mode replaces it (finish_addon)
        self.restarting = False             # set once api/restart accepted: no new solve / export starts
        self.writing: str | None = None     # "save" / "undo" while one writes to Facet (one writer at a time)

    # ------------------------------------------------------------ helpers ---
    def local(self, path: str) -> str:
        return to_local(path, self.path_map)

    def folder_config(self, path: str) -> dict:
        try:
            c = cfgmod.find_config(Path(self.local(path)).parent)
            d = cfgmod.load_config(c)
        except OSError:
            c, d = None, {}
        # B-P25: where the next save goes, and the file read now when it is another one (an older astro-id.json,
        # or in add-on mode a file beside the photos), so the panel never names a file the first save moves on
        tgt = cfgmod.target_file(Path(self.local(path)).parent)
        try:
            other = c is not None and os.path.normcase(str(c.resolve())) != os.path.normcase(str(tgt.resolve()))
        except (OSError, ValueError):
            other = c is not None and c.name != tgt.name
        return {"file": str(c).replace("\\", "/") if c else None, "target": str(tgt).replace("\\", "/"),
                "read_from": str(c).replace("\\", "/") if other else None, "clock_offset": d.get("clock_offset"),
                # 0.13.0: the folder info file (astro-id.toml): its notes, the [photos] entries, and why it cannot be
                # read (a hand edit with a typo; saving is refused until it is fixed)
                "notes": d.get("notes") if isinstance(d.get("notes"), str) else None,
                "photos": d.get("photos") if isinstance(d.get("photos"), dict) else {},
                "problem": cfgmod.config_problem(c),
                "clock_camera": cfgmod.clock_camera_of(d),
                "time_tolerance_min": d.get("time_tolerance_min"), "timezone": d.get("timezone"),
                "solve_source": d.get("solve_source"), "solve_mode": d.get("solve_mode"), "site": d.get("site"),
                "cull": d.get("cull"),
                # 0.15.1 (B-P23): the site's position goes with the labels to Facet only when the folder says so
                "share_site": d.get("share_site") is True,
                "labeled_copies": labeled_copies(d), "sky_labels": sky_view(d.get("sky_labels")),
                "min_confidence": _confidence(d.get("min_confidence")), "export": export_options(d.get("export")),
                "clock_warning": d.get("clock_warning") if isinstance(d.get("clock_warning"), dict) else None,
                "skip": skip_choice(d.get("skip"))}

    @staticmethod
    def _time_fix(p: dict) -> dict:
        """``date_taken_camera`` and ``time_correction`` for a photo Facet corrected; nothing for an older Facet or a
        photo whose date is the camera's (the row is then exactly as before 0.13.1)."""
        fix = facet_correction(p)
        if fix is None or not (fix["camera"] or fix["correction"]):
            return {}
        return {**({"date_taken_camera": p["date_taken_camera"]} if fix["camera"] else {}),
                **({"time_correction": fix["correction"]} if fix["correction"] else {})}

    def photo_row(self, p: dict, fcfg: dict) -> dict:
        src = gps_source(p)
        site = fcfg.get("site") if isinstance(fcfg.get("site"), dict) else None
        if self.grants and src != "none":
            # a local row's position (0.13.0, photoinfo.list_site): the photo's own file or [photos] site ("note"), its
            # XMP GPS ("xmp"), its EXIF GPS ("photo", 0.12.19), else the folder file's site ("folder-config")
            src = SITE_RULE_SOURCE.get(p.get("site_rule")) or ("folder-config" if p.get("gps_manually_set") else "photo")
        led = self.ledger.get(self.ctx.library, p["path"])
        return {"path": p["path"], "filename": p.get("filename") or p["path"].replace("\\", "/").rsplit("/", 1)[-1],
                "date_taken": p.get("date_taken"), "date_manually_set": bool(p.get("date_manually_set")),
                # 0.13.1: a Facet time correction keeps the camera's own time and the correction beside date_taken
                **self._time_fix(p),
                "category": p.get("category"), "gps": [p.get("gps_latitude"), p.get("gps_longitude")],
                "gps_source": src if src != "none" else ("folder-config" if site else "none"),
                "raw_companion": p.get("raw_companion") if "raw_companion" in p else None,
                **({"photo_gps": p["photo_gps"]} if p.get("photo_gps") else {}),
                # 0.13.0: the photo's own info (its astro-id.toml, the folder file's [photos], an XMP sidecar), each
                # value with the rule it comes from, for the viewer's Location, Time and Notes before a solve
                **({"info": info} if (info := self._photo_info(p["path"], fcfg)) else {}),
                **({"camera": p["camera"]} if p.get("camera") else {}),
                **({"exposure_s": p["exposure_s"]} if p.get("exposure_s") else {}),
                **{k: p[k] for k in ("iso", "focal_mm", "f") if p.get(k)},
                # date_taken is the file's edit time, not the camera's: the page must not set a clock by it (#15)
                **({"edit_time": True} if p.get("edit_time") else {}),
                # None when the source has no page for a photo (local folders): the panel hides the link
                "facet_link": self._page_url(p["path"]),
                "ledger": {"status": led["status"], "tags": len(led["tags"]), "annotation": led["annotation_via"]}
                if led else None,
                # a local photo whose sidecar file cannot be used (only then present): the panel marks the row
                **({"sidecar_problem": p["sidecar_problem"]} if p.get("sidecar_problem") else {}),
                # standalone: the sky labels saved beside the photo, in a line (the results table and the viewer)
                **({"sky": self._saved_sky(p["path"], fcfg)} if self.grants else {})}

    def _photo_info(self, path: str, fcfg: dict) -> dict:
        try:
            return photoinfo.summary(Path(self.local(path)), {"photos": fcfg.get("photos") or {}})
        except Exception:     # a nicety: never fail a listing over it
            return {}

    def _saved_sky(self, path: str, fcfg: dict) -> dict | None:
        store = getattr(self._src(), "store", None)
        if store is None:
            return None
        try:
            rows = store.annotations(path)
        except Exception:      # a summary is a nicety: never fail a listing over it
            return None
        mine = next((r.get("payload") for r in rows if r.get("source") == ANNOTATION_SOURCE), None)
        return sky_summary(mine, fcfg.get("min_confidence"), store.tags(path))

    def _page_url(self, path: str) -> str | None:
        fn = getattr(self.client, "photo_page_url", None)
        try:
            link = fn(path) if callable(fn) else None
        except Exception:     # a link is a nicety: never fail a listing over it
            return None
        return link if isinstance(link, str) and link else None

    def source_info(self) -> dict:
        """``state.source``: what the photos come from ({kind, name, features}; a local source adds its granted
        folders as ``roots``). The panel gates its controls on ``features`` (subtask 5)."""
        try:
            feats = self.client.features()
        except Exception:
            feats = {}
        out: dict = {"kind": getattr(self.client, "kind", "facet"), "name": getattr(self.client, "name", "Facet"),
                     "features": feats}
        if self.grants:
            out["roots"] = self._src().root_keys()
            start = getattr(self._src(), "start_folder", None)
            if start:
                out["start"] = start
        return out

    def _can_write(self) -> bool:
        """The source's ``can_write`` (protocol core); an older client without it: ``can_login``."""
        if hasattr(self.client, "can_write"):
            return bool(self.client.can_write)
        return bool(getattr(self.client, "can_login", False))

    def _src(self) -> Any:
        """The source, untyped: the local-only methods (allow_root, album edits, recents) are not in the protocol."""
        return self.client

    def listing(self, photos: list[dict], **extra) -> dict:
        self.photos = {p["path"]: p for p in photos}
        cfgs: dict = {}
        rows = []
        for p in photos:
            folder = p["path"].replace("\\", "/").rsplit("/", 1)[0]
            if folder not in cfgs:
                cfgs[folder] = self.folder_config(p["path"])
            rows.append(self.photo_row(p, cfgs[folder]))
        return {"photos": rows, "folders": cfgs, "raw_companion_field": any("raw_companion" in p for p in photos),
                **extra}

    def session_opts(self, body: dict, paths: list[str]):
        from ..session import SessionOptions

        hints = {}
        for fp in paths:
            ph = self.photos.get(fp) or self.client.photo(fp) or {"path": fp}
            self.photos[fp] = ph
            # 0.13.0: standalone sends no hints; the engine reads the photo's own GPS, its XMP and its files itself
            # (config.resolve), so a local row's position (the folder site or the photo GPS) never outranks them
            if not self.grants:
                hints[self.local(fp)] = facet_hints(ph)
        tol = body.get("tolerance_min")
        copies = labeled_copies(body)       # also reads an older caller's "overlay"
        if copies is None:                  # older callers: no_overlay / overlay_lines / overlay_scores; default off
            copies = {"on": body.get("no_overlay") is False, "lines": body.get("overlay_lines", True) is not False,
                      "scores": bool(body.get("overlay_scores"))}
        opts = SessionOptions(offset=(body.get("offset") if body.get("offset") not in (None, "") else None),
                              tolerance_min=float(tol) if tol not in (None, "") else None,
                              source=body.get("source") or None, tz=str(body.get("tz") or "").strip() or None,
                              solve_mode=body.get("solve_mode") or None,
                              site=body.get("site") or None, min_confidence=_cut(body.get("min_confidence")),
                              hints=hints, cull=body.get("cull") or None, overlay_dir=body.get("overlay_dir") or None,
                              no_overlay=not copies.get("on"), include_results=False,
                              overlay_scores=bool(copies.get("scores")),
                              overlay_lines=copies.get("lines", True) is not False,
                              # standalone: nothing is written beside the photos by a solve but its own sidecars
                              # (no report folder until an export, finding W01)
                              no_report=bool(self.grants))
        opts.validate()
        return opts

    # ----------------------------------------------------------- handlers ---
    def state(self, _q, _b):
        self.ctx.refresh()
        r = self.update.readiness()
        return {"facet": self.client.url, "source": self.source_info(),
                "version": self.ctx.version, "annotations": self.ctx.mode,
                "warnings": self.ctx.warnings + self.notes, "can_write": self._can_write(),
                "ledger": str(self.ledger.path), "default_rule": DEFAULT_RULE, "review_tag": TAG_REVIEW,
                "addon": self.addon_id, "mount": self.mount, "tags_via": self.ctx.tags_via,
                # 'searchable': names become Facet detections (model D); 'tags': names become tags (older Facet)
                "names_as": "searchable" if self.ctx.model_d else "tags",
                "transport": getattr(self.client, "mode", "api"), "last_site": self.last_site(),
                "sky_vocab": self.sky_vocab(), "page_version": PAGE_VERSION,
                # astro-id's own version for the header badge (the "version" key above is Facet's)
                "build": build_badge(),
                # minimums (requirements.py): {ok, problems} for the panel's one calm line
                "requirements": requirements_block(self.client),
                # the set this add-on holds (B-P9): a panel opened now starts with "Loaded: <label> · N photos"
                "loaded": self.loaded_summary(),
                # standalone: where the page was (api/local/at), for F5 after a restart; never in the address
                "at": self.at if self.grants else None,
                # self-update (keeper.py): the panel restarts an add-on whose code on disk changed
                # code_changed = new code on disk that started and answered in a probe (B-P10); pending = new code
                # still settling or being tried; update_failed = {reason, at}: the code on disk did not start, so
                # this process keeps serving the previous version
                "update": {"supported": self.update.supported, "boot": self.update.boot,
                           "code_changed": r["ready"], "pending": r["pending"], "update_failed": r["failed"],
                           "fallback": False, "stamp": self.update.stamp,
                           "busy": self.busy(), "restarting": self.restarting,
                           "unsaved": bool(self.job.results) and not self.job.saved,
                           "disk_page_version": disk_page_version() if self.update.supported else None}}

    def busy(self) -> str | None:
        """What a restart (or an undo) must wait for: a solve, an export, or a save / undo in progress."""
        if self.job.running:
            return "solve"
        if self.export_job.get("running"):
            return "export"
        return self.writing

    def _start_write(self, what: str) -> None:
        """Claim the one Facet writer slot (save / undo), or ValueError naming what runs."""
        with self._export_lock:
            if self.restarting:
                raise ValueError(UPDATING)
            if self.writing:
                raise ValueError(BUSY_WORDS[self.writing])
            self.writing = what

    # ------------------------------------------------------------ self-update ---
    def restart(self, _q, b):
        """``POST api/restart``: restart this add-on on the code now on disk (keeper.py), keeping the session
        (loaded photos, the last solve's results whether saved or not, the last export) through the handoff file.
        Refused while a solve or export runs (``busy``); the panel asks again when it ends."""
        with self._export_lock:
            r = self.update.readiness()
            d = restart_decision(self.update.supported, r["ready"], self.busy(), bool(b.get("force")),
                                 pending=r["pending"], failed=r["failed"])
            if not d["restart"]:
                return d
            try:
                self.save_handoff()
            except (OSError, TypeError, ValueError) as exc:
                if self.job.results and not self.job.saved:
                    log.warning("self-update: results not kept (%s); waiting for Save to Facet", exc)
                    return {"restart": False, "reason": "unsaved"}
                log.warning("self-update: session not kept (%s)", exc)
            self.restarting = True
        log.info("self-update: restarting on the code now on disk")
        t = threading.Timer(0.3, self.update.exit)   # after this answer has gone out
        t.daemon = True
        t.start()
        return {"restart": True, "boot": self.update.boot}

    def save_handoff(self) -> None:
        """Write the session to the handoff file (atomic). Raises when it cannot be written as plain JSON."""
        path = self.update.handoff
        if path is None:
            return
        job = self.job
        with job.lock:
            doc = {"page_version": PAGE_VERSION, "photos": self.photos, "loaded": self.loaded, "mount": self.mount,
                   "job": {"events": job.events, "done": job.done, "reports": job.reports, "results": job.results,
                           "error": job.error, "saved": job.saved, "saved_paths": sorted(job.saved_paths),
                           "min_confidence": job.min_confidence},
                   "export_job": self.export_job if not self.export_job.get("running") else {}}
            text = json.dumps(doc, default=_plain)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)

    def load_handoff(self) -> bool:
        """Take over the session the previous worker left (then delete the file). True when one was restored."""
        path = self.update.handoff
        if path is None or not path.is_file():
            return False
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            j = doc.get("job") or {}
            job = Job()
            job.events = list(j.get("events") or [])
            job.done = j.get("done")
            job.reports = list(j.get("reports") or [])
            job.results = dict(j.get("results") or {})
            job.error = j.get("error")
            job.saved = bool(j.get("saved"))
            job.saved_paths = set(j.get("saved_paths") or [])
            job.min_confidence = _cut(j.get("min_confidence"))
            self.job = job
            self.photos = dict(doc.get("photos") or {})
            ld = doc.get("loaded")
            self.loaded = ld if isinstance(ld, dict) and isinstance(ld.get("key"), str) and self.photos else None
            self.export_job = dict(doc.get("export_job") or {})
            if doc.get("mount"):
                self.mount = doc["mount"]
            return True
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            log.warning("self-update: could not restore the session: %s", exc)
            self.notes.append("Astro updated itself but could not bring back the last session (loaded photos, "
                              "unsaved results): load the photos again and solve again.")
            return False
        finally:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    @staticmethod
    def sky_vocab() -> dict:
        """The sky-label vocabulary (groups, metrics, score) the panel names in Export before any photo is open."""
        from ..core.annotations import GROUPS, METRICS, SCORE

        return {"groups": GROUPS, "metrics": METRICS, "score": SCORE}

    def albums(self, _q, _b):
        try:
            rows = self.client.albums()
            # A smart album is a saved filter the gallery applies client-side: Facet's album_id scope (and set_gps by
            # album) only sees fixed members, so a smart album would always load 0 photos. Listed as a count only.
            fixed = [a for a in rows if not a.get("is_smart")]
            return {"albums": [{"id": a.get("id"), "name": a.get("name"), "count": a.get("photo_count")} for a in fixed],
                    "smart_skipped": len(rows) - len(fixed)}
        except FacetError as exc:
            return {"albums": [], "error": str(exc)}

    def list_photos(self, _q, b):
        photos = self.client.list_photos(path_prefix=b.get("path_prefix") or None, category=b.get("category") or None,
                                         tag=b.get("tag") or None, album_id=b.get("album_id") or None,
                                         limit=int(b.get("limit") or MAX_SCOPE_PHOTOS))
        extra = {}
        if b.get("album_id") not in (None, ""):
            extra["album_config"] = self.album_config(b["album_id"])
        out = self.listing(photos, scope={"kind": "manual"}, **extra)
        self.loaded = loaded_meta(b, "photos")
        self._folder_extras(b.get("path_prefix"), out)
        if self.grants:
            self._remember(b, len(photos))
            lr = self._last_run([ph.get("path") for ph in out.get("photos") or []])
            if lr:
                out["last_run"] = lr
        return out

    def _run_file(self, paths) -> Path | None:
        """Standalone: where the last run of the folder holding ``paths`` is kept (beside the ledger, never in the
        photo folder: W01)."""
        import hashlib

        if self.runs_dir is None or not paths:
            return None
        folder = Path(str(paths[0])).parent.as_posix()
        return self.runs_dir / (hashlib.sha1(folder.encode("utf-8")).hexdigest()[:20] + ".json")

    def _failed_last(self, folder: str) -> set[str]:
        """Standalone (B-L2, 0.12.12): the photos of ``folder`` (a resolved key) whose latest solve failed, from the
        run in memory when it holds that folder, else the folder's kept run. Step 3 shows them "not solved", so the
        recents and subfolder counts leave them out even when an earlier solve's labels are still beside them (a
        failed photo is never written, so its sidecar keeps them)."""
        key = Path(str(folder)).as_posix()

        def failed(results) -> set[str]:
            return {p for p, r in results.items() if isinstance(p, str) and Path(p).parent.as_posix() == key
                    and not (r or {}).get("solved")}

        with self.job.lock:
            now = dict(self.job.results or {})     # this server's run (a run of the photos left holds only those)
        f = self._run_file([key + "/-"])
        try:
            doc = json.loads(f.read_text(encoding="utf-8")) if f is not None and f.is_file() else None
        except (OSError, ValueError):
            doc = None
        kept = doc.get("results") if isinstance(doc, dict) else None
        kept = kept if isinstance(kept, dict) else {}
        return {p for p in failed(kept) if p not in now} | failed(now)

    def _keep_run(self, job: Job, paths: list[str], offset=...) -> bool:
        """Standalone (bug hunt 2, R2-07, R2-15): keep the finished or stopped run of this folder (its done summary,
        the row words and the results Apply tag needs), so a reload or a restart shows the same culling and rows."""
        f = self._run_file(paths)
        if f is None or not job.done:
            return False
        od = self._merge_earlier_run(job, paths, f)
        merged = od is not None
        if merged and offset is not ...:
            # 0.12.15 Solve again (one photo): a photo that pins no time keeps the folder's earlier sky fit. Not a fit
            # over the joined results: their best_fit_delta_min is relative to the offset each photo was solved with,
            # so adding today's offset to them doubled it (gui-tester round 2: -9h41m became -19h22m)
            mine = job.done.get("time_fit") or {}
            old = od.get("time_fit") if isinstance(od.get("time_fit"), dict) else None
            if old and not mine.get("frames"):
                with job.lock:
                    job.done["time_fit"] = {**old, "sky_below": max(old.get("sky_below") or 0, mine.get("sky_below") or 0)}
        with job.lock:
            doc = {"paths": list(paths), "done": job.done, "results": job.results, "min_confidence": job.min_confidence,
                   "rows": [e for e in job.events if e.get("event") == "row"]}
            text = json.dumps(doc, default=_plain)
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f.name + ".tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, f)
        except OSError:
            log.warning("could not keep the last run in %s", f)
        return merged

    def _merge_earlier_run(self, job: Job, paths: list[str], f: Path) -> dict | None:
        """A run of only the photos left (after a Stop, R2-05) adds to the folder's earlier run instead of replacing
        it: the earlier photos keep their rows, culling and results (and Apply tag sees them as saved), and the Done
        counts cover the whole folder (review finding 2)."""
        from ..sources.localstore import sidecar_path

        try:
            old = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
        except (OSError, ValueError):
            old = None
        if not isinstance(old, dict) or not isinstance(old.get("done"), dict):
            return None
        now = set(paths)
        prev = {p: r for p, r in (old.get("results") or {}).items()
                if p not in now and (not (r or {}).get("solved") or sidecar_path(Path(self.local(p))).is_file())}
        if not any((r or {}).get("solved") for r in prev.values()):
            return None
        od = old["done"]
        with job.lock:
            job.results = {**prev, **job.results}
            job.saved_paths |= {p for p, r in prev.items() if (r or {}).get("solved")}
            job.saved = bool(job.saved_paths)
            # appended, never put first (0.13.3): the page reads events from its own index (api/job?after=N); rows
            # put in front moved that index, so its last read gave this run's events again (and older rows)
            job.events = job.events + [e for e in old.get("rows") or [] if (e.get("row") or {}).get("path") in prev]
            d = job.done
            cull = d.setdefault("cull", {})
            cull["frames"] = {**{p: v for p, v in ((od.get("cull") or {}).get("frames") or {}).items() if p in prev},
                              **(cull.get("frames") or {})}
            for k in ("quality", "solved_by_path"):
                d[k] = {**{p: v for p, v in (od.get(k) or {}).items() if p in prev}, **(d.get(k) or {})}
            d["review"] = [r for r in od.get("review") or [] if r.get("path") in prev] + list(d.get("review") or [])
            res = job.results.values()
            d["total"] = len(job.results)
            d["solved"] = sum(1 for r in res if r.get("solved") and r.get("solver") != "stack-copy")
            d["stack_copies"] = sum(1 for r in res if r.get("solver") == "stack-copy")
            d["failed"] = sum(1 for r in res if not r.get("solved"))
        return od

    def _last_run(self, photo_paths: list) -> dict | None:
        """Standalone: the last run of the folder just loaded, as far as its photos still have their label files
        (an Undo or a deleted photo drops them): ``{done, rows}``. The server's job is set to it, so Apply tag and
        Export work after a reload or a restart (R2-07); None when there is none or a solve runs."""
        from ..sources.localstore import sidecar_path

        mine = {p for p in photo_paths if isinstance(p, str)}
        if not mine or self.job.running:
            return None
        job = self.job
        if not (job.done and set(job.results) & mine):
            f = self._run_file(sorted(mine))
            try:
                doc = json.loads(f.read_text(encoding="utf-8")) if f is not None and f.is_file() else None
            except (OSError, ValueError):
                doc = None
            if not isinstance(doc, dict) or not isinstance(doc.get("done"), dict):
                return None
            job = Job()
            job.done, job.paths = doc["done"], list(doc.get("paths") or [])
            job.results = dict(doc.get("results") or {})
            job.events = list(doc.get("rows") or [])
            job.min_confidence = _cut(doc.get("min_confidence"))
        keep = set()
        for p in mine & set(job.results):
            solved = bool((job.results.get(p) or {}).get("solved"))
            if not solved or sidecar_path(Path(self.local(p))).is_file():
                keep.add(p)
        if not any((job.results.get(p) or {}).get("solved") for p in keep):
            return None      # nothing of the run is saved any more (an Undo): no old run to show (review finding 3)
        job.results = {p: r for p, r in job.results.items() if p in keep}
        job.saved_paths = {p for p in keep if (job.results[p] or {}).get("solved")}
        job.saved = bool(job.saved_paths)
        self.job = job
        done = dict(job.done)
        cull = dict(done.get("cull") or {})
        cull["frames"] = {p: v for p, v in (cull.get("frames") or {}).items() if p in keep}
        done["cull"] = cull
        done["review"] = [r for r in done.get("review") or [] if r.get("path") in keep]
        rows = [e for e in job.events if e.get("event") == "row" and (e.get("row") or {}).get("path") in keep]
        return {"done": done, "rows": rows}

    # Bug hunt 2, R2-02 (owner default 2026-12-05): one tab holds astro-id. The page names its tab (X-Astro-Tab, kept
    # in window.name, so F5 keeps it); a load from another tab while the holder was seen within TAB_LIVE seconds is
    # refused, and a write from a tab that lost the hold changes nothing. Requests without the header are not checked.
    TAB_LIVE = 180.0   # Chrome runs a hidden tab's timers about once a minute
    TAB_WRITES = frozenset({"location", "save_config", "solve", "review_tags", "save", "export", "undo", "stop",
                            "recent_remove", "local_at", "local_sites", "restart", "photo_info"})
    TAB_BUSY = ("astro-id is open in another browser tab, and only one tab can use it at a time. Use that tab, or "
                "close it and press F5 here.")
    TAB_LOST = "astro-id is open in another tab now: use that tab. Nothing was changed here."

    def tab_refusal(self, name: str, b: dict, tab: str | None) -> str | None:
        if not self.grants or not tab:
            return None
        with self._tab_lock:
            return self._tab_refusal(name, b, tab)

    def _tab_refusal(self, name: str, b: dict, tab: str) -> str | None:
        now = time.monotonic()
        h = self.holder
        if h and h["tab"] == tab:
            h["seen"] = now
            return None
        if self.is_load(name, b):
            if h and now - h["seen"] < self.TAB_LIVE:
                return self.TAB_BUSY
            self.holder = {"tab": tab, "seen": now}
            return None
        if name in self.TAB_WRITES and (h is None or now - h["seen"] >= self.TAB_LIVE):
            # a fresh server, or (0.13.3) a holder not seen for TAB_LIVE (a tab that died without closing, so its
            # release never came): the first tab that writes holds it. Before, only a load took a stale hold over,
            # so the tab left open answered 409 to every write until a folder load or a restart (ISSUES).
            self.holder = {"tab": tab, "seen": now}
            return None
        return self.TAB_LOST if name in self.TAB_WRITES else None

    def local_geocode(self, _q, b):
        """``POST api/local/geocode {text}`` (owner 2026-12-06, "type grand palisades"): places with that name, from
        OpenStreetMap; the page lists them and a pick fills the location box. Nothing is saved."""
        from ..site import geocode

        text = b.get("text") if isinstance(b, dict) else None
        if not isinstance(text, str):
            raise ValueError("type a place name first")
        n = b.get("near")
        near = None
        if isinstance(n, list) and len(n) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in n)                 and -90 <= n[0] <= 90 and -180 <= n[1] <= 180:
            near = (float(n[0]), float(n[1]))
        return {"places": geocode(text, near=near)}

    def local_tab(self, _q, b):
        """``POST api/local/tab``: the holding tab's heartbeat (R2-02); answers whether this tab holds astro-id.
        ``{"release": <tab>}`` (sent as the tab closes, 0.3.3): that tab lets go at once, so another tab can load
        without waiting TAB_LIVE."""
        gone = b.get("release") if isinstance(b, dict) else None
        if gone:
            with self._tab_lock:
                if self.holder and self.holder["tab"] == gone:
                    self.holder = None
        return {"ok": True}

    def is_load(self, name: str, b: dict) -> bool:
        """Does this route replace the held photo set (standalone loads: typed or chosen folder, Load again, an album)?"""
        return (name in ("list_photos", "pick_native", "recent_load")
                or (name == "pick_use" and b.get("load") is True)
                or (name == "local_albums" and b.get("action") == "load"))

    def running_words(self) -> str:
        """Standalone: the running solve in words, e.g. "night A is still solving (7 / 12): Stop it or wait"
        (finding S04)."""
        done = sum(1 for e in self.job.events if e.get("event") == "photo")
        return (f"{self.job.label or 'a folder'} is still solving ({done} / {len(self.job.paths) or '?'}): "
                "Stop it (step 3) or wait for it to end")

    def seq_load(self, seq: int, run) -> dict:
        """Run one load numbered ``seq`` by the page. The last click wins on the server too: a load whose number is
        lower than the newest one taken is dropped (``{"stale": true}``), and loads run one at a time, so the held set
        and the number are committed in one locked step and the server always holds what the newest answer shows."""
        with self._load_lock:
            if seq < self._last_load_seq:
                return {"stale": True}
            out = run()
            self._last_load_seq = seq
            return out

    def loaded_summary(self) -> dict | None:
        """``api/state.loaded``: the held set's key, label, album and photo count, or None."""
        if not self.loaded:
            return None
        return {"key": self.loaded["key"], "label": self.loaded["label"], "album": self.loaded.get("album"),
                "count": len(self.photos)}

    def _folder_extras(self, prefix, out: dict) -> None:
        """Standalone: one folder at a time: its subfolders are never loaded, but the page names those with photos or
        their own setup, each one click away (findings H01, H02); an export folder says what it is (j4). Used by a
        load and by api/loaded (F5), so a parent folder keeps its subfolder list after a reload (0.4.0 check)."""
        if not (self.grants and prefix not in (None, "") and callable(getattr(self.client, "subfolders", None))):
            return
        from ..sources.local import is_export_folder

        folder = Path(self._norm_key(str(prefix)))
        if folder.is_dir():
            out["subfolders"] = self._src().subfolders(folder, failed_in=self._failed_last)
            if is_export_folder(folder):
                out["export_folder"] = True

    def loaded_set(self, _q, _b):
        """``GET api/loaded``: the set this add-on holds, as api/photos returned it (rows from the held photos, no
        new Facet query, so a set restored after a restart is the same set), plus ``loaded`` (how to name it and
        load it again). ``{"loaded": None}`` when nothing is held."""
        if not self.loaded:
            return {"loaded": None}
        extra = {}
        album = self.loaded.get("album")
        if album:
            extra["album_config"] = self.album_config(album["id"])
        out = self.listing(list(self.photos.values()), scope={"kind": "restored"}, **extra)
        self._folder_extras((self.loaded.get("body") or {}).get("path_prefix"), out)
        if self.grants:   # 0.12.15 (gui-tester round 3): F5 gets the folder's last run too (step 2 Auto, step 3 Done)
            lr = self._last_run([ph.get("path") for ph in out.get("photos") or []])
            if lr:
                out["last_run"] = lr
        return {**out, "loaded": self.loaded}

    # ------------------------------------------------------ album setup store ---
    @staticmethod
    def _album_key(album_id) -> str:
        if isinstance(album_id, bool) or not str(album_id).isdigit():
            raise ValueError("album_id must be a number")
        return ALBUM_SETUP + str(int(album_id))

    def album_config(self, album_id) -> dict | None:
        """The setup saved for one album, or None: the source's own store when it keeps album setups (local
        folders: ``album_setup``), else the ledger meta table of this Facet library."""
        if callable(getattr(self.client, "album_setup", None)):
            self._album_key(album_id)            # a number, or ValueError
            try:
                d = self._src().album_setup(int(album_id))
            except FacetError:
                return None
            return d if isinstance(d, dict) and d else None
        raw = self.ledger.get_meta(self.ctx.library, self._album_key(album_id))
        try:
            d = json.loads(raw) if raw else None
        except ValueError:
            return None
        return d if isinstance(d, dict) else None

    def save_album_config(self, album_id, setup: dict, drop: tuple = ()) -> bool:
        """Merge ``setup`` into the album's saved setup (None values leave a key as it is; keys in ``drop`` are
        removed); True when it changed."""
        cur = self.album_config(album_id) or {}
        new = {k: v for k, v in {**cur, **{k: v for k, v in setup.items() if v is not None}}.items() if k not in drop}
        if new == cur:
            return False
        if callable(getattr(self.client, "save_album_setup", None)):
            self._src().save_album_setup(int(album_id), new)     # 404 FacetError for an album that is gone
            return True
        self.ledger.set_meta(self.ctx.library, self._album_key(album_id), json.dumps(new, sort_keys=True))
        return True

    def scope(self, q, b):
        out = self._scope(q, b)
        self.loaded = loaded_meta(b, "scope")
        return out

    def _scope(self, _q, b):
        """The step-1 photo set from the Facet scope the sidebar was opened with (bridge ``context.scope``):
        ``import`` -> ``GET /api/photos?scan_run=<run_id>`` (+ the page's category filter); ``view`` -> the
        gallery query; ``selection`` -> those paths (<= 500)."""
        kind = b.get("kind")
        if kind == "import":
            run = str(b.get("run_id") if b.get("run_id") is not None else "")
            if not RUN_ID_RE.match(run):
                raise ValueError("import scope needs a run_id")
            photos = self.client.list_photos(category=b.get("category") or None, extra={"scan_run": run},
                                             limit=MAX_SCOPE_PHOTOS)
            return self.listing(photos, scope={"kind": "import", "run_id": run, "category": b.get("category") or None})
        if kind == "view":
            q = b.get("query")
            if q is None:
                q = ""
            if isinstance(q, dict):
                items = list(q.items())
            elif isinstance(q, str):
                if len(q) > MAX_QUERY:
                    raise ValueError("view query is longer than 2 KB")
                items = parse_qsl(q.lstrip("?"), keep_blank_values=False)
            else:
                raise ValueError("view query must be a string or an object")
            if len(json.dumps(items)) > MAX_QUERY * 2:
                raise ValueError("view query is too long")
            extra: dict = {}
            for k, v in items:
                if not isinstance(k, str) or k in SCOPE_DROP:
                    continue
                if isinstance(v, (list, tuple)):
                    v = [str(x) for x in v if isinstance(x, (str, int, float)) and not isinstance(x, bool)]
                elif isinstance(v, bool) or not isinstance(v, (str, int, float)) or v == "":
                    continue
                if k in extra:      # a repeated key in a query string
                    prev = extra[k] if isinstance(extra[k], list) else [extra[k]]
                    v = prev + (v if isinstance(v, list) else [v])
                extra[k] = v
            photos = self.client.list_photos(extra=extra, limit=MAX_SCOPE_PHOTOS)
            return self.listing(photos, scope={"kind": "view", "keys": sorted(extra)})
        if kind == "selection":
            paths = b.get("paths")
            if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
                raise ValueError("selection scope needs a list of paths")
            if len(paths) > MAX_SELECTION:
                raise ValueError(f"selection is limited to {MAX_SELECTION} photos")
            photos = [ph for ph in (self.client.photo(p) for p in dict.fromkeys(paths)) if ph]
            return self.listing(photos, scope={"kind": "selection", "requested": len(paths)})
        raise ValueError("scope kind must be import, view or selection")

    def thumb(self, q, _b):
        """(bytes, content type) of a photo in the current set, fetched by this backend (``photos.read``)."""
        path = (q.get("path") or [""])[0]
        if path not in self.photos:
            raise KeyError("not in the current photo set")
        size = (q.get("size") or [""])[0]
        top = 1600 if self.grants else 640        # standalone: the viewer shows a photo large
        return self.client.thumbnail(path, int(size) if size.isdigit() and 16 <= int(size) <= top else None)

    # ------------------------------------------------------- location (R-LOC) ---
    def _folders_in_set(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for p in self.photos:
            f = p.replace("\\", "/").rsplit("/", 1)[0]
            out[f] = out.get(f, 0) + 1
        return out

    def last_site(self) -> dict | None:
        raw = self.ledger.get_meta(self.ctx.library, LAST_SITE)
        try:
            site = json.loads(raw) if raw else None
        except ValueError:
            return None
        return site if isinstance(site, dict) and {"lat", "lon"} <= set(site) else None

    def location(self, _q, b):
        """One location for a whole folder or album (PLUGIN_BOUNDARY.md v0.3 R-LOC), never one photo.

        ``{scope: {folder} | {album_id}, text, overwrite?, confirm?, name?}``. Without ``confirm``: parse the text
        (Google Earth / Maps URL, decimal ``lat, lon[, elev]`` or DMS) and count what would change (a dry run of
        ``set_gps``). With ``confirm``: write it, remember it as the last site, and save it as the site of each
        local folder in the scope (``astro-id.toml``) for plate solving."""
        from ..site import parse_location

        scope = b.get("scope") if isinstance(b.get("scope"), dict) else {}
        folder, album = scope.get("folder"), scope.get("album_id")
        if (folder is None) == (album is None):
            raise ValueError("pick one folder or one album; a location is never set photo by photo")
        if b.get("path") is not None or b.get("paths") is not None:
            raise ValueError("a location is set for a folder or an album, not for single photos")
        if b.get("remove"):
            return self._remove_site(folder)
        if folder is not None:
            if not isinstance(folder, str) or folder not in self._folders_in_set():
                raise ValueError("that folder is not in the current photo set")
            kw: dict = {"path_prefix": folder}
            name = folder.rsplit("/", 1)[-1] or folder
            scope_out = {"kind": "folder", "folder": folder, "name": name}
        else:
            if isinstance(album, bool) or not str(album).isdigit():
                raise ValueError("album_id must be a number")
            album = int(album)
            kw = {"album_id": album}
            names = {int(a["id"]): a.get("name") for a in self.client.albums() if a.get("id") is not None}
            if album not in names:
                raise ValueError("no such album")
            name = names[album] or f"album {album}"
            scope_out = {"kind": "album", "album_id": album, "name": name}
        # 0.15.1 (B-P24): the elevation is the one typed (or a Google Earth URL's); never looked up online, else unknown
        lat, lon, elev = parse_location(str(b.get("text") or ""))
        confirm = bool(b.get("confirm"))
        # Standalone: a folder whose photos all keep their own site (the preview's "keep theirs") is left out of the
        # site file below, unless "also replace" is set; the source reports those folders.
        r = self.client.set_location(lat, lon, overwrite=bool(b.get("overwrite")), dry_run=not confirm, **kw)
        own = set(r.get("kept_folders") or []) if confirm and self.grants and not b.get("overwrite") else set()
        out = {"lat": lat, "lon": lon, "elev": elev, "scope": scope_out, "overwrite": bool(b.get("overwrite")),
               "changed": r.get("changed", 0), "skipped": r.get("skipped", 0), "confirmed": confirm}
        out["photos"] = out["changed"] + out["skipped"]
        if confirm:
            site = {"name": str(b.get("name") or name)[:120], "lat": lat, "lon": lon, "elev_m": elev}
            self.ledger.set_meta(self.ctx.library, LAST_SITE, json.dumps(site))
            out["saved"] = self._save_site(kw, site, own)
            if self.grants:                 # standalone: keep the named site in the saved locations list
                self._src().store.save_site(site["name"] or name, lat, lon, elev)
            if album is not None:           # an album spans folders: its own setup keeps the site too
                self.save_album_config(album, {"site": site})
            for p in list(self.photos):     # re-read what changed, so the table shows the new source
                if folder is None or p.replace("\\", "/").rsplit("/", 1)[0] == folder:
                    self.photos[p] = self.client.photo(p) or self.photos[p]
        return out

    def _remove_site(self, folder) -> dict:
        """#21: ``{scope: {folder}, remove: true}``: the folder's saved site removed (standalone only). Facet mode
        refuses: the site there is each photo's GPS in Facet, and Facet's batch GPS call sets a position but has no
        clear (CONTRACT.md); a folder file's site under it would change nothing the solve uses."""
        if not self.grants:
            raise ValueError("in Facet a site is the photos' GPS there; change or clear it in Facet")
        if folder is None:
            raise ValueError("a site is removed for one folder, not for an album")
        if not isinstance(folder, str) or folder not in self._folders_in_set():
            raise ValueError("that folder is not in the current photo set")
        r = self._src().remove_site(folder)
        for p in list(self.photos):         # re-read the folder's photos, so the table shows the new source
            if p.replace("\\", "/").rsplit("/", 1)[0] == folder:
                self.photos[p] = self.client.photo(p) or self.photos[p]
        return {"scope": {"kind": "folder", "folder": folder, "name": folder.rsplit("/", 1)[-1] or folder},
                "removed": r["removed"], "written": r["written"]}

    def _scope_folders(self, kw: dict) -> set[str]:
        if "path_prefix" in kw:
            return {kw["path_prefix"]}
        return {p["path"].replace("\\", "/").rsplit("/", 1)[0]
                for p in self.client.list_photos(album_id=kw["album_id"], limit=MAX_SCOPE_PHOTOS)}

    def _save_site(self, kw: dict, site: dict, keep: set[str] = frozenset()) -> list[str]:
        """Write ``site`` into ``astro-id.toml`` of every local folder of the scope (existing keys kept), except the
        ``keep`` folders (they keep the site they have). Add-on mode writes the folder's data-home entry instead
        (``config.config_target``), seeded from a file beside the photos, which stays as it is."""
        from ..config import Site
        from ..site import merge_config

        written = []
        for ff in sorted(self._scope_folders(kw) - set(keep)):
            local = Path(self.local(ff + "/x")).parent
            if not local.is_dir():
                continue
            path = cfgmod.config_target(local)
            try:
                existing = cfgmod.load_config(cfgmod.find_config(local))
            except (OSError, ValueError):
                existing = {}
            merged = merge_config(existing, Site(site["lat"], site["lon"], site["elev_m"], site["name"]))
            written.append(str(cfgmod.write_config(path, merged)).replace("\\", "/"))
        return written

    def preview(self, _q, b):
        from ..session import time_preview

        paths = list(b.get("paths") or [])
        opts = self.session_opts(b, paths)
        back = {self.local(p): p for p in paths}
        rows = time_preview(list(back), opts)
        for r in rows:
            r["path"] = back.get(r["path"], r["path"])
        return {"preview": rows}

    def save_config(self, _q, b):
        """"Save setup": every folder's ``astro-id.toml`` and, with ``album_id``, the album's own setup."""
        from ..session import save_folder_config
        from ..timeutil import format_offset, parse_offset

        paths = list(b.get("paths") or [])
        opts = self.session_opts(b, paths)
        extra: dict = {}
        copies = labeled_copies(b)
        if copies is not None:
            extra["labeled_copies"] = {k: copies.get(k, k == "lines") for k in COPY_KEYS}
            extra["overlay"] = None                  # the older key, replaced by labeled_copies
        view = sky_view(b.get("sky_labels"))
        if view is not None:
            extra["sky_labels"] = view
        cut = _confidence(b.get("min_confidence"))
        if cut is not None:
            extra["min_confidence"] = cut            # step 4 "Save names / Make names searchable at confidence >="
        exp = export_options(b.get("export"))
        if exp is not None:
            extra["export"] = exp                    # Export's options (panel step 6)
        if "notes" in b:                        # 0.13.0: the folder's notes ([folder] notes); "" removes them
            n = b.get("notes")
            extra["notes"] = str(n).strip()[:2000] if isinstance(n, str) and n.strip() else None
        if "clock_camera" in b:                 # 0.12.19: the camera the clock offset is for; "" or None = all
            cam = b.get("clock_camera")
            extra["clock_camera"] = " ".join(cam.split())[:80] if isinstance(cam, str) and cam.strip() else None
        # 0.15.1 (B-P21): the page always sends the Camera clock zone box; emptied, it removes the saved zone (it was
        # read as "no change", so the old zone stayed). A caller that sends no "tz" changes nothing.
        clear_tz = "tz" in b and not str(b.get("tz") or "").strip()
        if clear_tz:
            extra["timezone"] = None
        if "share_site" in b:                   # 0.15.1 (B-P23): [settings] share_site; off = the key removed (default)
            extra["share_site"] = True if b.get("share_site") is True else None
        sk = skip_choice(b.get("skip"))
        if sk is not None and self.grants:
            extra["skip"] = sk                       # standalone: photos marked "skip" / "solve anyway" (0.4.0)
        if self.grants and paths:
            # standalone: a clock warning holds for the offset it was found with; another offset clears it (T02)
            cw = (self.folder_config(paths[0]) or {}).get("clock_warning")
            if isinstance(cw, dict) and cw.get("offset") != _offset_key(opts.offset):
                extra["clock_warning"] = None
        out = {"written": save_folder_config(sorted({str(Path(self.local(p)).parent) for p in paths}), opts, extra),
               "album": None}
        if b.get("album_id") not in (None, ""):
            tol = opts.tolerance_min
            off = None
            if opts.offset is not None:
                off = format_offset(parse_offset(opts.offset)) if str(opts.offset).strip() else ""
            setup = {"clock_offset": off,
                     "time_tolerance_min": (int(tol) if float(tol).is_integer() else tol) if tol is not None else None,
                     "timezone": opts.tz, "solve_source": opts.source if opts.source in ("jpg", "raw", "auto") else None,
                     "solve_mode": opts.solve_mode or None,
                     "labeled_copies": extra.get("labeled_copies"), "sky_labels": extra.get("sky_labels"),
                     "min_confidence": cut, "export": extra.get("export")}
            out["album"] = {"album_id": int(b["album_id"]),
                            "changed": self.save_album_config(b["album_id"], setup, ("timezone",) if clear_tz else ())}
        return out

    PHOTO_INFO_KEYS = ("notes", "time", "clock_offset", "timezone", "site")

    def photo_info(self, _q, b):
        """``POST api/photo-info`` (0.13.0, owner 2026-12-20 "support both one file per image and one file per
        folder"): set or clear one photo's own time, clock offset, time zone, site and notes.

        ``{path, notes?, time?, clock_offset?, timezone?, site?: {lat, lon, elev_m?}, clear?: [keys]}``. Written to the
        photo's own ``<photo>.astro-id.toml`` beside it, with ``camera_time`` (the camera's time, a copy for reading);
        ``time`` and ``clock_offset`` are never both (setting one drops the other). Add-on mode writes nothing beside
        the photos: there it is the photo's ``[photos."name"]`` entry in the folder's data-home file. A file left with
        nothing but ``camera_time`` is removed. Returns ``{file, info}`` (``info`` as the photo rows carry it)."""
        from ..imageio import read_exif
        from ..fileio import write_atomic
        from ..timeutil import format_offset, get_tz, parse_offset
        from ..folderfile import photo_toml

        path = b.get("path")
        if not isinstance(path, str) or not path:
            raise ValueError("path is required")
        if self.grants:
            local = self._src()._photo_file(path)          # 403 outside the chosen folders, 415 not a photo
        else:
            if path not in self.photos and self.client.photo(path) is None:
                raise ValueError("that photo is not in the current photo set")
            local = Path(self.local(path))
        change: dict = {}
        for k in self.PHOTO_INFO_KEYS:
            if k not in b or b[k] is None:
                continue
            v = b[k]
            if k == "notes":
                change[k] = str(v).strip()[:2000] or None
            elif k == "time":
                v = str(v).strip()
                if v:
                    cfgmod.parse_time_flag(v, "UTC")                  # ValueError on a bad time
                change[k] = v or None
            elif k == "clock_offset":
                v = str(v).strip()
                change[k] = format_offset(parse_offset(v)) if v else None
            elif k == "timezone":
                v = str(v).strip()
                if v and get_tz(v) is None:
                    raise ValueError(f"unknown timezone {v!r}")
                change[k] = v or None
            elif k == "site":
                if not isinstance(v, dict):
                    raise ValueError("site must be {lat, lon[, elev_m]}")
                try:
                    lat, lon = float(v.get("lat")), float(v.get("lon"))
                    elev = None if v.get("elev_m") in (None, "") else float(v["elev_m"])
                except (TypeError, ValueError):
                    raise ValueError("site must be {lat, lon[, elev_m]} with numbers") from None
                if not (math.isfinite(lat) and math.isfinite(lon)):
                    raise ValueError("site must be {lat, lon[, elev_m]} with numbers")
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError(f"site out of range: {lat},{lon}")
                site = {"lat": round(lat, 6), "lon": round(lon, 6)}
                if elev is not None and math.isfinite(elev):
                    site["elev_m"] = round(elev, 1)
                change[k] = site
        if change.get("time"):
            change["clock_offset"] = None                         # never both
        if change.get("clock_offset"):
            change["time"] = None
        clear = [k for k in (b.get("clear") or []) if k in self.PHOTO_INFO_KEYS]
        facet = self._facet_capture(path, local, change, clear) if not self.grants else {}
        if not change and not clear:                              # all of it went to Facet
            fcfg = self.folder_config(path)
            return {"file": None, "facet": facet, "info": self._photo_info(path, fcfg)}

        def apply(entry: dict) -> dict:
            entry = dict(entry)
            entry.pop("problem", None)
            for k, v in change.items():
                if v is None:
                    entry.pop(k, None)
                else:
                    entry[k] = v
            for k in clear:
                entry.pop(k, None)
            return entry

        def camera_time():
            try:
                ex = read_exif(local)
                dt = None if ex.edit_time else ex.datetime_original
            except Exception:
                dt = None
            return dt.isoformat() if dt else None

        if cfgmod.data_home() is not None:                       # add-on: the folder's home file, [photos]
            cam = camera_time()

            def edit(cfg):
                photos = dict(cfg.get("photos") or {})
                key = next((n for n in photos if n.lower() == local.name.lower()), local.name)
                e = apply(photos.get(key) or {})
                if any(e.get(k) not in (None, "") for k in self.PHOTO_INFO_KEYS):
                    # 0.13.2: the camera's time beside the entry, so a later change in Facet shows as a conflict
                    e["camera_time"] = cam
                    photos[key] = {k: v for k, v in e.items() if v is not None}
                else:
                    photos.pop(key, None)
                cfg["photos"] = photos or None
            written = cfgmod.update_config(local.parent, edit)
        else:
            with cfgmod._WRITE_LOCK:                              # one read-change-write at a time
                written = photoinfo.photo_file(local)
                own = photoinfo.load_photo_file(local)
                if own.get("problem"):
                    raise ValueError(f"{own['problem']}; fix the file (or delete it), then save again")
                e = apply(own)
                if any(e.get(k) not in (None, "") for k in self.PHOTO_INFO_KEYS):
                    e["camera_time"] = camera_time()             # the camera's own time, kept beside the real one
                    try:
                        write_atomic(written, photo_toml({k: v for k, v in e.items() if v is not None}))
                    except OSError:
                        raise FacetError("this folder is read-only, so the photo's info was not saved", 403) from None
                else:
                    try:
                        written.unlink(missing_ok=True)
                    except OSError:
                        raise FacetError("this folder is read-only, so the photo's info was not cleared", 403) from None
        fcfg = self.folder_config(path)
        return {"file": str(written).replace("\\", "/"), "facet": facet, "info": self._photo_info(path, fcfg)}

    def _capture_writer(self):
        from .capture_write import CaptureWriter

        w = getattr(self, "_capwriter", None)
        if w is None or w.client is not self.client:
            w = self._capwriter = CaptureWriter(self.client)
        return w

    def _camera_zone(self, local: Path, path: str, change: dict, own: dict):
        """The zone the photo's camera clock was on, in ``config.resolve``'s order: the zone set for this photo (now
        or before) > the camera's EXIF offset > the folder's ``timezone``. None when none is known."""
        names = [change.get("timezone"), (own.get("timezone") or {}).get("name")]
        try:
            from ..imageio import read_exif

            off = read_exif(local).utc_offset
        except Exception:  # noqa: BLE001 - an unreadable photo has no EXIF offset
            off = None
        for n in names[:2]:
            if n:
                z = tu.get_tz(str(n))
                if z is not None:
                    return z
        if off is not None:
            return timezone(off)
        n = self.folder_config(path).get("timezone")
        return tu.get_tz(str(n)) if n else None

    def _facet_capture(self, path: str, local: Path, change: dict, clear: list) -> dict:
        """0.13.2 (review 2026-12-21, "one owner per mode"): in Facet mode the photo's time and position belong to
        Facet. A time or site set here goes to Facet when this client may write it (``capture_write``), and leaves
        ``change`` / ``clear`` (so astro-id's file keeps no copy); otherwise they stay and are written to astro-id's
        file as before (the viewer then shows "yours / Facet's, using yours"). A clear resets Facet only when
        astro-id's file holds no copy of its own (clearing that copy comes first) and Facet has a reset. A site Facet
        does not take because the photo has its own position (``skipped_reason`` "has_position") stays in astro-id's
        file. Returns what Facet did: ``{"time": "set"|"reset"|"refused", "site": "set"|"kept"|"reset"|"refused",
        "site_skipped"?, "message"?}``."""
        w = self._capture_writer()
        can = w.can()
        if not (can.get("time") or can.get("site")):
            return {}
        out: dict = {}
        try:
            row = self.photos.get(path) or self.client.photo(path) or {}
        except FacetError:
            row = {}
        own = photoinfo.summary(local, {"photos": (self.folder_config(path).get("photos") or {})})

        def attempt(key, fn):
            try:
                fn()
                return True
            except (FacetError, ValueError) as exc:
                out[key], out["message"] = "refused", str(exc)[:200]
                log.warning("Facet refused the %s for %s: %s", key, Path(path).name, exc)
                return False

        if can.get("time") and change.get("time"):
            try:
                t = cfgmod.parse_naive_or_aware(change["time"])
            except ValueError:
                t = None                                  # photo_info validated it; never a 500 here
            if t is not None and t.tzinfo is not None:
                # Facet v0.6.12 takes the photo's wall time in its camera clock's zone, no zone: an instant typed with
                # an offset is turned into that zone first; with no known zone it stays in astro-id's file
                zone = self._camera_zone(local, path, change, own)
                t = t.astimezone(zone) if zone is not None else None
            if t is not None and attempt("time", lambda: w.set_time(path, t, parse_facet_date(row.get("date_taken")))):
                out["time"] = "set"
                change.pop("time")
                change.pop("clock_offset", None)
                clear.extend(k for k in ("time", "clock_offset") if k not in clear)   # no copy left in astro-id's file
        elif can.get("time_reset") and "time" in clear and not (own.get("time") or {}).get("time"):
            if attempt("time", lambda: w.clear_time(path)):
                out["time"] = "reset"
                clear.remove("time")
        if can.get("site") and isinstance(change.get("site"), dict):
            st, said = change["site"], {}

            def put():
                said.update(w.set_site(path, st["lat"], st["lon"]) or {})
            if attempt("site", put):
                if said.get("skipped_reason") == "has_position":
                    # v0.6.12: Facet keeps the photo's own position (no overwrite): yours stays in astro-id's file
                    out["site"], out["site_skipped"] = "kept", "has_position"
                else:
                    out["site"] = "set"
                    change.pop("site")
                    if "site" not in clear:
                        clear.append("site")
        elif can.get("site_reset") and "site" in clear and not own.get("site"):
            if attempt("site", lambda: w.clear_site(path)):
                out["site"] = "reset"
                clear.remove("site")
        if out.get("time") in ("set", "reset") or out.get("site") in ("set", "reset"):
            try:
                fresh = self.client.photo(path)
                if fresh:
                    self.photos[path] = fresh
            except Exception as exc:  # noqa: BLE001 - the next listing refreshes it
                log.info("photo %s not re-read after the Facet write: %s", Path(path).name, exc)
        return out

    def solve(self, _q, b):
        paths = list(b.get("paths") or [])
        if not paths:
            raise ValueError("no photos selected")
        opts = self.session_opts(b, paths)
        with self._export_lock:             # one step with api/restart's busy check: never start into a restart
            if self.restarting:
                raise ValueError(UPDATING)
            if self.job.running:
                raise ValueError(self.running_words() if self.grants else "a solve is already running")
            self.job = job = Job()
            job.paths = list(paths)
            job.label = (self.loaded or {}).get("label") or ""
            job.min_confidence = opts.min_confidence
            job.running = True
        threading.Thread(target=self._run, args=(job, paths, opts), name="astro-solve", daemon=True).start()
        return {"started": len(paths), "write": False}

    def _row_saver(self, job: Job, back: dict, opts):
        """Standalone (folders on disk): the solve's ``emit``. Each finished photo is saved at once (its sidecar:
        object tags at the folder's cut, the status tag, the sky labels) and reported as a ``row`` event the page draws
        in its table; a failed frame is not written. A Stop asked for (``job.stop``) ends the run here, between two
        photos. Facet mode never uses it: there the user reviews, then ``api/save`` writes."""
        def emit(ev: dict) -> None:
            fr = ev.pop("result", None) if ev.get("event") == "photo" else None
            job.emit(ev)
            if fr is None:
                if job.stop:
                    raise StopSolve()
                return
            fp = back.get(ev.get("path"), ev.get("path"))
            row = review_rows([fp], {fp: fr})[0]
            saved, err = False, None
            if row["status"] != "failed":
                try:
                    rep = apply_results(self._ctx_for(job), {fp: fr})
                    err = next((r.get("error") for r in rep if r.get("error")), None)
                    saved = err is None
                except Exception as exc:     # one photo that cannot be written never stops the run
                    err = str(exc) or type(exc).__name__
            store = getattr(self._src(), "store", None)
            tags = store.tags(fp) if saved and store is not None else None
            row["sky"] = sky_summary(fr.get("annotations"), job.min_confidence, tags) if fr.get("solved") else None
            if not fr.get("solved"):   # 0.8.2: a photo that did not solve still has its debug notes (not saved)
                from .sync import calibration
                row["calibration"] = calibration(fr) or None
                row["debug"] = debug_notes(row["calibration"])
            with job.lock:
                job.results[fp] = fr
                if saved:
                    job.saved_paths.add(fp)
                    job.saved = True
            job.emit({"event": "row", "row": row, "saved": saved, "save_error": err})
            if job.stop:
                raise StopSolve()
        return emit

    def _clock_camera(self, paths: list[str]) -> str | None:
        """The camera the folder's clock offset is for (astro-id.toml ``clock_camera``, 0.12.19), from the first photo's
        folder (a solve is one folder or album)."""
        try:
            return (self.folder_config(paths[0]) or {}).get("clock_camera") if paths else None
        except Exception:
            return None

    def _keep_clock_warning(self, paths: list[str], tf: dict, offset) -> None:
        """Standalone: "the sky was below the horizon at the camera's time" stays with the folder (its astro-id.toml
        ``clock_warning``) until the offset changes, so a reload or a restart still shows it (findings T01, T02)."""
        from ..session import SessionOptions, save_folder_config

        warn = ({"sky_below": int(tf["sky_below"]), "files": tf.get("sky_below_files") or [], "offset": _offset_key(offset)}
                if tf and tf.get("sky_below") else None)
        folders = sorted({str(Path(self.local(p)).parent) for p in paths})
        try:
            save_folder_config(folders, SessionOptions(), {"clock_warning": warn})
        except (OSError, ValueError) as exc:     # a warning that cannot be kept is no failure of the solve
            log.warning("clock warning not kept: %s", exc)

    def stop(self, _q, _b):
        """``POST api/stop`` (standalone): end the running solve after the photo being solved; photos done stay saved."""
        if not self.job.running:
            return {"stopping": False}
        self.job.stop = True
        return {"stopping": True}

    def _finish_stopped(self, job: Job, paths: list[str], opts, t0: float) -> None:
        """The done summary of a solve stopped by the user, from the photos it finished."""
        from ..cull import cull_session

        res = dict(job.results)
        frames = [res[p] for p in paths if p in res]
        cull = cull_session({p: (res.get(p) or {}).get("quality") for p in res}, opts.cull,
                            {p: bool((res.get(p) or {}).get("solved")) for p in res})
        job.done = {"event": "done", "stopped": True, "total": len(paths),
                    "solved": sum(1 for r in frames if r.get("solved") and r.get("solver") != "stack-copy"),
                    "stack_copies": sum(1 for r in frames if r.get("solver") == "stack-copy"),
                    "failed": sum(1 for r in frames if not r.get("solved")),
                    "elapsed_s": round(time.monotonic() - t0, 1),
                    "cull": {"reference": cull["reference"], "rule": cull["rule"],
                             "frames": {p: {"decision": v["decision"], "reasons": v["reasons"]}
                                        for p, v in cull["frames"].items()}},
                    "quality": {fp: fr.get("quality") for fp, fr in res.items()},
                    "solved_by_path": {fp: bool(fr.get("solved")) for fp, fr in res.items()},
                    "review": review_rows([p for p in paths if p in res], res),
                    "time_fit": time_fit(res, opts.offset, self._clock_camera(paths))}
        from ..session import folder_clock
        job.done["folder_clock"] = folder_clock(frames)   # a stopped run keeps the folder clock too (0.8.0)
        if self.grants:   # bug hunt 2, R2-04: a stopped run keeps its clock warning as a finished one does (T02)
            self._keep_clock_warning(paths, job.done["time_fit"], opts.offset)
            self._keep_run(job, paths)
        job.emit({"event": "stopped", "done": len(frames), "total": len(paths)})

    def _run(self, job: Job, paths: list[str], opts) -> None:
        """Solve only. Nothing goes to Facet here: the user reviews the results, then ``api/save`` writes them.
        Standalone: each photo is saved as it finishes (``_row_saver``)."""
        from ..session import run_session

        t0 = time.monotonic()
        try:
            back = {self.local(p): p for p in paths}
            if self.grants:
                opts.include_results = True
                emit = self._row_saver(job, back, opts)
            else:
                emit = job.emit
            try:
                done = run_session(list(back), opts, emit)
            except StopSolve:
                self._finish_stopped(job, paths, opts, t0)
                return
            job.results = {back[lp]: fr for lp, fr in (done.get("results") or {}).items() if lp in back}
            job.done = {k: v for k, v in done.items() if k != "results"}
            job.done["cull"]["frames"] = {back.get(k, k): v for k, v in job.done["cull"]["frames"].items()}
            job.done["quality"] = {fp: fr.get("quality") for fp, fr in job.results.items()}
            job.done["solved_by_path"] = {fp: bool(fr.get("solved")) for fp, fr in job.results.items()}
            job.done["review"] = review_rows(paths, job.results)
            job.done["time_fit"] = time_fit(job.results, opts.offset, self._clock_camera(paths))
            if self.grants:
                # 0.12.15 Solve again (one photo) or a resume after Stop: the run joins the folder's earlier one first;
                # when the new photos pin no time the earlier sky fit stays (see _keep_run), and the clock warning
                # covers every photo of the joined run
                self._keep_run(job, paths, opts.offset)
                self._keep_clock_warning(list(job.results) or paths, job.done["time_fit"], opts.offset)
        except Exception as exc:   # surfaced to the page
            log.exception("solve job failed")
            job.error = plain_error(exc)
        finally:
            job.running = False

    def _ctx_for(self, job: Job) -> SyncContext:
        """The writer with the session's own tag cut (the page's "Min confidence")."""
        from dataclasses import replace

        return replace(self.ctx.refresh(), min_confidence=int(job.min_confidence))

    def job_state(self, q, _b):
        return self.job.snapshot(int((q.get("after") or ["0"])[0]))

    def save(self, _q, b):
        """"Save to Facet": tags + sky labels for the last solve's results (all of them, or ``paths``). Safe to
        repeat: the ledger makes a second save of the same results a no-op."""
        if self.job.running:
            raise ValueError("the solve is still running")
        if not self.job.results:
            raise ValueError("solve first")
        want = b.get("paths")
        results = self.job.results if want is None else {p: r for p, r in self.job.results.items() if p in set(want)}
        if not results:
            raise ValueError("none of those photos are in the last solve")
        cut = _confidence(b.get("min_confidence"))   # step 4 slider (else the solve's)
        if cut is not None:
            self.job.min_confidence = cut
        self._start_write("save")
        try:
            reports = apply_results(self._ctx_for(self.job), results)
        finally:
            self.writing = None
        with self.job.lock:
            self.job.reports = reports
            self.job.saved = True
            self.job.saved_paths |= {r["path"] for r in reports if not r.get("error") and r.get("path")}
        ok = [r for r in reports if not r.get("error")]
        return {"reports": reports, "photos": len(ok), "errors": len(reports) - len(ok),
                # what Facet now holds after the save (B-P11), not what was planned
                "tags_added": sum(len(r.get("added", r.get("add")) or []) for r in ok),
                "tags_removed": sum(len(r.get("removed", r.get("remove")) or []) for r in ok),
                # an older Facet that does not say who wrote a tag: rows with an object's name astro-id has no
                # record of were left alone (they may be the user's)
                "tags_unknown_owner": sum(len(r.get("unknown_owner") or []) for r in ok),
                "sky_labels": sum(1 for r in ok if r.get("annotation") in ("stored", "unchanged")),
                "annotations": self.ctx.mode, "names_as": "searchable" if self.ctx.model_d else "tags",
                # model D: names Facet made searchable (stored now) or that were already (unchanged payloads)
                "searchable": sum(r.get("searchable", len(r.get("names") or [])
                                        if r.get("annotation") in ("stored", "unchanged") else 0) for r in ok),
                "old_tags_removed": sum(len(r.get("migrated") or []) for r in ok),
                # model D: per-name tags written through the user path stay (Facet only lets an add-on remove its own)
                "old_tags_yours": sum(len(r.get("legacy") or []) for r in ok)}

    def annotations(self, q, _b):
        """The astro-id sky labels stored on one photo (the photo open in Facet), for the sky-label controls:
        the payload's vocabulary (groups, metrics, score), not its geometry."""
        path = (q.get("path") or [""])[0]
        if not path:
            raise ValueError("path required")
        feats = self.client.features()
        if not feats.get("annotations_read"):
            return {"path": path, "payload": None, "note": "this Facet has no annotations route"}
        if feats.get("annotation_summary"):
            # model D: get_annotations summary:true (no geometry, always under Facet's tool-result cap)
            try:
                rows = self.client.annotations_summary(path)
            except FacetError as exc:
                if exc.status == 404:
                    return {"path": path, "payload": None}
                raise
            mine = next((r for r in rows if r.get("source") in (ANNOTATION_SOURCE, self.addon_id)), None)
            if mine is None:
                return {"path": path, "payload": None}
            groups = [{k: g.get(k) for k in ("id", "label", "default") if k in g} for g in mine.get("groups") or []]
            return {"path": path, "payload": {"version": mine.get("version"), "groups": groups,
                                              "metrics": mine.get("metrics"), "score": mine.get("score")},
                    "items": mine.get("items") or 0, "searchable": mine.get("indexed")}
        try:
            rows = self.client.annotations(path)
        except FacetError as exc:
            if exc.status == 404:
                return {"path": path, "payload": None}
            raise
        mine = next((r.get("payload") for r in rows if r.get("source") in (ANNOTATION_SOURCE, self.addon_id)
                     and isinstance(r.get("payload"), dict)), None)
        if mine is None:
            return {"path": path, "payload": None}
        return {"path": path, "payload": {k: mine.get(k) for k in ("version", "groups", "metrics", "score")},
                "items": len(mine.get("items") or [])}

    # ------------------------------------------------------------ count / export ---
    def count(self, _q, b):
        """How many photos Facet has under a folder (``path_prefix``) or in an album, and whether that folder or
        album has a saved setup: the label of the panel's "Load what Facet shows" button."""
        if b.get("album_id") not in (None, ""):
            self._album_key(b["album_id"])            # a number, or ValueError
            aid = int(b["album_id"])
            a = next((a for a in self.client.albums() if a.get("id") is not None and int(a["id"]) == aid), None)
            if a is None:
                raise ValueError("no such album")
            out = {"count": a.get("photo_count"), "name": a.get("name"), "smart": bool(a.get("is_smart")),
                   "setup": self.album_config(aid) is not None}
            if self.grants:      # a local album's items may be folders: count its photos inside granted folders
                out["count"] = len(self.client.list_photos(album_id=aid, limit=MAX_SCOPE_PHOTOS))
            path = b.get("path")
            if isinstance(path, str) and path and not out["smart"]:
                # a photo opened from an album: Facet's context names the photo, not the album; is it in this one?
                members = self.client.list_photos(album_id=aid, limit=MAX_SCOPE_PHOTOS)
                out["contains"] = any(p.get("path") == path for p in members)
            return out
        prefix = b.get("path_prefix")
        if not isinstance(prefix, str) or not prefix.strip():
            raise ValueError("path_prefix or album_id required")
        photos = self.client.list_photos(path_prefix=prefix, limit=MAX_SCOPE_PHOTOS)
        setup = bool(photos) and bool(self.folder_config(photos[0]["path"]).get("file"))
        return {"count": len(photos), "setup": setup}

    def _export_source(self, path: str):
        """(payload, local image) for one photo: the last solve's result when it has the photo, else the sky labels
        stored in Facet. Raises ValueError with a plain reason when there is nothing to draw."""
        # standalone: the labels saved beside the photo are the only source (every solved photo is saved as it
        # finishes; after an Undo there is nothing to draw, finding U02)
        fr = self.job.results.get(path) if not self.job.running and not self.grants else None
        if isinstance(fr, dict) and fr.get("solved") and isinstance(fr.get("annotations"), dict):
            return fr["annotations"], fr.get("file") or self.local(path)
        if not self.client.features().get("annotations_read"):
            raise ValueError("no sky labels: plate solve it in this session first")
        try:
            rows = self.client.annotations(path)
        except FacetError as exc:
            if exc.status != 404:
                raise
            rows = []
        mine = next((r.get("payload") for r in rows if r.get("source") in (ANNOTATION_SOURCE, self.addon_id)
                     and isinstance(r.get("payload"), dict)), None)
        if not mine or not mine.get("items"):
            raise ValueError("no sky labels saved for this photo: plate solve it first" if self.grants
                             else "no sky labels: plate solve it, then Save to Facet")
        return mine, self.local(path)

    def export(self, _q, b):
        """Export: burn what the sky-label ``view`` shows into JPG copies in "<folder>-annotated", from the stored
        results (no re-solve). ``{paths, view, options: {lines, scores, legend}}``; runs in the background, progress
        on ``GET api/export``."""
        paths = [p for p in (b.get("paths") or []) if isinstance(p, str) and p]
        if not paths:
            raise ValueError("no photos to export")
        with self._export_lock:             # a double click must not start two writers on the same files
            if self.restarting:
                raise ValueError(UPDATING)
            if self.export_job.get("running"):
                raise ValueError("an export is already running")
            if self.job.running:
                raise ValueError("the solve is still running")
            if self.writing:
                raise ValueError(BUSY_WORDS[self.writing])
            o = export_options(b.get("options")) or {}
            opts = {"lines": o.get("lines", True), "scores": o.get("scores", False), "legend": o.get("legend", True)}
            view = b.get("view") if isinstance(b.get("view"), dict) else {}
            job = {"running": True, "total": len(paths), "done": 0, "current": None, "written": [], "errors": [],
                   "folders": [], "replaced": 0}
            self.export_job = job
            threading.Thread(target=self._export_run, args=(job, paths, view, opts), name="astro-export",
                             daemon=True).start()
        return {"started": len(paths)}

    @staticmethod
    def _export_name(src: Path) -> str:
        """``<stem>_astro.jpg``; ``<stem>_<ext>_astro.jpg`` when another file with the same stem sits in the folder
        (IMG_1.CR2 + IMG_1.JPG), so a RAW and its JPG never write the same copy."""
        try:
            from ..imageio import DIRECT_EXT, RAW_EXT

            images = DIRECT_EXT | RAW_EXT          # an .xmp sidecar is not a twin
            twin = any(f.stem == src.stem and f.suffix.lower() != src.suffix.lower() and f.suffix.lower() in images
                       for f in src.parent.iterdir())
        except OSError:
            twin = False
        return f"{src.stem}_{src.suffix.lstrip('.').lower()}_astro.jpg" if twin else f"{src.stem}_astro.jpg"

    def _export_run(self, job: dict, paths: list[str], view: dict, opts: dict) -> None:
        from ..export import render
        from ..pipeline import default_overlay_dir

        try:
            for p in paths:
                job["current"] = _base(p)
                try:
                    payload, src = self._export_source(p)
                    src = Path(src)
                    od = default_overlay_dir(src.parent)
                    dest = od / self._export_name(src)
                    if dest.exists():
                        job["replaced"] += 1       # an older copy is overwritten: the page says so (finding E01)
                    r = render(src, dest, payload, view, **opts)
                    job["written"].append({"path": p, "out": r["out"], "items": r["items"]})
                    f = str(od).replace(chr(92), "/")
                    if f not in job["folders"]:
                        job["folders"].append(f)
                except Exception as exc:   # one photo never stops the export
                    job["errors"].append({"path": p, "error": plain_error(exc)})
                job["done"] += 1
        finally:
            job["current"] = None
            job["running"] = False

    def export_state(self, _q, _b):
        return dict(self.export_job) if self.export_job else {"running": False, "total": 0, "done": 0}

    def recull(self, _q, b):
        from ..session import recull

        rule = b.get("rule")
        errs = validate_rule(rule)
        if errs:
            raise ValueError("; ".join(errs))
        if not self.job.done:
            raise ValueError("solve first")
        r = recull(self.job.done["quality"], rule, self.job.done["solved_by_path"])
        return {"reference": r["reference"], "rule": r["rule"],
                "frames": {p: {"decision": v["decision"], "reasons": v["reasons"]} for p, v in r["frames"].items()}}

    def review_tags(self, _q, b):
        """Add ``astro-review`` to the frames listed (review/reject verdicts the user chose) and remove it from the
        others of this session; every other astro-id tag is re-asserted unchanged."""
        if not self.job.results:
            raise ValueError("solve first")
        if not self.job.saved_paths:
            raise ValueError("Save to Facet first (step 4): the astro-review status tag only goes on photos already saved")
        # Only the photos already saved: re-asserting their tags + sky labels writes nothing new for them.
        results = {p: r for p, r in self.job.results.items() if p in self.job.saved_paths}
        flagged = set(b.get("paths") or [])
        extra = {p: ([TAG_REVIEW] if p in flagged else []) for p in results}
        self._start_write("save")
        try:
            reports = apply_results(self._ctx_for(self.job), results, extra_tags=extra)
        finally:
            self.writing = None
        return {"reports": reports, "skipped_unsaved": len(flagged - set(results))}

    def undo(self, _q, b):
        """``POST api/undo {paths?, dry_run?}``: remove what "Save to Facet" wrote (astro-id's status tags, object
        tags and sky labels, per the ledger) from ``paths`` (default: every loaded photo), nothing else. ``dry_run``
        answers what would go and writes nothing, for the panel's confirmation line. Refused while a solve, an export,
        a save or another undo runs. The solve's results stay, so Save to Facet can write them again."""
        dry = b.get("dry_run") is True
        paths = b.get("paths")
        if paths is None:
            paths = list(self.photos)
        if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
            raise ValueError("paths must be a list of photo paths")
        if len(paths) > MAX_SCOPE_PHOTOS:
            raise ValueError(f"at most {MAX_SCOPE_PHOTOS} photos at a time")
        if not paths:
            raise ValueError("load photos first")
        with self._export_lock:
            busy = self.busy()
            if self.restarting:
                raise ValueError(UPDATING)
            if busy:
                raise ValueError(BUSY_WORDS.get(busy, busy))
            if not dry:
                self.writing = "undo"
        try:
            out = undo_saved(self._ctx_for(self.job), list(dict.fromkeys(paths)), dry_run=dry)
        finally:
            if not dry:
                self.writing = None
        if not dry:
            undone = {r["path"] for r in out["reports"] if r.get("changed")}
            with self.job.lock:
                self.job.saved_paths -= undone      # culling's review tag goes only on photos saved (again)
        out["names_as"] = "searchable" if self.ctx.model_d else "tags"
        out["annotations"] = self.ctx.mode
        return out

    # ------------------------------------------------- local folders (LOCAL_ROUTES) ---
    @staticmethod
    def _norm_key(text: str) -> str:
        from ..sources.local import normalize_path

        p = Path(normalize_path(text))
        try:
            p = p.resolve()
        except OSError:
            pass
        return p.as_posix()

    @staticmethod
    def _paths_arg(b: dict, key: str = "paths", required: bool = True) -> list[str]:
        v = b.get(key)
        if v is None and not required:
            return []
        if not isinstance(v, list) or not all(isinstance(x, str) and x for x in v) or (required and not v):
            raise ValueError(f"{key} must be a list of paths")
        if len(v) > MAX_SELECTION:
            raise ValueError(f"at most {MAX_SELECTION} paths at a time")
        return v

    def _remember(self, b: dict, count: int) -> None:
        """Record a successful local load in the recent list (``path_prefix`` or ``album_id`` loads only).
        The path is one the guarded listing just accepted, so a recent entry never names a folder the user did
        not choose."""
        meta = b.get("loaded")
        label = meta.get("label") if isinstance(meta, dict) else None
        label = label if isinstance(label, str) and label else None
        if count <= 0:          # an empty folder is not worth coming back to
            return
        try:
            if b.get("path_prefix") not in (None, ""):
                key = self._norm_key(str(b["path_prefix"]))
                self._src().add_recent((label or key.rsplit("/", 1)[-1] or key)[:300], "folder",
                                       {"path_prefix": key}, count)
            elif b.get("album_id") not in (None, ""):
                aid = int(b["album_id"])
                name = next((a.get("name") for a in self._src().albums() if a.get("id") == aid), None)
                self._src().add_recent((label or name or f"album {aid}")[:300], "album", {"album_id": aid}, count)
        except (ValueError, TypeError, FacetError) as exc:     # the load worked; a lost recent entry is no failure
            log.warning("recent loads: not recorded (%s)", exc)

    def _local_load(self, scope: dict, label: str | None = None) -> dict:
        """Load a folder or an album after the user asked for it (album load, recent "load again", "use this
        folder"): grant its folders first (``allow_root`` / ``grant_album``), then list, remember and hold the set
        as api/photos does."""
        src = self._src()
        note = None
        if scope.get("album_id") not in (None, ""):
            self._album_key(scope["album_id"])
            aid = int(scope["album_id"])
            g = src.grant_album(aid)
            if g["missing"]:
                note = f"{len(g['missing'])} album item(s) no longer exist and were skipped"
            name = next((a.get("name") for a in src.albums() if a.get("id") == aid), None) or f"album {aid}"
            body: dict = {"album_id": aid}
            label = label or name
            album = {"id": aid, "name": name}
        elif isinstance(scope.get("path_prefix"), str) and scope["path_prefix"]:
            root = src.allow_root(scope["path_prefix"])
            body = {"path_prefix": root.as_posix()}
            label = label or root.name or root.as_posix()
            album = None
        else:
            raise ValueError("a load is a folder (path_prefix) or an album (album_id)")
        b = {**body, "loaded": {"key": "local:" + json.dumps(body, sort_keys=True), "label": label, "album": album}}
        out = self.list_photos({}, b)
        out["loaded"] = self.loaded
        if note:
            out["note"] = note
        return out

    def recent(self, _q, _b):
        """``GET api/recent``: the newest 20 loads (folder or album), newest first; a folder entry also says how many
        of its photos are solved (``solved``: step 3's count, ``sources.local.solved_beside_photos``)."""
        out = []
        store = getattr(self._src(), "store", None)
        state = getattr(self._src(), "folder_state", None)
        for r in self._src().recent_loads():
            pp = (r.get("scope") or {}).get("path_prefix") if isinstance(r.get("scope"), dict) else None
            if r.get("kind") == "folder" and isinstance(pp, str) and callable(state):
                # recounted now: an entry recorded under an older rule (subfolders loaded too) shows what a load
                # gives today, and a folder with no photos left is not offered (findings H01, P01)
                st = state(pp)
                if st is not None and st["count"] == 0:
                    continue
                r = {**r, "missing": st is None}
                from ..sources.local import IMAGE_EXT
                if st is None and Path(pp).suffix.lower() in IMAGE_EXT:
                    r["photo"] = True     # a single photo loaded by itself (P01: not called a folder)
                if st is not None:
                    r.update(count=st["count"], site=st["site"], time=st["time"])
                if st is not None and not st.get("photo"):
                    # the photos a load lists whose label file holds sky labels (R2-10, P01; B-L2 0.12.12: the
                    # same count as step 3, so a failed photo's label file does not count)
                    from ..sources.local import is_export_folder, solved_beside_photos
                    if is_export_folder(Path(pp)):
                        continue      # an Export folder is not a night (R2-16)
                    r["solved"] = solved_beside_photos(Path(pp), store, self._failed_last(pp))
                elif store is not None and hasattr(store, "labeled_count"):
                    r["solved"] = store.labeled_count(pp, ANNOTATION_SOURCE)
            out.append(r)
        return {"recent": out}

    def local_view(self, _q, b):
        """``POST api/local/view {path, width, view?, lines?, scores?}`` (standalone viewer): the sky labels saved for
        one photo of the held folder, laid out for a display ``width`` CSS pixels wide (``export.screen_layout``: the
        Export filter and collision pass at screen size), plus the photo's legend and grade. Reads the sidecar only;
        nothing is solved or written."""
        from ..core.render import screen_layout

        path = b.get("path")
        if not isinstance(path, str) or path not in self.photos:
            raise ValueError("that photo is not in the loaded folder")
        try:
            width = int(b.get("width") or 0)
        except (TypeError, ValueError):
            raise ValueError("width must be a number") from None
        rows = self.client.annotations(path)
        mine = next((r.get("payload") for r in rows if r.get("source") in (ANNOTATION_SOURCE, self.addon_id)
                     and isinstance(r.get("payload"), dict)), None)
        cal = mine.get("calibration") if isinstance(mine, dict) and isinstance(mine.get("calibration"), dict) else None
        if not mine or not mine.get("items"):   # 0.8.2 owner "photo 2 needs a debug note": no names, still the notes
            return {"path": path, "labels": None, "calibration": cal, "debug": debug_notes(cal)}
        view = sky_view(b.get("view")) or {}
        lay = screen_layout(mine, view, width, lines=b.get("lines") is not False, scores=b.get("scores") is True)
        img = mine.get("image") if isinstance(mine.get("image"), dict) else {}
        return {"path": path, "labels": lay, "legend": mine.get("legend"),
                "calibration": cal, "debug": debug_notes(cal),
                "grade": (mine.get("quality") or {}).get("grade") if isinstance(mine.get("quality"), dict) else None,
                "image": {"width": img.get("width"), "height": img.get("height")},
                "groups": [{k: g.get(k) for k in ("id", "label", "default") if k in g}
                           for g in mine.get("groups") or [] if isinstance(g, dict)],
                "score": mine.get("score")}

    def behind(self, paths) -> bool:
        """Standalone: ``paths`` (from a page) name a photo that is not in the held folder, while one is held: the page
        is behind (another tab or window loaded another folder)."""
        return bool(self.photos) and isinstance(paths, list) and any(
            isinstance(p, str) and p not in self.photos for p in paths)

    # GitHub #31: the words of a write refused because astro-id no longer has the page's folder open
    RESTARTED = ("astro-id no longer has this folder open (it was restarted since this page loaded it), so nothing "
                 "was started or changed. Refresh this page (F5) to open the folder again.")

    def ungranted(self, name: str, b: dict) -> bool:
        """Standalone: a write (``TAB_WRITES``, not a load) names a photo outside the folders granted to the source.
        GitHub #31: grants live in memory, so after a restart only the command-line folders are granted while the
        page still shows the folder it chose; the engine reads files by path, so a solve ran and every save was then
        refused ("not in Facet"). Such a write is refused before anything starts (``_Base._dispatch``, 409 ``reload``)."""
        granted = getattr(self._src(), "granted", None)
        if self.photos:
            # a held set: a page behind it is R2-01's (``behind``), a path never granted keeps the source's own 403;
            # only a server that holds nothing (a restart, before the page loads again) gets the F5 words
            return False
        if name not in self.TAB_WRITES or name == "location" or self.is_load(name, b) or not callable(granted):
            return False      # location names a folder of the held set (refused there when nothing is held)
        named = [p for p in (b.get("paths") if isinstance(b.get("paths"), list) else []) if isinstance(p, str) and p]
        if isinstance(b.get("path"), str) and b["path"]:
            named.append(b["path"])
        return any(not granted(self.local(p)) for p in named)

    def behind_words(self) -> str:
        label = (self.loaded or {}).get("label") or "another folder"
        return (f"This page is behind: astro-id now holds {label} (loaded in another tab or window). "
                "Refresh this page (F5) to work on it; nothing was changed.")

    def local_at(self, _q, b):
        """``POST api/local/at {at}``: remember where the page is (the folder and the open photo, as the page encodes
        them) so F5, also after a restart, opens the same place while the address stays the bare port. Opens and
        grants nothing: a reload sends the folder back through ``api/pick/use`` like a typed path."""
        at = b.get("at")
        if not isinstance(at, str) or len(at) > 8192:
            raise ValueError("at must be a short text")
        self.at = at
        if self.at_file is not None:
            try:
                self.at_file.parent.mkdir(parents=True, exist_ok=True)
                self.at_file.write_text(json.dumps({"at": at}), encoding="utf-8")
            except OSError:
                pass   # memory only: F5 still works until a restart
        return {"ok": True}

    def recent_remove(self, _q, b):
        """``POST api/recent/remove {id}``: take one entry off Previous runs (finding P01: a folder that moved).
        Nothing on disk changes."""
        rid = b.get("id")
        if isinstance(rid, bool) or not str(rid).isdigit():
            raise ValueError("id must be a number")
        if not self._src().remove_recent(int(rid)):
            raise ValueError("no such entry in Previous runs")
        return self.recent(None, {})

    def recent_load(self, _q, b):
        """``POST api/recent/load {id}``: load a recent entry again. A user click: it re-grants that folder (or the
        album's folders) after a restart, as a command-line folder would."""
        rid = b.get("id")
        if isinstance(rid, bool) or not str(rid).isdigit():
            raise ValueError("id must be a number")
        r = next((x for x in self._src().recent_loads() if x["id"] == int(rid)), None)
        if r is None:
            raise ValueError("no such recent load")
        scope = r.get("scope") if isinstance(r.get("scope"), dict) else {}
        return self._local_load(scope, r.get("label"))

    def local_sites(self, _q, b):
        """``GET api/local/sites`` -> ``{sites}`` (saved locations, newest first); ``POST {action: "remove", name}``.
        A site is added by a confirmed ``api/location`` (Save location), never here."""
        store = self._src().store
        if b is None or not b:
            return {"sites": store.sites()}
        if b.get("action") != "remove" or not isinstance(b.get("name"), str):
            raise ValueError('action must be "remove", with the name of a saved location')
        return {"sites": store.remove_site(b["name"])}

    def local_albums(self, _q, b):
        """``POST api/local/albums {action, ...}``: the local source's own albums.

        ``list``; ``create {name, paths?}``; ``rename {id, name}``; ``delete {id}``; ``add {id, paths}``;
        ``remove {id, paths}``; ``setup {id}`` (the saved album setup); ``load {id}`` (grant the album's folders,
        then load it: a user action, see ``_local_load``). Paths to add must lie inside granted folders (403)."""
        src = self._src()
        act = b.get("action") or "list"
        if act == "list":
            return {"albums": src.albums()}
        if act == "create":
            name = b.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("an album needs a name")
            aid = src.create_album(name.strip()[:200], self._paths_arg(b, required=False) or None)
            return {"id": aid, "albums": src.albums()}
        raw = b.get("id")
        self._album_key(raw)                       # a number, or ValueError
        aid = int(str(raw))
        if act == "rename":
            name = b.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("an album needs a name")
            if not src.rename_album(aid, name.strip()[:200]):
                raise FacetError("no such album", 404)
            return {"id": aid, "albums": src.albums()}
        if act == "delete":
            if not src.delete_album(aid):
                raise FacetError("no such album", 404)
            return {"id": aid, "albums": src.albums()}
        if act == "add":
            return {"id": aid, "added": src.add_to_album(aid, self._paths_arg(b)), "albums": src.albums()}
        if act == "remove":
            return {"id": aid, "removed": src.remove_from_album(aid, self._paths_arg(b)), "albums": src.albums()}
        if act == "setup":
            return {"id": aid, "setup": self.album_config(aid)}
        if act == "load":
            return self._local_load({"album_id": aid})
        raise ValueError("action must be list, create, rename, delete, add, remove, setup or load")

    @staticmethod
    def _pick_tops() -> list[dict]:
        """Where the folder lister starts: the drives (Windows) or ``/``, and the home folder."""
        tops: list[dict] = []
        if os.name == "nt":
            lister = getattr(os, "listdrives", None)
            found = lister() if callable(lister) else None
            if isinstance(found, list):
                drives = [str(d) for d in found]
            else:
                drives = [f"{c}:\\" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.exists(f"{c}:\\")]
            tops += [{"name": d.rstrip("\\/"), "path": d.replace("\\", "/")} for d in drives]
        else:
            tops.append({"name": "/", "path": "/"})
        try:
            tops.append({"name": "Home", "path": Path.home().as_posix()})
        except (OSError, RuntimeError):
            pass
        return tops

    def pick(self, _q, b):
        """``POST api/pick {path?}``: the in-page folder lister. No ``path``: where to start (drives, home). With a
        folder: its sub folders (names and paths; links and hidden ones left out) and how many photos it holds
        directly. Never file names or contents, and it never grants: only ``api/pick/use`` does."""
        from ..sources.local import IMAGE_EXT

        roots = [r for r in self._src().root_keys() if Path(r).is_dir()]   # folders only: a single-photo root is no folder
        path = b.get("path")
        if path in (None, ""):
            return {"path": None, "parent": None, "dirs": self._pick_tops(), "images": 0, "roots": roots}
        if not isinstance(path, str):
            raise ValueError("path must be a string")
        key = self._norm_key(path)
        p = Path(key)
        if not p.is_dir():
            raise ValueError("not a folder")
        dirs: list[dict] = []
        images = 0
        try:
            entries = sorted(os.scandir(p), key=lambda e: e.name.lower())
        except OSError:
            raise ValueError("this folder cannot be listed (no permission, or it is gone)") from None
        for e in entries:
            if e.name.startswith("."):
                continue
            try:
                if e.is_symlink() or e.is_junction():
                    continue
                if e.is_dir(follow_symlinks=False):
                    dirs.append({"name": e.name, "path": (p / e.name).as_posix()})
                elif e.is_file(follow_symlinks=False) and Path(e.name).suffix.lower() in IMAGE_EXT:
                    images += 1
            except OSError:
                continue
        parent = p.parent.as_posix() if p.parent != p else None
        return {"path": key, "parent": parent, "dirs": dirs[:MAX_PICK_DIRS], "truncated": len(dirs) > MAX_PICK_DIRS,
                "images": images, "granted": any(key == r or key.startswith(r.rstrip("/") + "/") for r in roots),
                "roots": roots}

    def pick_use(self, _q, b):
        """``POST api/pick/use {path, load?}``: "use this folder", the user's explicit choice. Grants the folder (or
        one photo) to the source (``allow_root``); with ``load: true`` it is loaded at once, as api/photos would."""
        from ..sources.local import IMAGE_EXT

        path = b.get("path")
        if not isinstance(path, str) or not path.strip():
            raise ValueError("path required")
        # #19 (R2-14 rest): a relative path would be looked up in the folder astro-id was started from, which the
        # person cannot see from the page: ask for the full path instead
        from ..sources.local import normalize_path
        if not Path(normalize_path(path.strip())).is_absolute():
            raise ValueError(RELATIVE_PATH)
        p = Path(self._norm_key(path))
        if p.is_file() and p.suffix.lower() not in IMAGE_EXT:
            raise ValueError("choose a folder or a photo")
        root = self._src().allow_root(str(p))
        out: dict = {"root": root.as_posix(), "roots": self._src().root_keys()}
        if b.get("load") is True:
            out.update(self._local_load({"path_prefix": root.as_posix()}))
        return out

    def pick_native(self, _q, b):
        """``POST api/pick/native {start?}``: opens the system folder dialog (File Explorer on Windows) on this
        computer, then grants and loads the chosen folder as "use this folder" with ``load`` would. Cancel:
        ``{"cancelled": true}``, nothing granted."""
        from ..sources import native_pick

        start = b.get("start")
        start = start if isinstance(start, str) and start and Path(start).is_dir() else None
        try:
            path = native_pick.choose_folder("Choose a folder of photos", start)
        except RuntimeError as exc:
            raise ValueError(f"{exc}; type a folder path instead (bottom of the box)") from None
        if not path:
            return {"cancelled": True}
        return self.pick_use(_q, {"path": path, "load": True})

    ROUTES = {("GET", "api/state"): "state", ("GET", "api/albums"): "albums", ("GET", "api/job"): "job_state",
              ("POST", "api/photos"): "list_photos", ("POST", "api/scope"): "scope", ("POST", "api/location"): "location",
              ("POST", "api/preview"): "preview", ("POST", "api/save-config"): "save_config",
              ("POST", "api/solve"): "solve", ("POST", "api/recull"): "recull",
              ("POST", "api/review-tags"): "review_tags", ("POST", "api/save"): "save",
              ("GET", "api/annotations"): "annotations", ("POST", "api/count"): "count",
              ("POST", "api/export"): "export", ("GET", "api/export"): "export_state",
              ("POST", "api/restart"): "restart", ("GET", "api/loaded"): "loaded_set",
              ("POST", "api/photo-info"): "photo_info",
              ("POST", "api/undo"): "undo"}
    BINARY = {("GET", "api/thumb"): "thumb"}
    # only for a source that grants folders (``App.grants``, local folders); 404 for a Facet source
    LOCAL_ROUTES = {("POST", "api/pick"): "pick", ("POST", "api/pick/use"): "pick_use",
                    ("POST", "api/pick/native"): "pick_native",
                    ("POST", "api/local/albums"): "local_albums", ("GET", "api/recent"): "recent",
                    ("GET", "api/local/sites"): "local_sites", ("POST", "api/local/sites"): "local_sites",
                    ("POST", "api/recent/load"): "recent_load", ("POST", "api/local/view"): "local_view",
                    ("POST", "api/stop"): "stop", ("POST", "api/recent/remove"): "recent_remove",
                    ("POST", "api/local/at"): "local_at", ("POST", "api/local/tab"): "local_tab",
                    ("POST", "api/local/geocode"): "local_geocode"}


class _QuietThreadingServer(keeper.QuietServerMixin, ThreadingHTTPServer):
    """ThreadingHTTPServer that drops a client's hang-up quietly (keeper.QuietServerMixin)."""


DRAIN_MAX = 1 << 20      # an unread request body up to this size is read before an early answer (issue #25)
DRAIN_WAIT_S = 2.0       # the most one read of it may wait


class _Base(BaseHTTPRequestHandler):
    """Shared transport: JSON helpers, POST body parsing, route dispatch. The standalone handler sets one cookie (the access secret); the add-on handler none."""

    server_version = "astro-id"
    csp = STANDALONE_CSP
    app_box: dict = {}

    @property
    def app(self) -> App | None:
        return self.app_box.get("app")

    def log_message(self, fmt, *args):   # quiet; secrets may be in the path
        log.debug("serve: " + fmt, *args)

    def parse_request(self):
        self._unread = None                  # this request's body is not read yet
        return super().parse_request()

    def _drain(self) -> None:
        """Read and drop a request body nobody read (an early 403, 404, 405, 415): on Windows, closing a socket
        that still holds unread bytes resets the connection, and the client can lose the answer (issue #25). Up to
        :data:`DRAIN_MAX` bytes, at most :data:`DRAIN_WAIT_S` per read; a larger body is left as before."""
        left = getattr(self, "_unread", None)
        self._unread = 0
        if left is None:
            try:
                left = int(self.headers.get("Content-Length") or 0)
            except (AttributeError, TypeError, ValueError):
                left = 0
        if not 0 < left <= DRAIN_MAX:
            return
        try:
            old = self.connection.gettimeout()
            self.connection.settimeout(DRAIN_WAIT_S)
            try:
                while left > 0:
                    chunk = self.rfile.read(min(left, 65536))
                    if not chunk:
                        break
                    left -= len(chunk)
            finally:
                self.connection.settimeout(old)
        except OSError:
            pass

    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self._drain()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", self.csp)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code: int, doc) -> None:
        self._send(code, json.dumps(doc, default=str).encode("utf-8"), "application/json")

    def _read_json(self):
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            self._send(415, b"json only", "text/plain")
            return None
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n > 0 else b""
        self._unread = 0
        try:
            body = json.loads(raw or b"{}") if n else {}
        except ValueError:
            self._json(400, {"error": "bad JSON"})
            return None
        return body if isinstance(body, dict) else {}

    def _dispatch(self, method: str, rel: str, body: dict) -> None:
        app = self.app
        if app is None:
            return self._json(503, {"error": "starting"})
        q = parse_qs(urlparse(self.path).query)
        binary = App.BINARY.get((method, rel))
        name = App.ROUTES.get((method, rel))
        if name is None and app.grants:
            name = App.LOCAL_ROUTES.get((method, rel))
        if name is None and binary is None:
            return self._send(404, b"not found", "text/plain")
        try:
            if binary:
                data, ctype = getattr(app, binary)(q, body)
                return self._send(200, data, ctype)
            seq = body.get("seq") if isinstance(body, dict) else None
            if method == "POST" and app.grants:
                why = app.tab_refusal(name or "", body if isinstance(body, dict) else {}, self.headers.get("X-Astro-Tab"))
                if why:
                    return self._json(409, {"error": why, "tab": True})
            if app.grants and app.is_load(name, body if isinstance(body, dict) else {}) and app.job.running:
                # one folder at a time: a solve running on the held folder is not left behind by a load (S04)
                return self._json(409, {"error": app.running_words(), "solving": True})
            if method == "POST" and app.grants and isinstance(body, dict) and app.ungranted(name or "", body):
                # GitHub #31: the page names a folder astro-id no longer has open (a restart): nothing starts
                return self._json(409, {"error": App.RESTARTED, "reload": True})
            if (app.grants and isinstance(body, dict) and name != "local_albums" and body.get("album_id") in (None, "")
                    and not app.is_load(name, body) and app.behind(body.get("paths"))):
                # bug hunt 2, R2-01: a tab still showing another folder must not mix its photos into the held one
                return self._json(409, {"error": app.behind_words(), "behind": True})
            if app.grants and isinstance(seq, int) and not isinstance(seq, bool) and app.is_load(name, body):
                return self._json(200, app.seq_load(seq, lambda: getattr(app, name)(q, body)))
            self._json(200, getattr(app, name)(q, body))
        except KeyError as exc:
            if binary:
                return self._json(404, {"error": str(exc).strip("'\"")})
            self._json(400, {"error": str(exc)})
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
        except FacetError as exc:
            # a local source's own refusals (403 outside the chosen folders, 404, 409, 415) keep their code; a
            # Facet's answer stays a 502 (the upstream failed) as before
            st = exc.status
            code = st if app.grants and isinstance(st, int) and 400 <= st < 500 else 502
            self._json(code, {"error": str(exc), "status": exc.status})
        except Exception as exc:   # pragma: no cover - surfaced to the page
            log.exception("serve: %s failed", rel)
            self._json(500, {"error": plain_error(exc)})

    def _loopback_host(self) -> bool:
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].lower()
        if host not in LOOPBACK:
            self._send(403, b"forbidden", "text/plain")
            return False
        return True


COOKIE = "astro_id"


def _cookie_secret(header: str | None) -> str | None:
    """The ``astro_id`` value of a Cookie header, or None."""
    for part in (header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE and v:
            return v
    return None


def _plain_page(title: str, text: str) -> bytes:
    """A small HTML page for a refusal the user sees in the address bar (never a bare "not found", finding D02)."""
    return ("<!doctype html><meta charset=utf-8><title>astro-id</title><body style=\"font:15px/1.5 system-ui,sans-serif;"
            f"max-width:40em;margin:3em auto;padding:0 1em\"><h1 style=\"font-size:18px\">{title}</h1><p>{text}</p>"
            ).encode("utf-8")


def make_handler(app: App, secret: str):
    """Standalone mode: the address is the bare port (``http://127.0.0.1:<port>/``). The secret is an HttpOnly,
    SameSite=Strict cookie, set only on a top-level load the user typed or bookmarked (``Sec-Fetch-Site: none``),
    Jupyter style; every other request needs the cookie. Loopback Host, and no foreign Origin on writes, as before.
    The older ``/<secret>/`` address still works and forwards to the bare one with the cookie set."""
    prefix = f"/{secret}/"
    set_cookie = f"{COOKIE}={secret}; Path=/; HttpOnly; SameSite=Strict"

    class Handler(_Base):
        app_box = {"app": app}

        def _port_url(self) -> str:
            return f"http://127.0.0.1:{self.server.server_address[1]}/"

        def _guard(self) -> str | None:
            """The route under the site root ("" = the page), or None when the request was answered here."""
            if not self._loopback_host():
                return None
            u = urlparse(self.path)
            if u.path == "/favicon.ico" and self.command in ("GET", "HEAD"):   # browsers ask for it: no icon, no 404
                self._send(204, b"", "text/plain")
                return None
            if u.path.startswith(prefix) or u.path == prefix.rstrip("/"):
                rel = u.path[len(prefix):] if u.path.startswith(prefix) else ""
                if rel in ("", "index.html") and self.command == "GET":
                    # an address printed by an older version: the bare port, with the cookie, from now on
                    self._send(302, b"", "text/plain", {"Location": "/", "Set-Cookie": set_cookie})
                    return None
                return rel
            got = _cookie_secret(self.headers.get("Cookie"))
            ok = got is not None and hmac.compare_digest(got.encode("utf-8"), secret.encode("utf-8"))
            rel = u.path[1:]
            if ok:
                return rel
            if self.command == "GET" and rel in ("", "index.html") and self._typed_navigation():
                # the user typed or bookmarked the address (or refreshed it): the page, and the cookie that opens the
                # rest. Another site's link, frame or fetch is not "none" and never gets it.
                self._cookie_now = True
                return rel
            if self.command == "GET" and self.headers.get("Sec-Fetch-Mode") in (None, "navigate") and not rel.startswith("api/"):
                url = self._port_url()
                self._send(403, _plain_page("Open astro-id from the address bar",
                                            f'Type <b>{url}</b> in the address bar (or refresh this page) to open '
                                            f'astro-id. If it does not open, start <code>astro-id serve</code> again.'),
                           "text/html; charset=utf-8")
                return None
            self._send(403, json.dumps({"error": "astro-id needs the page opened from its address: "
                                                 f"type {self._port_url()} in the address bar"}).encode("utf-8"),
                       "application/json")
            return None

        def _typed_navigation(self) -> bool:
            """A top-level page load the user started: typed, bookmarked or refreshed (``Sec-Fetch-Site: none``), or a
            link clicked on a page of this same computer (``same-site``/``same-origin``: localhost on another port,
            such as the Mission Control dev page). A page of another site never qualifies, nor a frame or a fetch."""
            return (self.headers.get("Sec-Fetch-Site") in ("none", "same-site", "same-origin")
                    and self.headers.get("Sec-Fetch-Mode") == "navigate"
                    and self.headers.get("Sec-Fetch-Dest") == "document")

        def do_GET(self):
            self._cookie_now = False
            rel = self._guard()
            if rel is None:
                return
            if rel in ("", "index.html"):
                extra = {"Set-Cookie": set_cookie} if self._cookie_now else None
                return self._send(200, page_html(local=bool(app.grants)), "text/html; charset=utf-8", extra)
            if self.command == "GET" and not rel.startswith("api/") and self.headers.get("Sec-Fetch-Mode") == "navigate":
                # an address left from somewhere else (an old tab, a typo): the page, never a bare "not found" (D02)
                return self._send(302, b"", "text/plain", {"Location": "/"})
            self._dispatch("GET", rel, {})

        def do_POST(self):
            self._cookie_now = False
            rel = self._guard()
            if rel is None:
                return
            origin = self.headers.get("Origin")
            if origin:
                # the page itself only: a loopback host on this server's port. SameSite=Strict counts every port on
                # localhost as the same site, so the port is checked too (review 2026-12-05: another local app's page
                # must not write here with the cookie)
                o = urlparse(origin)
                try:
                    oport = o.port or (443 if o.scheme == "https" else 80)
                except ValueError:
                    oport = -1
                if o.hostname not in ("127.0.0.1", "localhost", "::1") or oport != self.server.server_address[1]:
                    return self._send(403, b"forbidden origin", "text/plain")
            body = self._read_json()
            if body is not None:
                self._dispatch("POST", rel, body)

    return Handler


def panel_secret(folder: Path | None) -> str:
    """The standalone server's secret, kept in ``folder`` (the app's data folder) so a restart keeps it and a page
    refreshed after a restart still opens (finding D02). A new one when it cannot be read or written."""
    if folder is None:
        return secrets.token_urlsafe(18)
    f = Path(folder) / "panel-secret"
    try:
        old = f.read_text(encoding="utf-8").strip()
        if re.fullmatch(r"[A-Za-z0-9_-]{20,64}", old):
            return old
    except OSError:
        pass
    new = secrets.token_urlsafe(18)
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(new, encoding="utf-8")
    except OSError:
        pass
    return new


def make_addon_handler(app_box: dict, addon_id: str, launch_secret: str):
    """Add-on mode (spec §5/§8): ``/health`` challenge/response; everything else needs ``X-Facet-Launch``; the UI
    and its API live under ``/ui/``."""

    class Handler(_Base):
        csp = ADDON_CSP

        def _route(self) -> str | None:
            """The decoded path after the gates, or None when already answered."""
            if not self._loopback_host():
                return None
            p = safe_rel_path(urlparse(self.path).path)
            if p is None:
                self._send(400, b"bad path", "text/plain")
                return None
            if p == "/health" and self.command in ("GET", "HEAD"):
                c = (parse_qs(urlparse(self.path).query).get("c") or [""])[0]
                if not 1 <= len(c) <= 512:
                    self._json(400, {"error": "challenge c required"})
                    return None
                self._json(200, {"addon": addon_id, "ack": health_ack(launch_secret, c)})
                return None
            got = self.headers.get("X-Facet-Launch") or ""
            if not hmac.compare_digest(got.encode("utf-8"), launch_secret.encode("utf-8")):
                self._send(403, b"forbidden", "text/plain")
                return None
            pre = (self.headers.get("X-Forwarded-Prefix") or "").rstrip("/")
            if pre and PREFIX_RE.match(pre) and self.app is not None:
                self.app.mount = pre
            return p

        def do_GET(self):
            p = self._route()
            if p is None:
                return
            if p == "/ui":   # a relative Location: resolves under whatever prefix the proxy mounts us at
                return self._send(308, b"", "text/plain", {"Location": "ui/"})
            if p in ("/ui/", "/ui/index.html"):
                return self._send(200, page_html(), "text/html; charset=utf-8")
            if p.startswith("/ui/api/"):
                return self._dispatch("GET", p[len("/ui/"):], {})
            self._send(404, b"not found", "text/plain")

        do_HEAD = do_GET

        def do_POST(self):
            p = self._route()
            if p is None:
                return
            if not p.startswith("/ui/api/"):
                return self._send(404, b"not found", "text/plain")
            body = self._read_json()
            if body is not None:
                self._dispatch("POST", p[len("/ui/"):], body)

        def do_OPTIONS(self):
            if self._route() is None:
                return
            self._send(204, b"", "text/plain", {"Allow": "GET, HEAD, POST, OPTIONS"})

        def _refuse(self):
            if self._route() is None:
                return
            self._send(405, b"method not allowed", "text/plain")

        do_PUT = do_DELETE = do_PATCH = _refuse

    Handler.app_box = app_box
    return Handler


def build(args, client: PhotoSource | None = None, ledger: Ledger | None = None, secret: str | None = None):
    """Standalone: (server, url, app); the caller runs ``server.serve_forever()``. ``client`` is any photo source
    (astro_id/sources/base.py); none given = the Facet client from the environment."""
    client = client or client_from_env(getattr(args, "facet_url", None))
    ledger = ledger or Ledger(getattr(args, "ledger", None))
    ctx = SyncContext(client=client, ledger=ledger, legacy_db=getattr(args, "legacy_db", None),
                      facet_dir=getattr(args, "facet_dir", None),
                      annotations=not getattr(args, "no_annotations", False)).prepare()
    app = App(client, ledger, ctx, parse_path_map(getattr(args, "path_map", None)))
    home = Path(str(ledger.path)).parent if getattr(ledger, "path", None) else None
    secret = secret or panel_secret(home)
    if home is not None and app.grants:
        app.at_file = home / "panel-at.json"
        app.runs_dir = home / "runs"
        try:
            at = json.loads(app.at_file.read_text(encoding="utf-8")).get("at")
            app.at = at if isinstance(at, str) else ""
        except (OSError, ValueError, AttributeError):
            pass
    server = _QuietThreadingServer(("127.0.0.1", int(getattr(args, "port", 0) or 0)), make_handler(app, secret))
    server.daemon_threads = True
    url = f"http://127.0.0.1:{server.server_address[1]}/"   # the address is the port; the secret is a cookie
    return server, url, app


class AddonEnv:
    """What Facet's supervisor passes in the clean environment (spec §5)."""

    def __init__(self, env: dict | None = None):
        e = os.environ if env is None else env
        self.url = (e.get("FACET_URL") or "").strip()
        self.addon_id = (e.get("FACET_ADDON_ID") or "").strip()
        self.secret = e.get("FACET_LAUNCH_SECRET") or ""
        port = (e.get("FACET_PORT") or "").strip()
        missing = [k for k, v in (("FACET_URL", self.url), ("FACET_ADDON_ID", self.addon_id),
                                  ("FACET_LAUNCH_SECRET", self.secret)) if not v]
        if missing:
            raise ValueError("add-on mode needs " + ", ".join(missing) + " from Facet (it starts the add-on)")
        if len(self.secret) < 16:
            raise ValueError("FACET_LAUNCH_SECRET is too short")
        if port and not port.isdigit():
            raise ValueError("FACET_PORT must be a port number")
        self.port = int(port) if port else 0
        self.credentials, self.credential_note = addon_credentials(self.addon_id, e)


def build_addon(args, env: dict | None = None, client: FacetClient | None = None, ledger: Ledger | None = None,
                sock=None):
    """Add-on mode, step 1: bind the socket, or serve on ``sock`` (a keeper's, keeper.py); nothing answers until
    ``finish_addon``. Returns (server, box, aenv)."""
    if getattr(args, "legacy_db", None):
        raise ValueError("--legacy-db is not available in add-on mode (annotations go through Facet's API or are "
                         "skipped)")
    aenv = AddonEnv(env)
    if aenv.addon_id != ADDON_ID:
        log.warning("Facet started this add-on as %r; its manifest id is %r", aenv.addon_id, ADDON_ID)
    box: dict = {"client": client, "ledger": ledger}
    handler = make_addon_handler(box, aenv.addon_id, aenv.secret)
    if sock is None:
        server = _QuietThreadingServer(("127.0.0.1", aenv.port), handler)
    else:
        server = _QuietThreadingServer(("127.0.0.1", 0), handler, bind_and_activate=False)
        server.socket.close()
        server.socket = sock
        server.server_address = sock.getsockname()
    server.daemon_threads = True
    return server, box, aenv


def finish_addon(args, box: dict, aenv: AddonEnv, update: SelfUpdate | None = None) -> App:
    """Add-on mode, step 2 (after the port line): connect to Facet and build the session app. ``update``: a
    keeper's worker (it can restart itself; it takes over the session its predecessor left)."""
    client = box.get("client") or connect(aenv.url, **aenv.credentials)
    ledger = box.get("ledger") or Ledger(getattr(args, "ledger", None))
    # Add-on mode keeps each folder's setup and report in its own data folder (beside the ledger), never beside
    # the photos (owner decision 2026-12-05; docs/DETAILS.md "Add-on data home").
    cfgmod.set_data_home(Path(ledger.path).parent)
    ctx = SyncContext(client=client, ledger=ledger, addon=True, addon_id=aenv.addon_id,
                      annotations=not getattr(args, "no_annotations", False)).prepare()
    app = App(client, ledger, ctx, parse_path_map(getattr(args, "path_map", None)), addon_id=aenv.addon_id)
    for problem in requirements_block(client)["problems"]:
        log.warning("requirement: %s", problem)    # the panel shows it too; solving stays blocked by `solve`
    if aenv.credential_note:
        app.notes.append(aenv.credential_note)
        log.warning("%s", aenv.credential_note)
    if update is not None:
        app.update = update
        if app.load_handoff():
            log.info("self-update: session restored (%d photos, %d results)", len(app.photos), len(app.job.results))
    box["app"] = app
    return app


def serve_addon(args, env: dict | None = None, out=None, lifeline: bool = True, stdin=None) -> int:
    """The add-on server. Run by the keeper as its worker (keeper.py: the keeper's socket, no port line, exits with
    ``keeper.RESTART_EXIT`` when asked to update), or on its own (ASTRO_ID_NO_KEEPER=1, tests)."""
    e = os.environ if env is None else env
    out = out or sys.stdout
    sock = keeper.inherited_socket(e, stdin)
    server, box, aenv = build_addon(args, env, sock=sock)
    update = None
    if sock is None:
        out.write(f"FACET_ADDON_PORT={server.server_address[1]}\n")
        out.flush()
    else:
        update = SelfUpdate(True, keeper.handoff_path(e))
        update.start_gate(list(getattr(args, "argv", None) or sys.argv[1:]), dict(e))
    if lifeline:
        from .lifeline import watch

        log.info("lifeline: exits when any of %s ends", watch() or "nothing (not watched)")
    app = None
    code = 0
    if update is not None:
        def stop_for_update():
            nonlocal code
            code = keeper.RESTART_EXIT
            server.shutdown()
        update.exit = stop_for_update
    try:
        app = finish_addon(args, box, aenv, update)
        log.info("astro-id add-on %s on 127.0.0.1:%d for Facet %s (version %s, page %s); annotations: %s",
                 aenv.addon_id, server.server_address[1], app.client.url, app.ctx.version, PAGE_VERSION,
                 app.ctx.mode or "skipped")
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if app is not None:
            app.ctx.close()
            app.ledger.close()
    return code


def serve(args) -> int:
    if getattr(args, "addon", False):
        return serve_addon(args)
    server, url, app = build(args)
    print(f"astro-id session UI: {url}\nFacet: {app.client.url} (version {app.ctx.version}); "
          f"annotations: {app.ctx.mode or 'skipped'}; Ctrl+C to stop", flush=True)
    for w in app.ctx.warnings:
        print(f"note: {w}", flush=True)
    if not getattr(args, "no_browser", False):
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.ctx.close()
        app.ledger.close()
    return 0


__all__ = ["build", "build_addon", "finish_addon", "serve", "serve_addon", "health_ack", "safe_rel_path",
           "merge_rule"]
