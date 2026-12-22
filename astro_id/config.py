"""Per-folder setup file lookup (``astro-id.toml``, 0.13.0; an older ``astro-id.json`` is still read), flag merging,
and the per-photo time and site (one precedence rule, ``resolve``).

**Data home** (Facet add-on mode only, ``set_data_home``): the add-on keeps each photo folder's setup and report in
its own data folder, ``<home>/folders/<folder name>-<hash>/``, never beside the photos. ``find_config`` reads that
entry first and, when there is none, still reads an ``astro-id.toml`` (or an older ``astro-id.json``) beside the photos (read only). Without a home
(CLI, ``astro-id serve --source local``, ``facet serve``) everything is beside the photos, as before."""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from hashlib import sha256
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .core.observer import Site
from .core.tagpolicy import TagPolicy, make_policy
from .timeutil import DST_WORDS, dst_note, get_tz, localize, parse_offset, parse_tolerance

log = logging.getLogger("astro_id")
CONFIG_NAME = "astro-id.toml"     # 0.13.0 (folderfile.py); every save writes this name
LEGACY_NAME = "astro-id.json"     # read when there is no astro-id.toml; renamed to .bak by the first save
_WRITE_LOCK = threading.RLock()   # one read-modify-write of a setup file at a time (update_config, save_folder_config)
DEFAULT_TOLERANCE_MIN = 15.0
STACK_MODES = ("representative", "all")
SOLVE_SOURCES = ("jpg", "raw", "auto")
DEFAULT_STACK_GAP_S = 120.0
DEFAULT_STACK_TOL = 0.02  # max pointing change, as a fraction of the frame diagonal


@dataclass
class FrameConfig:
    offset: timedelta
    tolerance_min: float
    timezone: str | None
    site: Site | None
    time_source: str  # "config" | "exif" | "facet" (a set time: --time, a hint, the photo's file or [photos], XMP)
    config_path: Path | None
    time_override: datetime | None = None  # --time: true local time of this frame (Facet's date)
    policy: TagPolicy | None = None
    solve_source: str = "jpg"  # jpg | raw | auto (see imageio.raw_twin)
    solve_mode: str = "full"   # full | fast | coarse_fine (see solve.SOLVE_MODES)
    timezone_set: bool = False  # the zone came from --timezone or the folder's astro-id.toml, not a guess
    clock_camera: str | None = None  # the camera the clock offset is for (astro-id.toml ``clock_camera``); None = all
    clock_note: str | None = None    # per photo (pipeline._frame_time): "camera_match", "other_camera", "camera_unknown",
    #                                  "edit_time" (config.resolve: the photo has only the time the file was changed)
    # 0.13.0, per photo (resolve with ``photo``): which rule gave the time and the site (CONTRACT "time_rule")
    time_rule: str | None = None     # flag | photo_file | folder_photo | hint | xmp | exif_offset | exif (+ sky, clock later)
    site_rule: str | None = None     # flag | photo_file | folder_photo | hint | xmp | exif_gps | folder | None
    zone_rule: str | None = None     # flag | photo_file | folder_photo | time | exif | folder | xmp | site | None (= this PC)
    zone_note: str | None = None     # 0.13.2: "gap" / "fold" when the photo's wall time is not one instant in its zone
    zone_warning: str | None = None  # the sentence for it (timeutil.DST_WORDS)
    share_site: bool = False         # 0.13.2: the folder's ``share_site`` (the capture block carries the position)
    notes: str | None = None         # the photo's notes (photo file, else [photos])
    photo_offset: bool = False       # the offset is the photo's own (its file or [photos]): never per-camera filtered
    xmp_zone: timedelta | None = None  # the zone an XMP copy of the camera's time carries (zone_rule "xmp")


def same_camera(a: str | None, b: str | None) -> bool:
    """Two camera names (``imageio.camera_name``) name one camera: equal ignoring case and spacing."""
    def norm(x):
        return " ".join(str(x or "").split()).casefold()
    return bool(norm(a)) and norm(a) == norm(b)


