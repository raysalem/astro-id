"""The decision trail of one frame (owner 2026-12-14): what the engine found, tried, accepted and corrected,
in order, as ``steps`` in the frame result.

Each step is ``{"text": plain sentence, "stage": detect|solve|time|site|correct|limit, "data": {numbers},
"level": ok|note|problem}``: the text is for a person, the data replays the decision, the level says whether it is
normal (0.12.8). ``explain`` and ``debug_info`` (end of the file) build the tiered debug notes from a frame dict. Public-safe (no paths), rounded and capped to stay
under ~4 KB a frame. ``log_steps`` writes the same lines to the log at INFO."""
from __future__ import annotations

import re

import logging
from datetime import datetime

import numpy as np

from .capture import is_edit_time

log = logging.getLogger("astro_id")

STAGES = ("detect", "solve", "time", "site", "correct", "limit")
MAX_STEPS = 12
MAX_ATTEMPTS = 16  # failed ASTAP attempts listed in one step's data
DISC_RATIO = 5.0  # the brightest source is "disc-like" at this many times the median pixels of the next 20


def step(stage: str, text: str, **data) -> dict:
    assert stage in STAGES, stage
    return {"text": text, "stage": stage, "data": data}


def _r(v, nd=1):
    return None if v is None else round(float(v), nd)


def _db(rec: dict) -> str:
    return (rec.get("database") or "default").upper()


def detect_step(sol, exif) -> dict:
    d = sol.det
    n = 0 if d is None else len(d)
    data = {"sources": n, "psf_px": _r(sol.psf_px), "image": [int(sol.width), int(sol.height)],
            "focal_mm": _r(getattr(exif, "focal_mm", None)), "focal35_mm": _r(getattr(exif, "focal35_mm", None))}
    if n == 0:
        return step("detect", "Found no star-like sources", **data)
    order = np.argsort(d.flux)[::-1]
    b = int(order[0])
    rest = d.npix[order[1:21]]
    disc = bool(len(rest) and d.npix[b] >= DISC_RATIO * max(float(np.median(rest)), 1.0))
    data["brightest"] = {"x": _r(d.x[b]), "y": _r(d.y[b]), "flux": _r(d.flux[b], 0), "npix": int(d.npix[b])}
    data["disc_like"] = disc
    kind = "a large disc-like blob (a planet, the Moon, or the glow of a bright star)" if disc else "star-like"
    return step("detect", f"Found {n} star-like spots (each about {sol.psf_px:.1f} px across); the brightest is {kind} "
                          f"at ({d.x[b]:.0f}, {d.y[b]:.0f})", **data)


def solve_steps(sol) -> list[dict]:
    """The ASTAP attempts: failed ones in one step (capped list), the one that solved in its own."""
    recs = [r for r in getattr(sol, "trail", []) if r.get("kind") == "astap"]
    out = []
    failed = [r for r in recs if r.get("result") != "solved"]
    if failed:
        fovs = ", ".join(f"{r['fov']:g}" for r in failed[:8]) + (" ..." if len(failed) > 8 else "")
        dbs = "/".join(sorted({_db(r) for r in failed}))
        # 2026-12-17 owner "tiered, easy to read": failing field sizes before the one that fits is normal searching
        tail = ("no match (normal: it tries field sizes until one fits)" if any(r.get("result") == "solved" for r in recs)
                else "no match at any of them")
        out.append(step("solve", f"Tried {len(failed)} field size{'s' if len(failed) != 1 else ''} ({fovs} deg; 0 = any size) in star catalogue "
                                 f"{dbs}: {tail}",
                        radius_deg=180, downsample="ASTAP auto",
                        attempts=[[r["label"], r["fov"], r.get("database"), r.get("elapsed_s"), r["result"]]
                                  for r in failed[:MAX_ATTEMPTS]],
                        more=max(0, len(failed) - MAX_ATTEMPTS)))
    for r in recs:
        if r.get("result") == "solved":
            size = "any size" if not r["fov"] else f"a {r['fov']:g} deg field"
            out.append(step("solve", f"Tried {size} in star catalogue {_db(r)} ({r['label']}): the stars matched in "
                                     f"{r.get('elapsed_s', 0):g} s", **{k: v for k, v in r.items() if k != "kind"}))
    for r in getattr(sol, "trail", []):
        if r.get("kind") == "astrometry.net":
            out.append(step("solve", f"astrometry.net: {r.get('result')}", **{k: v for k, v in r.items() if k != "kind"}))
    return out


def accepted_step(sol) -> dict:
    fw, fh = sol.fov_deg()
    ra, dec = sol.center
    data = {"solver": sol.solver, "grade": sol.grade, "stars": int(sol.matched), "rms_px": sol.rms_px,
            "center_ra_deg": _r(ra, 3), "center_dec_deg": _r(dec, 3), "fov_deg": [_r(fw, 2), _r(fh, 2)]}
    narrow = next((r for r in getattr(sol, "trail", []) if r.get("kind") == "narrow"), None)
    if narrow and sol.grade == "C" and narrow.get("accepted"):
        data["narrow"] = {k: v for k, v in narrow.items() if k != "kind"}
        how = (f"weak but checked: {narrow['matched']} of {narrow['n11']} catalogue stars to magnitude 11 sit on "
               f"stars in the photo, a chance match {_odds(narrow['false_rate'])}")
    else:
        how = f"{TRUST_WORDS.get(trust_of(sol.grade), 'doubtful')}: {sol.matched} stars matched, fit error {sol.rms_px} px"
    return step("solve", f"Accepted the match, grade {sol.grade} ({how}); field {fw:.2f} x {fh:.2f} deg", **data)


