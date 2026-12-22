"""Astro session: time preview, solve-with-overrides and JSON-lines progress, as library functions.

A session is a set of photo paths plus the user's confirmed choices (clock offset, time tolerance, solve source,
site, timezone, cull rule). Nothing here knows about a photo library: per-photo facts a library holds (a GPS
position set on the photo, a manually corrected capture time) come in as ``hints``; results go out as plain dicts
through ``emit``. The ``astro-id session`` command wraps these for a caller that spawns a process; a sidecar web UI
or sync layer imports them directly.

Precedence (most specific first; the per-photo part is ``config.resolve``, 0.13.0):
- time:     the photo's own astro-id.toml > the folder file's [photos] > hint time (that photo's true local time) >
            XMP time > camera EXIF + offset (session > the folder file) > EXIF as is
- site:     the photo's own file > [photos] > hint site (that photo) or session ``site`` > XMP GPS > EXIF GPS >
            the folder file's ``site`` > none
- timezone: session ``tz`` > the photo's ``timezone`` > (see config.resolve) > system zone
- tolerance, solve source, cull rule: session > the folder file > default
"""
from __future__ import annotations

import logging
import math
import os
import time
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Callable

from . import config as cfgmod
from .imageio import RAW_EXT, collect, raw_twin, read_exif
from .timeutil import format_offset, get_tz, iso, parse_offset, parse_tolerance, true_time

log = logging.getLogger("astro_id")

SESSION_VERSION = 1
SAVED_KEYS = ("clock_offset", "time_tolerance_min", "timezone")


@dataclass
class SessionOptions:
    offset: str | None = None              # camera clock offset, e.g. "+2559d11h08m"; None = astro-id.toml
    tolerance_min: float | None = None     # +- minutes; None = astro-id.toml, else 15
    source: str | None = None              # "jpg" | "raw" | "auto"; None = astro-id.toml, else jpg
    solve_mode: str | None = None          # "full" | "fast" | "coarse_fine"; None = astro-id.toml, else full
    site: str | None = None                # "lat,lon[,elev_m]" for photos without their own position
    tz: str | None = None                  # IANA zone of the camera-local time
    min_confidence: int = 65
    hints: dict = field(default_factory=dict)   # {path: {"site": "lat,lon[,elev]" | None, "time": ISO | None}}
    cull: dict | None = None               # cull rule (see cull.py); None = astro-id.toml "cull", else default
    overlay_dir: str | None = None
    no_overlay: bool = False
    no_fallback: bool = False
    no_quality: bool = False
    overlay_scores: bool = False
    overlay_lines: bool = True
    stack_mode: str | None = None
    stack_gap: float | None = None
    extra_flags: list = field(default_factory=list)   # further `astro-id solve` flags (tag policy...)
    include_results: bool = False          # put the full frame result in each "photo" event
    no_report: bool = False                # write no astro-id-report.csv (standalone panel: nothing beside the photos
                                           # until the user exports, finding W01)

    def validate(self) -> None:
        """Raise ValueError for a bad override (the CLI maps it to exit 2)."""
        if self.offset is not None and str(self.offset).strip():
            parse_offset(self.offset)
        if self.tolerance_min is not None and float(self.tolerance_min) < 0:
            raise ValueError("tolerance must be >= 0 minutes")
        if self.source is not None:
            cfgmod.parse_solve_source(self.source)
        if self.solve_mode is not None:
            cfgmod.parse_solve_mode(self.solve_mode)
        if self.site:
            cfgmod.parse_site(self.site)
        if self.tz and get_tz(self.tz) is None:
            raise ValueError(f"unknown timezone {self.tz!r}")
        for p, h in (self.hints or {}).items():
            if h and h.get("site"):
                cfgmod.parse_site(h["site"])
            if h and h.get("time"):
                cfgmod.parse_time_flag(h["time"], self.tz or "UTC")
        if self.cull is not None:
            from .cull import validate_rule

            errs = validate_rule(self.cull)
            if errs:
                raise ValueError("; ".join(errs))