def clock_camera_of(cfg: dict) -> str | None:
    """The folder's ``clock_camera``: the camera its clock offset belongs to (0.12.19); None = every photo."""
    v = cfg.get("clock_camera") if isinstance(cfg, dict) else None
    return " ".join(v.split())[:80] if isinstance(v, str) and v.strip() else None


@dataclass
class StackConfig:
    mode: str = "all"   # owner 2026-12-16: single-photo processing by default
    gap_s: float = DEFAULT_STACK_GAP_S
    tol: float = DEFAULT_STACK_TOL


def stack_config(folder: Path, mode_flag: str | None = None, gap_flag: float | None = None) -> StackConfig:
    """Flags override astro-id.toml ``stack_mode`` / ``stack_gap_s`` / ``stack_tolerance``."""
    cfg = load_config(find_config(folder))
    mode = (mode_flag or cfg.get("stack_mode") or "all").lower()
    if mode not in STACK_MODES:
        raise ValueError(f"stack mode must be one of {STACK_MODES}, got {mode!r}")
    gap = gap_flag if gap_flag is not None else cfg.get("stack_gap_s", DEFAULT_STACK_GAP_S)
    return StackConfig(mode, float(gap), float(cfg.get("stack_tolerance", DEFAULT_STACK_TOL)))


SOLVE_MODES = ("full", "fast", "coarse_fine")   # the same as solve.SOLVE_MODES


def parse_solve_mode(v) -> str:
    """``full`` (default), ``fast`` or ``coarse_fine``; ``coarse-fine`` is accepted as well."""
    v = (str(v) if v else "full").strip().lower().replace("-", "_")
    if v not in SOLVE_MODES:
        raise ValueError(f"solve mode must be one of {SOLVE_MODES}, got {v!r}")
    return v


def parse_solve_source(v) -> str:
    v = (str(v) if v else "jpg").strip().lower()
    if v not in SOLVE_SOURCES:
        raise ValueError(f"solve source must be one of {SOLVE_SOURCES}, got {v!r}")
    return v


_DATA_HOME: Path | None = None
HOME_NOTE = "folder.txt"      # in each home entry: the photo folder it belongs to, for people


def set_data_home(path: str | Path | None) -> None:
    """Turn the data home on (add-on mode: ``facet serve --addon`` sets it once at start) or off (None). Process
    wide: one process is one mode."""
    global _DATA_HOME
    _DATA_HOME = Path(path) if path else None


def data_home() -> Path | None:
    return _DATA_HOME


def _norm_folder(folder: Path) -> Path:
    folder = Path(folder)
    if str(folder).startswith(("\\\\", "//")):
        return folder
    try:
        return folder.resolve()
    except OSError:
        return folder


def home_dir(folder: Path) -> Path | None:
    """The data-home entry of a photo folder (not created), or None without a data home."""
    if _DATA_HOME is None:
        return None
    f = _norm_folder(folder)
    key = sha256(os.path.normcase(str(f)).replace("\\", "/").rstrip("/").encode("utf-8")).hexdigest()[:12]
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", f.name)[:40].strip("._") or "folder"
    return _DATA_HOME / "folders" / f"{name}-{key}"


def _home_entry(folder: Path) -> Path:
    """The home entry of ``folder``, created, with its ``folder.txt``."""
    h = home_dir(folder)
    if h is None:
        raise RuntimeError("no data home set")
    h.mkdir(parents=True, exist_ok=True)
    note = h / HOME_NOTE
    if not note.is_file():
        note.write_text(str(_norm_folder(folder)).replace("\\", "/") + "\n", encoding="utf-8")
    return h


def config_target(folder: Path) -> Path:
    """Where a folder's setup is written: its data-home entry (created) in add-on mode, else beside the photos;
    always ``astro-id.toml``."""
    if _DATA_HOME is None:
        return Path(folder) / CONFIG_NAME
    return _home_entry(folder) / CONFIG_NAME


def target_file(folder: Path) -> Path:
    """Where the folder's next save goes (:func:`config_target`), without creating anything: the panel's Folder
    info line names it, so a first save that moves an older ``astro-id.json`` on never leaves the line stale
    (B-P25)."""
    h = home_dir(folder)
    return (h if h is not None else Path(folder)) / CONFIG_NAME