def time_steps(fc, exif, t_true: datetime | None, t_used: datetime | None = None) -> list[dict]:
    from .timeutil import format_offset, iso

    raw = getattr(exif, "datetime_original", None)
    rule = getattr(fc, "time_rule", None)
    if fc.time_override is not None:
        # 0.13.0: where the set time came from (the photo's own astro-id.toml, the folder file's [photos], an XMP
        # sidecar, Facet's corrected date, --time), and the camera's own time beside it
        where = TIME_RULE_WORDS.get(rule, "as set for this photo")
        cam = f"; the camera said {raw:%Y-%m-%d %H:%M:%S}" if raw is not None else ""
        zr = getattr(fc, "zone_rule", None)
        zone = t_true.strftime("%z")
        zone = f"{zone[:3]}:{zone[3:]}" if zone else "?"
        dst = getattr(fc, "zone_warning", None)
        zx = {"zone_note": fc.zone_note} if dst else {}
        return [step("time", f"Photo time {iso(t_true)} {where}{cam}, zone {zone} "
                             f"{ZONE_RULE_WORDS.get(zr, ZONE_RULE_WORDS[None])}, tolerance +/- {fc.tolerance_min:g} min"
                             + (f". {dst[:1].upper()}{dst[1:]}" if dst else ""),
                     zone=zone, zone_source=ZONE_RULE_WORDS.get(zr, ZONE_RULE_WORDS[None]), zone_rule=zr, **zx,
                     time_source=fc.time_source, true_time=iso(t_true), tolerance_min=fc.tolerance_min, time_rule=rule,
                     **({"exif_raw": raw.isoformat()} if raw is not None else {}))]
    if raw is None or t_true is None:
        # 0.12.8: stage time (was limit); the time actually used is named; 0.12.16: the bodies are held, not capped
        when = f" ({iso(t_used)[:16].replace('T', ' ')})" if t_used is not None else ""
        # B-E6 (0.12.12): the PC clock is never confirmed, whatever clock offset the folder states
        cap = ": they are held (shown, not tagged) until the time is set"
        return [step("time", f"No photo time (none in the file, none set): assumed the current clock{when}, which is "
                             f"almost certainly not when it was taken. Sun, Moon and planets use that time{cap}",
                     time_source="clock", assumed_time=iso(t_used) if t_used is not None else None)]
    zr = getattr(fc, "zone_rule", None)
    if zr is None:   # a FrameConfig not made by config.resolve (older callers, tests): what true_time did
        zr = ("folder" if fc.timezone_set else "exif" if getattr(exif, "utc_offset", None) is not None
              else "site" if fc.timezone else None)
    zsrc = ZONE_RULE_WORDS.get(zr, ZONE_RULE_WORDS[None])
    off = t_true.utcoffset()
    zone = t_true.strftime("%z")
    zone = f"{zone[:3]}:{zone[3:]}" if zone else "?"
    shift = format_offset(fc.offset)
    clock = "no clock offset" if not fc.offset else f"clock offset {shift}"
    if getattr(fc, "photo_offset", False) and fc.offset:
        clock = f"this photo's clock offset {shift}"
    # 0.12.19: the camera, and whether the folder's offset (for one camera) applied to it
    cam = getattr(exif, "camera", None)
    note, extra = getattr(fc, "clock_note", None), {}
    if cam:
        extra["camera"] = cam
    if note:
        extra.update(clock_camera=fc.clock_camera, clock_note=note)
        if note == "other_camera":
            clock = f"no clock offset (the folder's offset is for {fc.clock_camera}, this photo is from {cam})"
        elif note == "edit_time":
            clock = "but only the time the file was last changed: not confirmed, no clock offset applied"
        elif note == "camera_unknown":
            clock = f"no clock offset (the folder's offset is for {fc.clock_camera}, this photo names no camera)"
        else:
            clock += f" (for {fc.clock_camera})"
    dst = getattr(fc, "zone_warning", None)
    if dst:
        extra["zone_note"] = getattr(fc, "zone_note", None)
    return [step("time", f"Photo time {raw:%H:%M} from EXIF, {clock}, zone {zone} {zsrc}; tolerance +/- "
                         f"{fc.tolerance_min:g} min" + (f". {dst[:1].upper()}{dst[1:]}" if dst else ""),
                 exif_raw=raw.isoformat(), offset_applied=shift, zone=zone, zone_source=zsrc, zone_rule=zr, **extra,
                 time_rule=rule, **({"photo_offset": True} if getattr(fc, "photo_offset", False) else {}),
                 utc_offset_min=None if off is None else int(off.total_seconds() // 60),
                 time_source=fc.time_source, true_time=iso(t_true), tolerance_min=fc.tolerance_min)]


def site_step(fc) -> dict:
    s = fc.site
    rule = getattr(fc, "site_rule", None)
    if s is None:
        return step("site", "No site: Sun, Moon and planets come from the geocentre (the Moon up to about 1 degree "
                            "off, in its position error) and nothing is checked against the horizon", site_set=False)
    where = SITE_RULE_WORDS.get(rule)
    # 0.13.2 (review 2026-12-21): the text names the rule, never the position (it is copied into tickets); the
    # rounded position stays in ``data`` for the viewer's Location tab and is dropped from Copy solver notes
    return step("site", f"Site set{' ' + where if where else ''}: Sun, Moon and planets "
                        "computed from it and checked against the horizon", site_set=True, lat=_r(s.lat, 2),
                lon=_r(s.lon, 2), elev_m=_r(getattr(s, "elev_m", None), 0) if getattr(s, "elev_known", True) else None,
                site_rule=rule)


# 0.13.0: the words for where a photo's time and site came from (config.resolve; CONTRACT "time_rule")
TIME_RULE_WORDS = {"photo_file": "from this photo's own astro-id.toml",
                   "folder_photo": "from this photo's entry in the folder's astro-id.toml",
                   "xmp": "from the XMP file beside the photo", "hint": "as corrected in the photo library",
                   "flag": "as set for this run"}
# 0.13.2: the words for the zone a photo's wall times were read in (config.resolve ``zone_rule``)
ZONE_RULE_WORDS = {"flag": "set for this run", "photo_file": "set for this photo",
                   "folder_photo": "set for this photo", "time": "from the time's own offset",
                   "exif": "from the camera's EXIF offset", "folder": "set for the folder (the camera clock's zone)",
                   "xmp": "from the XMP file", "site": "from the site",
                   None: "from the PC (none in the file, none set, no site)"}
SITE_RULE_WORDS = {"photo_file": "from this photo's own astro-id.toml",
                   "folder_photo": "from this photo's entry in the folder's astro-id.toml",
                   "xmp": "from the XMP file beside the photo", "hint": "from the photo library",
                   "exif_gps": "from the photo's own GPS", "folder": "from the folder", "flag": "as set for this run"}


CONFIRM_WORDS = {"pair": "at the catalogue offset from another", "shape": "with the catalogue size and shape",
                 "seen": "with the catalogue size"}


def confirm_step(ident) -> dict | None:
    """B-G9: the deep-sky objects the photo confirms, and why (``Obj.confirmed``)."""
    objs = [o for o in ident.objects if getattr(o, "confirmed", None)]
    if not objs:
        return None
    parts = [f"{o.name} ({CONFIRM_WORDS.get(o.confirmed, o.confirmed)})" for o in objs[:6]]
    return step("correct", "The photo shows " + "; ".join(parts) + ": confirmed by its own glow",
                confirmed={o.name: o.confirmed for o in objs[:6]})


def correct_steps(ident, t_true: datetime | None, time_source: str, edited: bool = False) -> list[dict]:
    out = []
    cs = confirm_step(ident)
    if cs is not None:
        out.append(cs)
    pf = getattr(ident, "planet_fit", None)
    if pf is not None:
        data = {"body": pf.body, "pred": [_r(pf.pred_x), _r(pf.pred_y)], "src": [_r(pf.src_x), _r(pf.src_y)],
                "delta_min": pf.delta_min, "uncertainty_min": pf.uncertainty_min, "rate_px_h": pf.rate_px_h,
                "clear": bool(pf.clear), "guard": pf.guard, "outside": bool(pf.outside), "applied": bool(pf.applied),
                "time_source": time_source}
        off = (float(np.hypot(pf.src_x - pf.pred_x, pf.src_y - pf.pred_y))
               if pf.pred_x is not None else None)
        data["offset_px"] = _r(off)
        h = pf.delta_min / 60
        clock = f"about {h:+.1f} h" if abs(h) >= 1 else f"about {pf.delta_min:+.0f} min"
        clock = f"taken {clock} from the time the file was last changed" if edited else f"clock {clock}"
        head = f"{pf.body} was {off:.0f} px off its disc: {clock} (+/- {pf.uncertainty_min:g} min)"
        if pf.applied:
            text = f"{head}; placed {pf.body} on its disc and timed the Moon and planets from it"
        elif not pf.outside:
            text = f"{pf.body} sits on its disc at the photo time ({clock}, within the tolerance): no correction"
        elif not pf.clear:
            text = f"{head}; not placed: the fit is ambiguous ({pf.guard}), warning only"
        else:
            text = (f"{head}; not placed: the time was set by you ({TIME_WORDS.get(time_source, time_source)}), "
                    "warning only")
        out.append(step("correct", text, **data))
    if ident.best_fit_time is not None and t_true is not None:
        d = (ident.best_fit_time - t_true).total_seconds() / 60
        flag = "outside the tolerance: flagged" if ident.time_flag else "within the tolerance"
        said = "when the file was last changed" if edited else f"the photo time ({flag})"
        out.append(step("correct", f"The Moon fits best at {d:+.1f} min from {said}",
                        body="Moon", delta_min=_r(d), time_flag=None if edited else ident.time_flag))
    if ident.sky and ident.sky.get("below_horizon") and not edited:     # an edit time says nothing about the clock
        out.append(step("correct", "This sky was below the horizon at the photo time: the clock or the site is wrong; "
                                   "Sun, Moon and planets are held (not tagged)",
                        field_alt_deg=ident.sky.get("field_alt_deg"),
                        stars_below_fraction=ident.sky.get("stars_below_fraction")))
    return out


def bodies_considered(sol, ident, t_used: datetime | None, site, min_confidence: int) -> dict:
    """2026-12-17 owner "tiered ... more detail": why each of the Sun, Moon and planets was or was not named, so
    "nothing named" has a reason per body. Recomputed here (position at ``t_used``), never fed back to identify."""
    from . import catalogs  # noqa: F401  (sets the catalogue downloads)
    from .core import identify as I

    out: dict = {}
    if t_used is None:
        return out
    found = {o.name: o for o in ident.objects}
    cx, cy = (sol.width - 1) / 2, (sol.height - 1) / 2
    c = sol.wcs.pixel_to_world(cx, cy)
    c_ra, c_dec = np.radians(float(c.ra.deg)), np.radians(float(c.dec.deg))
    for name, key, _kind, _mag in I.PLANETS:
        o = found.get(name)
        if o is not None:
            if getattr(o, "held", None):
                out[name] = f"in the field, confidence {o.confidence}: held, the time is not confirmed, not named"
                continue
            out[name] = (f"named, confidence {o.confidence}" if o.confidence >= min_confidence
                         else f"in the field, confidence {o.confidence}: below {min_confidence}, not named")
            continue
        try:
            ra, dec, _ = I.body_positions(key, [t_used], site)
            r, d = np.radians(float(ra[0])), np.radians(float(dec[0]))
            sep = float(np.degrees(np.arccos(np.clip(np.sin(c_dec) * np.sin(d) + np.cos(c_dec) * np.cos(d)
                                                     * np.cos(r - c_ra), -1, 1))))
            x, y = I.project(sol, ra, dec)
            inside = bool(I.in_frame(sol, x, y)[0])
        except Exception:  # noqa: BLE001 - a note, never the frame
            continue
        out[name] = ("in the field but left out (below the horizon or not seen)" if inside
                     else f"not in the field at the assumed time ({sep:.0f} deg away)")
    return out


def limit_step(sol, ident, min_confidence: int, t_used: datetime | None = None, site=None) -> dict:
    n_hi = sum(1 for o in ident.objects if o.confidence >= min_confidence and not getattr(o, "held", None))
    lim, how = sol.lim_mag, getattr(sol, "lim_method", None)
    lim_text = (f"faintest stars about magnitude {lim:.1f} ({how})" if lim is not None
                else "faintest stars unknown (magnitude 6 assumed)")
    data = dict(named=n_hi, objects=len(ident.objects), min_confidence=min_confidence, lim_mag=_r(lim, 2),
                lim_method=how)
    try:
        bodies = bodies_considered(sol, ident, t_used, site, min_confidence)
    except Exception as exc:  # noqa: BLE001
        log.debug("bodies considered: %s", exc)
        bodies = {}
    extra = ""
    if bodies:
        data["bodies_considered"] = bodies
        named_b = [k for k, v in bodies.items() if v.startswith("named")]
        near = [k for k, v in bodies.items() if v.startswith("in the field")]
        if not named_b and not near:
            extra = "; Sun, Moon and planets: none in the field at the assumed time"
        else:
            extra = "; Sun, Moon and planets: " + ", ".join(
                [f"{k} named" for k in named_b] + [f"{k} in the field, not named" for k in near])
    return step("limit", f"Named {n_hi} of {len(ident.objects)} things found at confidence {min_confidence}+; "
                         f"{lim_text}{extra}", **data)


def date_step(fit) -> dict:
    """The planet date search (``planetdate``): the date found, or why none was taken."""
    data = fit.as_dict()
    if fit.accepted:
        how = ("the time set for this photo put no planet on its disc, so" if fit.trigger == "set_time_contradicted"
               else "No photo time in EXIF:")
        return step("time", f"{how} searched 1990-2040 for the date the planets land on the photo's discs; "
                            f"{fit.note()}, used for the Sun, Moon and planets", **data)
    return step("time", f"Searched 1990-2040 for the date from the {fit.sources} disc-like source(s): {fit.reason}; "
                        "nothing placed by it", **data)


def build(sol, exif, fc, t_true, ident=None, min_confidence: int = 65, error: str | None = None,
          date_fit=None, t_used: datetime | None = None) -> list[dict]:
    """The steps of one frame, in order. ``ident`` None: the frame did not solve (``error`` says why).
    ``date_fit``: the planet date search (``planetdate.DateFit``) when it ran."""
    out = [detect_step(sol, exif)] if sol is not None else []
    if sol is not None:
        out += solve_steps(sol)
    if ident is None:
        out.append(step("solve", f"Not solved: {error or 'no plate solution'}", error=error))
        return set_levels(out[:MAX_STEPS], solved=False)
    out.append(accepted_step(sol))
    if date_fit is not None and date_fit.accepted:
        out.append(date_step(date_fit))
    else:
        out += time_steps(fc, exif, t_true, t_used)
        if date_fit is not None:
            out.append(date_step(date_fit))
    out.append(site_step(fc))
    ts = ("sky" if date_fit is not None and date_fit.accepted
          else "clock" if t_true is None and fc.time_override is None else fc.time_source)   # B-E6: no photo time
    out += correct_steps(ident, t_true, ts, ts == "exif" and getattr(fc, "clock_note", None) == "edit_time")
    out.append(limit_step(sol, ident, min_confidence, t_used or t_true, fc.site))
    if len(out) > MAX_STEPS:  # keep the first and the last (the result)
        out = out[:MAX_STEPS - 1] + [out[-1]]
    return set_levels(out, solved=True)


def log_steps(name: str, steps: list[dict]) -> None:
    for i, s in enumerate(steps, 1):
        log.info("%s: step %d %s: %s", name, i, s["stage"], s["text"])


# ------------------------------------------------------------- tiers (0.12.8)
# 2026-12-17 owner on Copy debug info and Debug notes: "the debug should be tiered, easy to read, more detail, then
# fine details". Tier 1 (what happened: verdict, summary, cause, next step, solve check), tier 2 (the steps with a
# level), tier 3 (fine details: the raw numbers). Built from the frame dict alone (``explain``, ``debug_info``) so the
# CLI JSON, the saved sidecar and the page share it, and an old sidecar can be explained too.
LEVELS = ("ok", "note", "problem")
VERDICTS = ("named", "solved_nothing_named", "not_solved", "failed")
TRUST = ("trustworthy", "weak_but_checked", "doubtful")
TRUST_WORDS = {"trustworthy": "trustworthy", "weak_but_checked": "weak but checked", "doubtful": "doubtful"}
TIME_WORDS = {"exif": "the photo's own time (EXIF), camera clock not confirmed",
              "config": "the photo's own time plus the clock offset set for the folder",
              "facet": "the time set for this photo", "sky": "the date the planets in the photo give",
              "clock": "no photo time: the current clock"}
ABOUT = ("Debug notes from astro-id for one photo. astro-id matches the stars in a night-sky photo to a star "
         "catalogue (plate solving), then names the stars, constellations, deep-sky objects, Moon and planets it "
         "finds, each with a 0-100 confidence (65 and up is named). Read what_happened first (summary, cause, "
         "next_step); steps says what it did in order, each marked ok, note or problem; fine_details holds the raw "
         "numbers.")
RENAME = {"stars": "stars_matched", "rms_px": "fit_error_px", "lim_mag": "faintest_star_mag"}
# warnings a step already says (dropped from the blob; they stay in the frame result for other code)
REPEATED = ("no EXIF DateTimeOriginal", "no site (position)", "no clock offset configured", "narrow field:",
            "this frame's sky was below", "date found from")
REPEATED_IN = (" was placed on its disc in the photo:", " than the photo's clock says:", "the photo has no capture time; ")   # planet fit warnings
BLOB_MAX = 4600   # bytes, compact JSON; about 4 KB, the step data is trimmed above it (TRIM, in order)
TRIM = ("landings", "xy", "brightest", "image", "pred", "src", "dist_px", "tol_px", "focal35_mm", "focal_mm",
        "downsample", "radius_deg", "rate_px_h", "utc_offset_min", "exif_raw", "label", "elapsed_s")


def trust_of(grade) -> str | None:
    if not grade:
        return None
    return "trustworthy" if grade in ("A", "B") else "weak_but_checked" if grade == "C" else "doubtful"


def _odds(rate) -> str:
    try:
        r = float(rate)
    except (TypeError, ValueError):
        return "is unlikely"
    if r <= 0:
        return "is practically impossible"
    n = 1 / r
    if n < 2:
        return "is likely"
    digits = max(0, len(str(int(n))) - 2)
    n = int(round(n, -digits))
    return f"is about 1 in {n:,}"


def time_source_of(d: dict) -> str | None:
    """The frame's time source; an old sidecar's "config" with no photo time was the current clock (0.12.8)."""
    ts = d.get("time_source")
    if ts == "config" and not d.get("true_time"):
        return "clock"
    return ts


def _is_no_time(s: dict) -> bool:
    """The no-photo-time step (not the planet date search, whose text may start the same way)."""
    return str(s.get("text", "")).startswith("No photo time") and "accepted" not in (s.get("data") or {})


def level_of(s: dict, solved: bool, named: int) -> str:
    """ok | note | problem for one step (works on old steps too: stage, data and text only)."""
    st, d, text = s.get("stage"), s.get("data") or {}, str(s.get("text", ""))
    if _is_no_time(s):
        return "note" if named else "problem"
    if st == "detect":
        n = d.get("sources") or 0
        return "problem" if n == 0 else "note" if n < 20 else "ok"
    if st == "solve":
        if "attempts" in d:
            return "note" if solved else "problem"
        if "error" in d or text.startswith("Not solved"):
            return "problem"
        if "grade" in d and "solver" in d:
            return {"A": "ok", "B": "ok", "C": "note"}.get(d.get("grade"), "problem")
        return "ok" if d.get("result") in (None, "solved") or "stack_of" in d else "note"
    if st == "time":
        if "accepted" in d:
            return "ok" if d["accepted"] else "note"
        return "note" if d.get("time_source") == "exif" else "ok"
    if st == "site":
        return "ok" if d.get("site_set") else "note"
    if st == "correct":
        if "confirmed" in d:
            return "ok"
        if "applied" in d:
            return "ok" if not d.get("outside") else "note"
        if "time_flag" in d:
            return "problem" if d["time_flag"] else "ok"
        if "field_alt_deg" in d:
            return "problem"
        return "note"
    if st == "limit":
        return "ok" if (d.get("named") or 0) > 0 else "problem"
    return "note"


def _limit(steps: list) -> dict | None:
    return next((s for s in reversed(steps) if isinstance(s, dict) and s.get("stage") == "limit"
                 and "named" in (s.get("data") or {})), None)


def set_levels(steps: list[dict], solved: bool) -> list[dict]:
    lim = _limit(steps)
    named = (lim["data"].get("named") or 0) if lim else 0
    for s in steps:
        s["level"] = level_of(s, solved, named)
    return steps


def settle_levels(steps: list[dict], cause_code: str | None) -> list[dict]:
    """Tier 2 agrees with tier 1 (review): naming nothing in an empty field, or only below the cut, is a note."""
    if cause_code in ("empty_field", "below_threshold"):
        lim = _limit(steps)
        if lim is not None and lim.get("level") == "problem":
            lim["level"] = "note"
    return steps


def _vt(v) -> tuple:
    import re

    m = re.search(r"(\d+)\.(\d+)\.(\d+)", str(v or ""))
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def _hours(m) -> str:
    try:
        m = float(m)
    except (TypeError, ValueError):
        return "some time"
    return f"about {abs(m) / 60:.1f} h" if abs(m) >= 60 else f"about {abs(m):.0f} min"


def bodies_shown(bodies: dict) -> list[str]:
    """0.12.15 owner (photo 07): "do not tell the user to fix the time unless" the photo actually has a Sun, Moon or
    planet. With no photo time the bodies were placed for the current clock, so being "in the field" or near it at
    that time says nothing; only a body the photo shows counts: named, or in the field at confidence 50 or more (a
    disc where it was predicted). A body left out, or at a low confidence, is not shown."""
    import re

    out = []
    for k, v in (bodies or {}).items():
        v = str(v)
        m = re.match(r"in the field, confidence (\d+)", v)
        if v.startswith("named") or (m and int(m.group(1)) >= 50):
            out.append(k)
    return out


# 0.12.15 owner: the time is set per folder, and one photo can be solved again from the viewer
SET_TIME = ("Set this photo's time (viewer Time tab, Set for this photo) or the folder's (1. Folder info), then use Solve again on this photo (viewer, Solver notes) or "
            "plate solve the folder again.")


def explain(d: dict, current_version: str | None = None) -> dict:
    """Tier 1 of a frame (a frame result or its saved ``calibration``): verdict, summary, cause_code, cause,
    next_step, solve_trust, solve_check, assumed_time. ``current_version``: the running astro-id; notes made by an
    older one that named nothing say "solve it again" (version-aware)."""
    steps = [s for s in (d.get("steps") or []) if isinstance(s, dict)]
    data = {s.get("stage"): s.get("data") or {} for s in steps}
    lim = _limit(steps)
    ld = (lim or {}).get("data") or {}
    min_c = ld.get("min_confidence") or 65
    named = ld.get("named")
    if named is None:
        named = sum(1 for o in d.get("objects") or [] if isinstance(o, dict) and (o.get("confidence") or 0) >= min_c
                    and not o.get("held"))
    grade = d.get("grade")
    solved = bool(d["solved"]) if "solved" in d else bool(grade)
    ts = time_source_of(d)
    det = data.get("detect") or {}
    sources = det.get("sources")
    err = d.get("error") or next((s["data"].get("error") for s in steps if s.get("stage") == "solve"
                                  and (s.get("data") or {}).get("error")), None)
    nt = next((s for s in steps if _is_no_time(s)), None)
    assumed = d.get("assumed_time") or d.get("true_time") or ((nt or {}).get("data") or {}).get("assumed_time")
    when = f" ({str(assumed)[:16].replace('T', ' ')})" if assumed else ""
    bodies = ld.get("bodies_considered") or {}
    bodies_in = [k for k, v in bodies.items() if not str(v).startswith("not in the field")]
    shown = bodies_shown(bodies)
    shown_s = f"{', '.join(shown)} {'shows' if len(shown) == 1 else 'show'} in the photo"

    crashed = bool(err) and not steps and not str(err).startswith("no EXIF DateTimeOriginal")
    if not solved or crashed:   # review: a frame marked solved that then raised is a failure, not an empty field
        if not steps and err:
            verdict, summary = "failed", "Failed: astro-id stopped before it could read this photo."
            code, cause = "error", f"astro-id stopped with an error: {str(err)[:160]}"
            nxt = "Check that the file opens in an image viewer; if the error repeats, copy these notes into an issue."
        else:
            verdict = "not_solved"
            summary = "Not solved: the stars in this photo could not be matched to the star catalogue, so nothing is named."
            if sources == 0:
                code = "no_stars"
                cause = ("No stars were found in the photo: it may not be a night-sky photo, or it is too dark, "
                         "blurred or cloudy.")
                nxt = "Check that this photo shows stars; if it does, try its RAW file (Solve from: RAW) or a sharper frame."
            elif sources is not None and sources < 20:
                code = "few_stars"
                cause = f"Only {sources} star-like spots were found, too few to match the star catalogue."
                nxt = "Try its RAW file (Solve from: RAW) or a longer exposure; more stars make the match easier."
            elif err and not str(err).lower().startswith(("no plate solution", "no solution")):
                code = "solve_hint"
                cause = f"The stars could not be matched: {str(err)[:160]}."
                nxt = "Follow that hint and solve again; if this is not a night-sky photo, there is nothing to fix."
            else:
                code = "no_match"
                cause = ("The star-like spots in the photo did not match the catalogue at any field size tried "
                         "(common reasons: not a night-sky photo, blur or trails, mostly cloud, ground or glare, or "
                         "a lens far from the sizes tried).")
                nxt = ("Try its RAW file (Solve from: RAW) or a sharper photo of the same sky; run `astro-id check` "
                       "to confirm ASTAP and its star catalogues are installed.")
    else:
        verdict = "named" if named else "solved_nothing_named"
        summary = (f"Solved: the stars matched the catalogue and {named} thing{'s are' if named != 1 else ' is'} "
                   f"named at confidence {min_c}+." if named else
                   f"Solved: the stars matched the catalogue, but nothing reached confidence {min_c} to be named.")
        dated = next((s for s in steps if (s.get("data") or {}).get("accepted") is True), None)
        if ts == "sky" and dated is not None:   # 02: no time of its own, dated from its planets
            bd = " and ".join((dated["data"].get("bodies") or [])[:3]) or "the planets"
            summary += (f" The photo has no time of its own; astro-id dated it from {bd} to "
                        f"{str(dated['data'].get('time') or assumed or '')[:16].replace('T', ' ')} UTC.")
        pf = d.get("planet_fit") if isinstance(d.get("planet_fit"), dict) else next(
            (s.get("data") for s in steps if "applied" in (s.get("data") or {})), None) or {}
        below = (isinstance(d.get("time_hint"), dict) and d["time_hint"].get("code") == "sky_below_horizon") or any(
            "field_alt_deg" in (s.get("data") or {}) for s in steps)
        moon_off = bool(d.get("time_flag")) or any((s.get("data") or {}).get("time_flag") for s in steps)
        date_s = next((s for s in steps if "accepted" in (s.get("data") or {})), None)
        nobj = ld.get("objects") or 0
        edited = is_edit_time(d)
        if edited and pf.get("applied"):
            code = "edit_time"
            cause = (f"The photo has no capture time; astro-id placed {pf.get('body') or 'a planet'} on its disc and used the "
                     f"time that fits it, {_hours(pf.get('delta_min'))} from when the file was last changed.")
            nxt = SET_TIME
        elif edited and named:
            code = "edit_time"
            cause = ("The photo has no capture time, only the time its file was last changed, so the Sun, Moon and "
                     "planets are held (not tagged).")
            nxt = (SET_TIME if bodies_in else
                   "Nothing to do, unless the photo shows the Moon or a planet: then set its time and solve again.")
        elif below:
            code = "sky_below_horizon"
            cause = ("This part of the sky was below the horizon at the photo's recorded time, so the camera clock "
                     "or the site is wrong; the Sun, Moon and planets are held (shown, not tagged).")
            nxt = "Correct the time (1. Folder info > Time, or its Auto suggestion; one photo: viewer Time tab) or the site (1. Folder info > Site, or the viewer Location tab for one photo) and solve again."
        elif not named and ts == "clock":
            code = "no_time"
            if not bodies:   # review: older notes do not say where the bodies were
                where = "where the Sun, Moon and planets were could not be checked from these older notes"
            elif not bodies_in:
                where = "at that time no Sun, Moon or planet is in this field"
            else:
                where = f"at that time {', '.join(bodies_in)} {'is' if len(bodies_in) == 1 else 'are'} only near it"
            cause = (f"The photo has no capture time, so astro-id used the current clock{when}; {where}, and "
                     "nothing else in the field is bright or large enough to name.")
            if date_s is not None and not date_s["data"].get("accepted"):
                cause += f" Dating it from the planets did not work ({date_s['data'].get('reason') or 'no fit'})."
            # 0.12.15: the time is only worth fixing when the photo shows a Sun, Moon or planet
            nxt = ("Nothing to do for the time: the photo shows no Sun, Moon or planet." if bodies and not shown
                   else SET_TIME)
        elif not named and nobj:
            code = "below_threshold"
            why = "they are faint, small or only partly in the photo"
            cause = f"{nobj} thing{'s were' if nobj != 1 else ' was'} found but none reached confidence {min_c}: {why}."
            nxt = (f"Lower \"Only names at confidence\" in the viewer below {min_c} to see them; they are not tagged "
                   "unless they reach it.")
        elif not named:
            code = "empty_field"
            lm = ld.get("lim_mag")
            cause = ("This patch of sky holds no named star, constellation or catalogued object that the photo shows"
                     + (f" (faintest stars about magnitude {lm:.1f})." if isinstance(lm, (int, float)) else "."))
            nxt = "Nothing to fix: a wider shot of the same sky would show its constellation."
        elif isinstance(pf, dict) and pf.get("applied"):
            code = "clock_corrected"
            cause = (f"The camera clock was off by {_hours(pf.get('delta_min'))}; astro-id corrected it from "
                     f"{pf.get('body') or 'a planet'} for this photo.")
            nxt = "Set the clock offset for the folder (1. Folder info > Time, or its Auto suggestion; one photo: viewer Time tab) so every photo uses it."
        elif moon_off:
            code = "time_off"
            cause = "The Moon is not where the photo time puts it: the camera clock is probably off."
            nxt = "Check the time (1. Folder info > Time, or its Auto suggestion; one photo: viewer Time tab) and solve again."
        elif ts == "clock":
            code = "no_time"
            if bodies and not shown:   # 0.12.15 owner: no body in the photo, nothing to fix about the time
                cause = (f"The photo has no capture time, so astro-id used the current clock{when}. Stars and deep-sky "
                         "objects are named from the solve, and the photo shows no Sun, Moon or planet, so the time "
                         "changes nothing here.")
                nxt = "Nothing to do for the time."
            else:
                cause = (f"The photo has no capture time: stars and deep-sky objects are named from the solve, but the "
                         f"Sun, Moon and planets used the current clock{when}"
                         + (f"; {shown_s}, so its place depends on the time." if shown
                            else "; where they were cannot be checked from these older notes."))
                nxt = SET_TIME
        elif ts == "exif" and bodies_in:
            code = "time_unconfirmed"
            cause = "The camera clock is not confirmed, so the Sun, Moon and planets are held (shown, not tagged)."
            nxt = "Set the clock offset in 1. Folder info (Time) (+0m if the camera clock is right) and solve again."
        elif not (data.get("site") or {}).get("site_set", True) and bodies_in:
            code = "no_site"
            cause = ("No site is set, so the Sun, Moon and planets are placed from the geocentre (the Moon up to about "
                     "1 degree off) and not checked against the horizon.")
            nxt = "Set the site (1. Folder info > Site, or the viewer Location tab for one photo) and solve again for exact positions."
        else:
            code, nxt = "none", "Nothing to do."
            cause = ("Nothing went wrong." if trust_of(grade) == "trustworthy" else
                     "Nothing went wrong; the match is weak but checked (see the solve check).")

    made_by = d.get("made_by")
    if current_version and verdict != "named" and (not made_by or _vt(made_by) < _vt(current_version)):
        nxt = (f"Solve this photo again first: these notes come from {'astro-id ' + made_by if made_by else 'an older astro-id'}"
               f" and this one ({current_version}) explains and fixes more, for example dating a photo from its planets.")

    trust = trust_of(grade) if solved else None
    check = None
    if trust:
        acc = next((s.get("data") for s in steps if s.get("stage") == "solve" and "grade" in (s.get("data") or {})
                    and "solver" in (s.get("data") or {})), None) or {}
        nar = acc.get("narrow") if isinstance(acc.get("narrow"), dict) else None
        stars, rms = d.get("stars"), d.get("rms_px")
        if nar:
            check = (f"Solve check: weak but checked. Only {nar.get('matched')} catalogue stars matched in this "
                     f"narrow field, and a chance match like that {_odds(nar.get('false_rate'))}.")
        else:
            check = (f"Solve check: {TRUST_WORDS[trust]} ({stars} stars matched, fit error {rms} px"
                     + ("; positions may be a little off)." if trust != "trustworthy" else ")."))
    out = {"verdict": verdict, "summary": summary, "cause_code": code, "cause": cause, "next_step": nxt,
           "solve_trust": trust, "solve_check": check, "assumed_time": assumed}
    return out


def _clean(v):
    """Drop nulls, empty values and ``more: 0``; rename the user-facing keys (RENAME)."""
    if isinstance(v, np.ndarray):
        v = v.tolist()
    elif isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, tuple):
        v = list(v)
    if isinstance(v, dict):
        out = {}
        for k, x in v.items():
            if k == "more" and not x:
                continue
            x = _clean(x)
            if x is None or (isinstance(x, (str, list, dict)) and not x):
                continue
            out[RENAME.get(k, k)] = x
        return out
    if isinstance(v, list):
        return [_clean(x) for x in v]
    return v