def _hint(opts: SessionOptions, path: str) -> dict:
    h = opts.hints.get(path) or opts.hints.get(str(Path(path))) or {}
    return {"site": h.get("site") or None, "time": h.get("time") or None}


def _site_dict(text: str | None) -> dict | None:
    if not text:
        return None
    parts = [float(p) for p in str(text).split(",") if p.strip()]
    return {"lat": parts[0], "lon": parts[1], "elev_m": parts[2] if len(parts) > 2 else None}


# ------------------------------------------------------------------ preview ---

def preview_one(path: str, opts: SessionOptions) -> dict:
    """What a solve of ``path`` would use, without solving (fast: EXIF + astro-id.toml only)."""
    p = Path(path)
    out: dict = {"path": path, "camera_time": None, "offset": None, "offset_source": None, "true_time": None,
                 "window_start": None, "window_end": None, "tolerance_min": None, "time_source": None,
                 "timezone": None, "tz_source": None, "site": None, "site_source": "none", "raw_companion": None,
                 "solve_source": None, "config": None, "warnings": [], "error": None}
    try:
        cpath = cfgmod.find_config(p.parent)
        cfg = cfgmod.load_config(cpath)
        out["config"] = str(cpath).replace("\\", "/") if cpath else None
        hint = _hint(opts, path)
        exif = read_exif(p)
        # 0.13.0: one rule with the solve (config.resolve): the photo's own file, [photos], hints, XMP, EXIF GPS
        fc = cfgmod.resolve(p.parent, opts.offset, None if opts.tolerance_min is None else f"{float(opts.tolerance_min):g}m",
                            None, None, opts.tz, None, photo=p, exif=exif, hint_time=hint["time"],
                            hint_site=hint["site"] or opts.site)
        import dataclasses as _dc

        if fc.clock_camera and not fc.photo_offset and fc.time_override is None and fc.offset \
                and fc.time_source == "config" and not cfgmod.same_camera(exif.camera, fc.clock_camera):
            fc = _dc.replace(fc, offset=timedelta(0), time_source="exif", time_rule="exif")
        if fc.site is not None:
            out["site"] = {"lat": fc.site.lat, "lon": fc.site.lon, "elev_m": fc.site.elev_m, "name": fc.site.name}
            out["site_source"] = {"folder": "config", "hint": "photo" if hint["site"] else "session",
                                  "exif_gps": "photo"}.get(fc.site_rule, fc.site_rule)
        else:
            out["warnings"].append("no site: altitude checks are skipped and planets cannot be ruled out by horizon (positions from the geocentre)")
        out["site_rule"], out["time_rule"] = fc.site_rule, fc.time_rule
        out["timezone"] = fc.timezone
        out["tz_source"] = {"flag": "session", "folder": "config", None: "system"}.get(fc.zone_rule, fc.zone_rule)
        tol = float(fc.tolerance_min)
        out["tolerance_min"] = int(tol) if tol.is_integer() else tol
        if fc.time_source == "config":
            out["offset_source"] = "session" if opts.offset is not None else "photo" if fc.photo_offset else "config"
            out["offset"] = format_offset(fc.offset)
        if exif.datetime_original and fc.clock_note != "edit_time":
            out["camera_time"] = exif.datetime_original.isoformat()
        if fc.time_override is not None:
            t = fc.time_override
            out["time_source"] = "facet"
        elif exif.datetime_original is not None:
            utc = exif.utc_offset if exif.utc_offset is not None else fc.xmp_zone
            t = true_time(exif.datetime_original, fc.offset, fc.timezone, utc, fc.timezone_set)
            out["time_source"] = fc.time_source
            if fc.clock_note == "edit_time":
                out["warnings"].append("no capture time, only the time the file was last changed: used unconfirmed "
                                       "(Sun, Moon, planets held, not tagged)")
            elif fc.time_source == "exif":
                out["warnings"].append("no clock offset: EXIF time used as is (Sun, Moon, planets held, not tagged)")
        else:
            t = None
            out["time_source"] = "clock"   # 0.12.8: no photo time, the current clock would be used
            out["warnings"].append("no EXIF capture time")
        if t is not None:
            out["true_time"] = iso(t)
            if out["timezone"] is None and fc.zone_rule in ("time", "exif", "xmp"):
                z = t.strftime("%z")
                out["timezone"] = f"{z[:3]}:{z[3:]}"   # 0.13.2: a fixed offset used as the zone
            if fc.zone_warning:
                out["warnings"].append(fc.zone_warning)
            out["window_start"] = iso(t - timedelta(minutes=tol))
            out["window_end"] = iso(t + timedelta(minutes=tol))
        # solve source
        want = cfgmod.parse_solve_source(opts.source or cfg.get("solve_source"))
        twin = None if p.suffix.lower() in RAW_EXT else raw_twin(p)
        out["raw_companion"] = str(twin).replace("\\", "/") if twin else None
        if p.suffix.lower() in RAW_EXT:
            out["solve_source"] = "raw"
        elif want == "jpg" or twin is None:
            out["solve_source"] = "jpg"
            if want == "raw" and twin is None:
                out["warnings"].append("solve source raw requested but there is no RAW companion: the JPG is solved")
        else:
            out["solve_source"] = "raw"
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"[:200]
    return out