def report_dir(folder: Path) -> Path | None:
    """Where the report of a folder's photos goes in add-on mode (its home entry, created); None otherwise (the
    caller uses its overlay folder)."""
    return _home_entry(folder) if _DATA_HOME is not None else None


def _in_dir(d: Path) -> Path | None:
    """``astro-id.toml`` in ``d``, else ``astro-id.json`` (0.13.0: the TOML always wins; a JSON newer than it, an
    older astro-id still writing, is logged)."""
    try:
        t, j = d / CONFIG_NAME, d / LEGACY_NAME
        if t.is_file():
            try:
                if j.is_file() and j.stat().st_mtime > t.stat().st_mtime + 1:
                    log.warning("%s is newer than %s, which is the one read (an older astro-id wrote it?)", j, t.name)
            except OSError:
                pass
            return t
        return j if j.is_file() else None
    except OSError:
        return None


def find_config(folder: Path) -> Path | None:
    """The folder's setup file, or None: with a data home, its home entry first; then the file in `folder` itself
    (read only in add-on mode). In each place ``astro-id.toml`` before ``astro-id.json``. Parent folders are never
    searched: a folder's settings (site, clock offset, ...) live with that folder, so a file higher up never applies
    to it by surprise."""
    h = home_dir(folder)
    if h is not None:
        c = _in_dir(h)
        if c is not None:
            return c
    folder = folder.resolve() if not str(folder).startswith("\\\\") else folder
    return _in_dir(folder)


def read_config(path: Path | None) -> dict:
    """The setup file as the flat dict (``folderfile``); raises OSError / ValueError when it cannot be read."""
    if path is None:
        return {}
    text = Path(path).read_text(encoding="utf-8")
    if Path(path).suffix.lower() == ".toml":
        from .folderfile import from_toml

        return from_toml(text)
    d = json.loads(text)
    return d if isinstance(d, dict) else {}


def load_config(path: Path | None) -> dict:
    """The setup file as the flat dict; {} when absent or unreadable (a damaged file is logged; ``write_config``
    refuses to overwrite it, so a typo in a hand edit is never lost to a save)."""
    try:
        return read_config(path)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        log.warning("%s cannot be read: %s", path, exc)
        return {}


def config_problem(path: Path | None) -> str | None:
    """Why the setup file cannot be read (with the TOML line), or None."""
    if path is None:
        return None
    try:
        read_config(path)
        return None
    except FileNotFoundError:
        return None
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        return f"{Path(path).name} cannot be read: {exc}"[:240]


def _drop_none(v):
    if isinstance(v, dict):
        return {k: _drop_none(x) for k, x in v.items() if x is not None}
    if isinstance(v, list):
        return [_drop_none(x) for x in v if x is not None]
    return v


def write_config(target: Path, cfg: dict) -> Path:
    """Write ``cfg`` as ``astro-id.toml`` in ``target``'s folder (``target`` may name the older JSON). Refuses (raises
    ValueError) when the TOML there cannot be read, so a hand edit with a typo is not overwritten. After the write, an
    ``astro-id.json`` in the same folder is renamed to ``astro-id.json.bak`` (never over an existing .bak; a failed
    rename is logged, the TOML wins anyway). Returns the path written."""
    from .folderfile import to_toml
    from .fileio import write_atomic

    target = Path(target).with_name(CONFIG_NAME)
    with _WRITE_LOCK:
        if target.is_file():
            bad = config_problem(target)
            if bad:
                raise ValueError(f"{bad}; fix the file (or delete it), then save again")
        write_atomic(target, to_toml(_drop_none(cfg)))
        old, bak = target.with_name(LEGACY_NAME), target.with_name(LEGACY_NAME + ".bak")
        try:
            if old.is_file() and not bak.exists():
                os.replace(old, bak)
        except OSError as exc:
            log.warning("%s not renamed to %s: %s", old, bak.name, exc)
    return target


def update_config(folder: Path, change) -> Path:
    """Read the folder's setup (its own file, the data-home entry first), apply ``change(dict)`` and write it to
    ``config_target``; the whole read, change and write holds ``_WRITE_LOCK`` (review 2026-12-20: the page's
    autosave and ``api/photo-info`` must not lose each other's change)."""
    with _WRITE_LOCK:
        found = find_config(Path(folder))
        problem = config_problem(found)
        if problem:
            raise ValueError(f"{problem}; fix the file (or delete it), then save again")
        new = dict(load_config(found))
        change(new)
        return write_config(config_target(Path(folder)), new)