SITE_PRIVATE = ("lat", "lon", "elev_m", "name")
_COORD_TEXT = re.compile(r"\s*\(\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*\)")


def no_coordinates(s: dict) -> dict:
    """0.13.2 (review 2026-12-21, privacy): a site step with the rule only, for Copy solver notes: no lat, lon,
    elevation or place name in its data, and an old sidecar's "Site set (32.71, -116.98) ..." text without the
    numbers."""
    data = {k: v for k, v in (s.get("data") or {}).items() if k not in SITE_PRIVATE}
    return {"data": data, "text": _COORD_TEXT.sub("", str(s.get("text", "")), count=1)}


ACCEPT_DUP = ("solver", "grade", "stars", "rms_px", "center_ra_deg", "center_dec_deg", "fov_deg")


def debug_info(cal: dict, version: str | None = None, photo: str | None = None) -> dict:
    """The "Copy debug info" blob in three tiers: ``what_happened`` (tier 1), ``steps`` (stage, level, text) and
    ``fine_details`` (the raw numbers). ``cal``: a frame result or its saved calibration, old or new."""
    cal = cal if isinstance(cal, dict) else {}
    steps = [dict(s) for s in (cal.get("steps") or []) if isinstance(s, dict) and s.get("text")]
    for s in steps:   # an old sidecar's no-time step sat in stage limit
        if _is_no_time(s):
            s["stage"] = "time"
        if s.get("stage") == "site":
            s.update(no_coordinates(s))
    solved = bool(cal["solved"]) if "solved" in cal else bool(cal.get("grade"))
    if any("level" not in s for s in steps):
        set_levels(steps, solved)
    tier1 = explain(cal, version)
    settle_levels(steps, tier1.get("cause_code"))
    acc = next((s.get("data") or {} for s in steps if s.get("stage") == "solve"
                and "grade" in (s.get("data") or {}) and "solver" in (s.get("data") or {})), {})
    field = acc.get("fov_deg") or cal.get("fov_deg")
    ts = time_source_of(cal)
    fine = {
        "solve": {"solver": cal.get("solver"), "solve_source": cal.get("solve_source"), "grade": cal.get("grade"),
                  "stars": cal.get("stars"), "rms_px": cal.get("rms_px"), "field_deg": field,
                  "centre_ra_deg": cal.get("center_ra_deg"), "centre_dec_deg": cal.get("center_dec_deg")},
        "time": {"time_used": tier1.get("assumed_time"), "time_source": ts, "time_source_means": "when the file was last changed (no capture time)" if is_edit_time(cal) else TIME_WORDS.get(ts),
                 "tolerance_min": cal.get("time_tolerance_min"), "best_fit_time": cal.get("best_fit_time"),
                 "best_fit_delta_min": cal.get("best_fit_delta_min"), "time_flag": cal.get("time_flag"),
                 "time_hint": cal.get("time_hint"), "planet_fit": cal.get("planet_fit")},
        "made_by": cal.get("made_by"),
        "step_data": [{"stage": s.get("stage"), **{k: v for k, v in (s.get("data") or {}).items()
                                                  if not (s is not None and (s.get("data") or {}) is acc
                                                          and k in ACCEPT_DUP)}} for s in steps],
        "other_notes": [w for w in (cal.get("warnings") or []) if not str(w).startswith(REPEATED)
                        and not any(x in str(w) for x in REPEATED_IN)],
    }
    blob = {"about": ABOUT, "version": version, "photo": photo,
            "what_happened": {k: v for k, v in tier1.items() if v is not None and k != "assumed_time"},
            "steps": [{"stage": s.get("stage"), "level": s.get("level"), "text": s.get("text")} for s in steps],
            "fine_details": _clean(fine)}
    blob = {k: v for k, v in blob.items() if v not in (None, "", [], {})}
    import json

    # keep it about 4 KB: the least useful numbers go first; the attempts list, the narrow-field check and the
    # bodies considered stay (the latter shortened last)
    sd = blob.get("fine_details", {}).get("step_data") or []

    def size():
        return len(json.dumps(blob, ensure_ascii=False).encode())

    for key in TRIM:
        if size() <= BLOB_MAX:
            break
        for x in sd:
            x.pop(key, None)
    if size() > BLOB_MAX:
        for x in sd:
            b = x.get("bodies_considered")
            if isinstance(b, dict):
                x["bodies_considered"] = {k: (v.replace("not in the field at the assumed time", "not in field")
                                              .replace(" away", "")) for k, v in b.items()}
    return blob