def time_preview(paths: list[str], opts: SessionOptions, emit: Callable[[dict], None] | None = None) -> list[dict]:
    """Preview every path; ``emit`` (optional) receives start / preview / done events."""
    t0 = time.time()
    if emit:
        emit({"event": "start", "mode": "preview", "total": len(paths), "session": SESSION_VERSION})
    out = []
    for i, p in enumerate(paths):
        r = preview_one(p, opts)
        out.append(r)
        if emit:
            emit({"event": "preview", "index": i, **r})
    if emit:
        emit({"event": "done", "mode": "preview", "total": len(paths),
              "errors": sum(1 for r in out if r["error"]), "elapsed_s": round(time.time() - t0, 1)})
    return out


# -------------------------------------------------------------- folder config ---

def save_folder_config(folders: list[str], opts: SessionOptions, extra: dict | None = None) -> list[str]:
    """Write the session's offset / tolerance / timezone (+ ``extra`` keys; a None value removes that key) into
    each folder's own setup file (``astro-id.toml``, 0.13.0; an older ``astro-id.json`` seeds it and becomes .bak).

    An existing file in the folder is merged (other keys kept); a folder without one gets a new file. Parent
    folders are never read (``find_config`` looks in the folder only). With a data home (add-on mode) the file is
    written to the folder's home entry (``config.config_target``), never beside the photos; an existing
    astro-id.json beside the photos seeds it and is left as it is."""
    written = []
    for folder in sorted({str(Path(f)) for f in folders}):
        with cfgmod._WRITE_LOCK:   # the read, merge and write as one (review 2026-12-20)
            d = Path(folder)
            target = cfgmod.config_target(d)
            base = cfgmod.load_config(cfgmod.find_config(d))
            new = dict(base)
            if opts.offset is not None:
                new["clock_offset"] = format_offset(parse_offset(opts.offset)) if str(opts.offset).strip() else ""
            if opts.tolerance_min is not None:
                tol = float(opts.tolerance_min)
                new["time_tolerance_min"] = int(tol) if tol.is_integer() else tol
            if opts.tz:
                new["timezone"] = opts.tz
            if opts.source in ("jpg", "raw", "auto"):
                new["solve_source"] = opts.source
            if opts.solve_mode:
                new["solve_mode"] = cfgmod.parse_solve_mode(opts.solve_mode)
            for k, v in (extra or {}).items():   # panel settings kept per folder (labeled_copies, sky_labels)
                if v is None:
                    new.pop(k, None)             # None removes a key (e.g. the older "overlay", now "labeled_copies")
                else:
                    new[k] = v
            if target.is_file() and new == cfgmod.load_config(target):
                continue
            problem = cfgmod.config_problem(cfgmod.find_config(d))
            if problem:      # a hand edit with a typo is never overwritten (write_config refuses too)
                raise ValueError(f"{problem}; fix the file (or delete it), then save again")
            written.append(str(cfgmod.write_config(target, new)).replace("\\", "/"))
    return written