def parse_site(text: str) -> Site:
    """'lat,lon[,elev_m]' -> Site; no elevation = 0 m (0.13.2: never looked up online)."""
    parts = [p.strip() for p in str(text).split(",") if p.strip()]
    if len(parts) not in (2, 3):
        raise ValueError(f"--site expects lat,lon[,elev_m], got {text!r}")
    lat, lon = float(parts[0]), float(parts[1])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError(f"site out of range: {text!r}")
    if len(parts) == 3:
        return Site(lat, lon, float(parts[2]))
    return Site(lat, lon, 0.0, elev_known=False)


def site_from_dict(d: dict | None) -> Site | None:
    if not d or "lat" not in d or "lon" not in d:
        return None
    e = d.get("elev_m")
    known = e not in (None, "")
    return Site(float(d["lat"]), float(d["lon"]), float(e) if known else 0.0, d.get("name"), elev_known=known)


_TZ_CACHE: dict[tuple[float, float], str | None] = {}


def infer_timezone(lat: float, lon: float) -> str | None:
    """IANA zone name for a coordinate (timezonefinder, offline); None if unavailable."""
    key = (round(lat, 2), round(lon, 2))
    if key not in _TZ_CACHE:
        try:
            from timezonefinder import TimezoneFinder

            _TZ_CACHE[key] = TimezoneFinder().timezone_at(lat=lat, lng=lon)
        except Exception as exc:
            log.warning("could not infer timezone for %.4f,%.4f: %s", lat, lon, exc)
            _TZ_CACHE[key] = None
    return _TZ_CACHE[key]


def parse_naive_or_aware(text: str) -> datetime:
    """ISO-8601 (a ``T`` or a space, ``Z`` allowed); naive when it has no offset. A date alone is refused (0.13.2:
    a date is not a time)."""
    s = str(text).strip()
    try:
        if not re.search(r"\d[T ]\d", s):
            raise ValueError
        return datetime.fromisoformat(s.replace(" ", "T", 1).replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"--time expects ISO-8601 like 2026-11-07T20:34:00-08:00, got {text!r}") from None


def parse_time_flag(text: str, tz_name: str | None) -> datetime:
    """ISO-8601 with offset, or naive + timezone name (else system local) -> aware datetime."""
    t = parse_naive_or_aware(text)
    if t.tzinfo is None:
        if tz_name and get_tz(tz_name) is None:
            raise ValueError(f"unknown timezone {tz_name!r}")
        t = localize(t, get_tz(tz_name))
    return t


def _hint_site(text: str | None) -> Site | None:
    """A site hint ("lat,lon[,elev]", Facet's GPS): never looked up online (a position read from a photo or a
    library is not sent out by itself); no elevation = 0 m."""
    return parse_site(text) if text else None


def _site_of(d) -> Site | None:
    try:
        return site_from_dict(d) if isinstance(d, dict) else None
    except (TypeError, ValueError):
        return None


def _gps_site(g) -> Site | None:
    if isinstance(g, (list, tuple)) and len(g) >= 2:
        known = len(g) > 2 and g[2] is not None
        return Site(float(g[0]), float(g[1]), float(g[2]) if known else 0.0, elev_known=known)
    return None