# --------------------------------------------------------------------- solve ---

def _solve_args(target: Path, opts: SessionOptions, site: str | None, time_hint: str | None):
    from .batch import solve_args

    # 0.12.15 (gui-tester): "--offset -9h41m" made argparse read the value as a flag (exit 2, "bad session option: 2");
    # values that may start with "-" (offset, a southern or western site, a time) go as --flag=value
    argv = ["solve", str(target), "--min-confidence", str(int(opts.min_confidence))]
    if opts.offset is not None:
        argv.append(f"--offset={opts.offset}")
    if opts.tolerance_min is not None:
        argv += ["--time-tolerance", f"{float(opts.tolerance_min):g}m"]
    if opts.source:
        argv += ["--solve-source", opts.source]
    if opts.solve_mode:
        argv += ["--solve-mode", cfgmod.parse_solve_mode(opts.solve_mode)]
    # 0.13.0: a photo's hint (Facet's GPS and corrected date, or the session's site) is its own rank, below the photo's
    # astro-id.toml and the folder file's [photos] (config.resolve), never a flag that would beat them
    if site:
        argv.append(f"--hint-site={site}")
    if opts.tz:
        argv += ["--timezone", opts.tz]
    if time_hint:
        argv.append(f"--hint-time={time_hint}")
    if opts.overlay_dir:
        argv += ["--overlay-dir", opts.overlay_dir]
    for flag, on in (("--no-overlay", opts.no_overlay), ("--no-fallback", opts.no_fallback),
                     ("--no-quality", opts.no_quality), ("--overlay-scores", opts.overlay_scores),
                     ("--no-overlay-lines", not opts.overlay_lines)):
        if on:
            argv.append(flag)
    if opts.stack_mode:
        argv += ["--stack-mode", opts.stack_mode]
    if opts.stack_gap is not None:
        argv += ["--stack-gap", str(opts.stack_gap)]
    argv += [str(x) for x in opts.extra_flags]
    args = solve_args(argv)
    args.no_report = bool(opts.no_report)
    return args


def plan_jobs(paths: list[str], opts: SessionOptions) -> list[dict]:
    """Group the photos into engine runs: one per (folder, site) for photos without their own time (so a
    stacking sequence stays together), one per photo with a hint time. Each job: {folder, site, time, files,
    requested} where ``files`` are the images solved (a RAW maps to its same-stem JPG) and ``requested`` the
    caller's paths in the same order."""
    groups: dict = {}
    jobs = []
    for p in paths:
        h = _hint(opts, p)
        site = h["site"] or opts.site
        f = collect(Path(p))[0] if Path(p).exists() else Path(p)
        if h["time"]:
            jobs.append({"folder": str(Path(p).parent), "site": site, "time": h["time"], "files": [f], "requested": [p]})
        else:
            g = groups.setdefault((str(Path(p).parent), site), {"folder": str(Path(p).parent), "site": site,
                                                                "time": None, "files": [], "requested": []})
            g["files"].append(f)
            g["requested"].append(p)
    return list(groups.values()) + jobs


def _status(fr: dict) -> str:
    if fr.get("solver") == "stack-copy":
        return "stack-copy"
    return "solved" if fr.get("solved") else "failed"


def photo_event(path: str, index: int, fr: dict, opts: SessionOptions) -> dict:
    n = sum(1 for o in fr.get("objects") or []
            if o.get("taggable", True) is not False and (o.get("confidence") or 0) >= opts.min_confidence)
    ev = {"event": "photo", "index": index, "path": path, "file": fr.get("file"), "status": _status(fr),
          "objects": n, "grade": fr.get("grade"), "stars": fr.get("stars"), "rms_px": fr.get("rms_px"),
          "solve_source": fr.get("solve_source"), "stack_of": fr.get("stack_of"), "true_time": fr.get("true_time"),
          "time_source": fr.get("time_source"), "tolerance_min": fr.get("time_tolerance_min"),
          "best_fit_time": fr.get("best_fit_time"), "best_fit_delta_min": fr.get("best_fit_delta_min"),
          "time_flag": fr.get("time_flag"), "time_hint": fr.get("time_hint"), "quality": fr.get("quality"),
          "overlay": fr.get("overlay"),
          "error": fr.get("error")}
    if opts.include_results:
        ev["result"] = fr
    return ev


def time_summary(results: list[dict], tolerance_min: float | None) -> dict:
    """How well the session's time is pinned: best-fit (Moon) frames and a suggested tighter tolerance."""
    deltas = [r["best_fit_delta_min"] for r in results if isinstance(r.get("best_fit_delta_min"), (int, float))]
    tols = [r["time_tolerance_min"] for r in results if isinstance(r.get("time_tolerance_min"), (int, float))]
    tol = tolerance_min if tolerance_min is not None else (max(tols) if tols else None)
    out = {"tolerance_min": tol, "best_fit_frames": len(deltas), "max_abs_delta_min": None,
           "suggest_tolerance_min": None, "outside_tolerance": sum(1 for r in results if r.get("time_flag"))}
    if deltas:
        m = max(abs(d) for d in deltas)
        out["max_abs_delta_min"] = round(m, 1)
        sug = int(math.ceil(m + 2))   # 2 min of slack over the worst observed best-fit offset
        if tol is None or sug < tol:
            out["suggest_tolerance_min"] = sug
    return out


MOON_FIT_UNCERTAINTY_MIN = 2.0  # moon_best_fit_time: 1 min grid plus the disc centre's error
FOLDER_CLOCK_FLOOR_MIN = 5.0  # an estimate this close to the centre is never an outlier
FOLDER_CLOCK_K = 3.0  # ... beyond this many sigmas (its own, or the folder's scatter) it is


def _one_camera(results: list[dict]) -> list[dict]:
    """0.12.19 (B-E9): the frames one clock is fitted from. A frame the folder offset was not applied to (another
    camera, or none named: frame ``clock.note``) is relative to no offset and is left out; of the rest, only the camera
    with the most frames that pin the time (ties: by name), so one camera's fit never stands for another's. The panel's
    Auto (``facet.serve._fit_frames``) narrows to the folder's ``clock_camera`` first."""
    ok = [fr for fr in results if isinstance(fr, dict)
          and (fr.get("clock") or {}).get("note") not in ("other_camera", "camera_unknown", "edit_time")]

    def pins(fr):
        pf = fr.get("planet_fit")
        return bool(fr.get("solved") and fr.get("solver") != "stack-copy" and fr.get("time_source") not in ("facet", "sky")
                    and ((isinstance(pf, dict) and pf.get("clear") and isinstance(pf.get("delta_min"), (int, float)))
                         or isinstance(fr.get("best_fit_delta_min"), (int, float))))
    count: dict = {}
    for fr in ok:
        if pins(fr):
            count[fr.get("camera") or ""] = count.get(fr.get("camera") or "", 0) + 1
    if len(count) < 2:
        return ok
    cam = sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    return [fr for fr in ok if (fr.get("camera") or "") == cam]