def resolve(folder: Path, offset_flag: str | None, tol_flag: str | None, site_flag: str | None,
            time_flag: str | None = None, tz_flag: str | None = None, policy_flags: dict | None = None,
            solve_source_flag: str | None = None, solve_mode_flag: str | None = None, *,
            photo: Path | None = None, exif=None, hint_time: str | None = None,
            hint_site: str | None = None) -> FrameConfig:
    """Flags override the folder's own setup file. With ``photo`` (0.13.0) the per-photo layers apply too, one rule
    (docs/GUIDE.md "Time and place", CONTRACT ``time_rule``):

    - time: ``--time`` > the photo's own file > the folder file's ``[photos]`` > a hint (Facet's corrected date) >
      XMP time (only when it is not the camera's own) > camera time + clock offset (the photo's own ``clock_offset`` >
      ``--offset``, the folder's correction > the folder file's) > camera time as is; later, in the pipeline: dated from the planets > PC clock
    - site: ``--site`` > photo file > ``[photos]`` > hint (Facet's GPS) > XMP GPS > the photo's EXIF GPS (``exif.gps``)
      > folder site > none
    - zone (0.13.2, review 2026-12-21: one zone per photo, decided first, used for every wall time of it: its set
      time, ``[photos]``, Facet's date, an XMP time, the EXIF time): the set time's own offset > ``--timezone`` > photo
      file / ``[photos]`` ``timezone`` > EXIF OffsetTimeOriginal / OffsetTime (the camera's own record) >
      the folder's ``timezone`` (the zone the camera clock was set to) > the XMP copy's zone > the site's zone > this
      PC. ``zone_rule`` names the one used.

    Elevation is never looked up online (0.13.2): a site without one is at 0 m.
    """
    from . import photoinfo

    cpath = find_config(folder)
    cfg = load_config(cpath)
    policy = make_policy(cfg.get("tag_policy"), **(policy_flags or {}))
    lays = photoinfo.layers(photo, cfg) if photo is not None else []
    xmp = photoinfo.read_xmp(photo) if photo is not None else None
    exif_dt = getattr(exif, "datetime_original", None)
    tol = parse_tolerance(tol_flag) if tol_flag is not None else float(cfg.get("time_tolerance_min", DEFAULT_TOLERANCE_MIN))

    # ---- site
    site, site_rule = None, None
    if site_flag:
        site, site_rule = parse_site(site_flag), "flag"
    else:
        srule, sl = photoinfo.first(lays, "site")
        if srule and _site_of(sl.get("site")):
            site, site_rule = _site_of(sl["site"]), srule
        elif hint_site:
            site, site_rule = _hint_site(hint_site), "hint"
        elif xmp is not None and xmp.gps:
            site, site_rule = _gps_site(xmp.gps), "xmp"
        elif photo is not None and getattr(exif, "gps", None):
            site, site_rule = _gps_site(exif.gps), "exif_gps"
        elif _site_of(cfg.get("site")):
            site, site_rule = _site_of(cfg.get("site")), "folder"

    # ---- the set time, if any (read before the zone: an offset it carries is its zone)
    trule, tl = photoinfo.first(lays, "time", "clock_offset")
    set_text, time_rule, set_time = None, None, None
    if time_flag:
        set_text, time_rule = time_flag, "flag"
    elif trule and tl.get("time") not in (None, ""):
        set_text, time_rule = str(tl["time"]), trule
    elif trule:
        time_rule = trule
    elif hint_time:
        set_text, time_rule = hint_time, "hint"
    elif xmp is not None and photoinfo.xmp_real_time(xmp.time, exif_dt, xmp.date_set):
        set_time, time_rule = xmp.time, "xmp"
    if set_text is not None:
        set_time = parse_naive_or_aware(set_text)

    # ---- zone: one per photo
    zrule, zl = photoinfo.first(lays, "timezone")
    exif_zone = getattr(exif, "utc_offset", None)
    xmp_zone = photoinfo.xmp_zone(xmp.time if xmp else None, exif_dt, xmp.date_set if xmp else False)
    fixed = None   # a fixed UTC offset used as the zone (rules "time", "exif", "xmp")
    if set_time is not None and set_time.tzinfo is not None:
        tz_name, zone_rule, fixed = None, "time", set_time.utcoffset()   # a time with its own offset is that instant
    elif tz_flag and tz_flag != cfg.get("timezone"):
        tz_name, zone_rule = tz_flag, "flag"
    elif zrule:
        tz_name, zone_rule = str(zl["timezone"]), zrule
    elif exif_zone is not None:
        tz_name, zone_rule, fixed = None, "exif", exif_zone
    elif tz_flag or cfg.get("timezone"):
        # the page sends the folder's own zone as the flag (gui-tester 2026-12-20): that is the folder's rule
        tz_name, zone_rule = tz_flag or cfg.get("timezone"), "folder"
    elif xmp_zone is not None:
        tz_name, zone_rule, fixed = None, "xmp", xmp_zone
    else:
        tz_name = infer_timezone(site.lat, site.lon) if site else None
        zone_rule = "site" if tz_name else None
    if tz_name and get_tz(tz_name) is None:
        if zone_rule == "flag":
            raise ValueError(f"unknown timezone {tz_name!r}")
        # a typo in a hand-edited file: said once, and the photo falls back to the site's zone or this PC's
        log.warning("unknown timezone %r (%s): ignored", tz_name, zone_rule)
        tz_name = infer_timezone(site.lat, site.lon) if site else None
        zone_rule = "site" if tz_name else None
    if fixed is not None:
        from datetime import timezone as _tz

        zone = _tz(fixed)
        tz_name = None
    else:
        zone = get_tz(tz_name)
    timezone_set = zone_rule in ("flag", "photo_file", "folder_photo", "folder")

    # ---- time
    t_over, offset_txt, photo_offset, time_source = None, None, False, None
    note_at = None    # the wall time the DST check is about (a set time; the EXIF path checks in the pipeline)
    if set_time is not None:
        note_at = set_time if set_time.tzinfo is None else None
        t_over = localize(set_time, zone) if set_time.tzinfo is None else set_time
    elif trule and time_rule == trule:
        offset_txt, photo_offset, time_source = str(tl["clock_offset"]), True, "config"
    if offset_flag is not None and not photo_offset:
        # --offset (and the panel's offset) is the folder's correction: a photo's own clock_offset still wins
        offset_txt = offset_flag
    elif offset_txt is None:
        offset_txt = cfg.get("clock_offset")
    have_offset = offset_txt is not None and str(offset_txt).strip() != ""
    offset = parse_offset(offset_txt) if have_offset else timedelta(0)
    if time_source is None:
        # a config file that states a clock_offset (even blank = camera clock is right) counts as config
        time_source = "facet" if t_over is not None else (
            "config" if (offset_flag is not None or "clock_offset" in cfg) else "exif")
    if time_rule is None and t_over is None:
        time_rule = "exif_offset" if time_source == "config" else "exif"
    if offset_flag is not None and t_over is None and not photo_offset:
        time_rule = "exif_offset"
    clock_note = None
    if t_over is None and getattr(exif, "edit_time", False) and not photo_offset:
        # only EXIF DateTime (306), when the file was last changed: no camera clock, so the folder's correction does not
        # apply and the time is never confirmed. A clock_offset stated for this one photo is the user's word on it.
        offset, time_source, time_rule, clock_note = timedelta(0), "exif", "exif", "edit_time"
    if t_over is None and exif_dt is not None and fixed is None and not (exif_zone is not None and not timezone_set):
        note_at = exif_dt + offset
    zone_note = dst_note(note_at, zone) if note_at is not None else None
    zone_warning = None
    if zone_note:
        used = localize(note_at, zone)
        zone_warning = DST_WORDS[zone_note].format(t=f"{note_at:%Y-%m-%d %H:%M}", zone=tz_name,
                                                   used=f"{used:%H:%M%z}")
    photo_entry_notes = photoinfo.first(lays, "notes")[1].get("notes")
    return FrameConfig(
        offset=offset,
        clock_note=clock_note,
        tolerance_min=tol,
        timezone=tz_name,
        site=site,
        time_source=time_source,
        config_path=cpath,
        time_override=t_over,
        policy=policy,
        solve_source=parse_solve_source(solve_source_flag or cfg.get("solve_source")),
        solve_mode=parse_solve_mode(solve_mode_flag or cfg.get("solve_mode")),
        timezone_set=timezone_set,
        clock_camera=None if photo_offset else clock_camera_of(cfg),
        time_rule=time_rule,
        site_rule=site_rule,
        zone_rule=zone_rule,
        notes=str(photo_entry_notes)[:2000] if photo_entry_notes not in (None, "") else None,
        photo_offset=photo_offset,
        xmp_zone=xmp_zone if zone_rule == "xmp" else None,
        zone_note=zone_note,
        zone_warning=zone_warning,
        share_site=cfg.get("share_site") is True,
    )