def folder_clock(results: list[dict]) -> dict | None:
    """One clock offset for a folder from every frame's clock evidence (owner 2026-12-14): photos of one folder
    share a date and site, so their planet fits (``planet_fit``, clear ones only, with their own uncertainty) and
    Moon best fits (``best_fit_delta_min``, MOON_FIT_UNCERTAINTY_MIN) estimate the same clock error. Like
    ``facet.serve.time_fit`` (the median of the Moon fits) it centres on the median of the frames' fits; an estimate further than max(K sigma, K x the scaled MAD, FOLDER_CLOCK_FLOOR_MIN) is
    rejected, and the rest are averaged by inverse variance. The uncertainty is at least FOLDER_CLOCK_FLOOR_MIN and
    the smallest kept fit's own; ``confident`` needs 2 photos. ``delta_min`` is to be added to the offset the
    solve used. None without evidence. Stack copies, photos with a set time (``facet``) and photos dated by their
    planets (``sky``, planetdate) are left out."""
    est = []  # (delta, sigma, body, file)
    results = _one_camera(results)
    for fr in results:
        if not isinstance(fr, dict) or not fr.get("solved") or fr.get("solver") == "stack-copy" \
                or fr.get("time_source") in ("facet", "sky"):  # a set time, or a date the planets gave
            continue
        name = Path(str(fr.get("file") or "")).name
        pf = fr.get("planet_fit")
        if isinstance(pf, dict) and pf.get("clear") and isinstance(pf.get("delta_min"), (int, float)):
            est.append((float(pf["delta_min"]), max(float(pf.get("uncertainty_min") or 0), 1.0), pf.get("body"), name))
        d = fr.get("best_fit_delta_min")
        if isinstance(d, (int, float)):
            est.append((float(d), MOON_FIT_UNCERTAINTY_MIN, "Moon", name))
    if not est:
        return None
    import numpy as np

    d = np.array([e[0] for e in est])
    s = np.array([e[1] for e in est])
    w = 1.0 / s ** 2
    centre = float(np.median(d))  # unweighted: one confident wrong fit must not set the centre
    mad = 1.4826 * float(np.median(np.abs(d - centre))) if len(d) > 2 else 0.0
    keep = np.abs(d - centre) <= np.maximum(FOLDER_CLOCK_K * np.maximum(s, mad), FOLDER_CLOCK_FLOOR_MIN)
    dk, wk = d[keep], w[keep]
    mean = float(np.sum(wk * dk) / np.sum(wk))
    formal = float(np.sqrt(1.0 / np.sum(wk)))
    scatter = float(np.std(dk, ddof=1) / np.sqrt(len(dk))) if len(dk) > 1 else 0.0
    kept_s = s[keep]
    # one photo, or photos that agree too well, never claim better than the floor or a fit's own uncertainty
    unc = max(formal, scatter, FOLDER_CLOCK_FLOOR_MIN, float(kept_s.min()))
    kept = [e for e, k in zip(est, keep) if k]
    counts: dict[str, int] = {}
    for e in kept:
        counts[e[2]] = counts.get(e[2], 0) + 1
    by = ", ".join(f"{b} in {n}" for b, n in sorted(counts.items(), key=lambda kv: -kv[1]))
    files = sorted({e[3] for e in kept})
    h = mean / 60
    val = f"{h:+.1f} h +/- {unc / 60:.1f} h" if abs(h) >= 1 else f"{mean:+.0f} min +/- {unc:.0f} min"
    confident = len(files) >= 2
    return {"delta_min": round(mean, 1), "uncertainty_min": round(unc, 1), "n": len(files), "confident": confident,
            "estimates": len(kept), "rejected": [{"file": e[3], "body": e[2], "delta_min": round(e[0], 1)}
                                                 for e, k in zip(est, keep) if not k][:10],
            "sources": counts, "files": files[:20],
            "text": f"the photos' clock looks {val} off (from {len(files)} photo{'s' if len(files) != 1 else ''}: {by}"
                    f"{'' if confident else ', unconfirmed'})"}


def run_session(paths: list[str], opts: SessionOptions, emit: Callable[[dict], None] | None = None,
                save_config: bool = False, solve_files_fn=None) -> dict:
    """Solve ``paths`` with the session overrides. Emits start, (config_saved), photo per frame as it finishes,
    and done (with the session's cull verdicts and time summary). Returns the done event plus ``results``
    ({path: frame result})."""
    from . import cull as cullmod
    from .batch import solve_files

    solve_files_fn = solve_files_fn or solve_files
    emit = emit or (lambda ev: None)
    t0 = time.time()
    opts.validate()
    emit({"event": "start", "mode": "solve", "total": len(paths), "session": SESSION_VERSION})
    if save_config:
        for w in save_folder_config([str(Path(p).parent) for p in paths], opts):
            emit({"event": "config_saved", "path": w})
    results: dict = {}
    index = {p: i for i, p in enumerate(paths)}
    for job in plan_jobs(paths, opts):
        by_file = {str(f): r for f, r in zip(job["files"], job["requested"])}
        folder = Path(job["folder"])
        try:
            args = _solve_args(job["files"][0] if job["time"] else folder, opts, job["site"], job["time"])
            stack_cfg = cfgmod.stack_config(folder, opts.stack_mode, opts.stack_gap)
        except (ValueError, SystemExit) as exc:
            err = f"bad session option: {exc}"
            for r in job["requested"]:
                fr = {"file": r, "solved": False, "solver": None, "error": err, "objects": []}
                results[r] = fr
                emit(photo_event(r, index[r], fr, opts))
            continue
        missing = [f for f in job["files"] if not Path(f).exists()]
        for f in missing:
            r = by_file[str(f)]
            results[r] = {"file": str(f), "solved": False, "solver": None, "error": "file not found", "objects": []}
            emit(photo_event(r, index[r], results[r], opts))
        files = [f for f in job["files"] if Path(f).exists()]
        if not files:
            continue

        def on_frame(fr, _by=by_file):
            key = next((k for k in _by if _norm_path(k) == _norm_path(fr.get("file") or "")), None)
            if key is None:
                return
            r = _by[key]
            results[r] = fr
            emit(photo_event(r, index[r], fr, opts))
        try:
            solve_files_fn(files, args, stack_cfg, on_frame)
        except Exception as exc:   # the engine failed as a whole for this job
            log.exception("session job %s failed", folder)
            for f in files:
                r = by_file[str(f)]
                if r not in results:
                    results[r] = {"file": str(f), "solved": False, "solver": None,
                                  "error": f"{type(exc).__name__}: {exc}"[:200], "objects": []}
                    emit(photo_event(r, index[r], results[r], opts))
    rule = opts.cull
    if rule is None and paths:
        rule = cfgmod.load_config(cfgmod.find_config(Path(paths[0]).parent)).get("cull")
    cull = cullmod.cull_session({p: (results.get(p) or {}).get("quality") for p in paths}, rule,
                                {p: bool((results.get(p) or {}).get("solved")) for p in paths})
    ordered = [results[p] for p in paths if p in results]
    done = {"event": "done", "mode": "solve", "total": len(paths),
            "solved": sum(1 for r in ordered if r.get("solved") and r.get("solver") != "stack-copy"),
            "stack_copies": sum(1 for r in ordered if r.get("solver") == "stack-copy"),
            "failed": sum(1 for r in ordered if not r.get("solved")) + (len(paths) - len(ordered)),
            "elapsed_s": round(time.time() - t0, 1),
            "time": time_summary(ordered, opts.tolerance_min),
            "folder_clock": folder_clock(ordered),
            "cull": {"reference": cull["reference"], "rule": cull["rule"],
                     "frames": {p: {"decision": v["decision"], "reasons": v["reasons"]}
                                for p, v in cull["frames"].items()}}}
    emit(done)
    return {**done, "results": results}


def _norm_path(p: str) -> str:
    """Path key for matching an engine result to the file it solved (case- and slash-insensitive)."""
    s = str(p).replace("\\", "/")
    if not s.startswith("//"):
        try:
            s = str(Path(s).resolve()).replace("\\", "/")
        except OSError:
            pass
    return os.path.normcase(s).replace("\\", "/")


def recull(metrics_by_path: dict, rule: dict | None = None, solved_by_path: dict | None = None) -> dict:
    """Re-run only the culling (the user changed the rule): no solving, no I/O."""
    from .cull import cull_session

    return cull_session(metrics_by_path, rule, solved_by_path)
