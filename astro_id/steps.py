"""The decision trail of one frame (owner 2026-12-14): what the engine found, tried, accepted and corrected,
in order, as ``steps`` in the frame result.

Each step is ``{"text": plain sentence, "stage": detect|solve|time|site|correct|limit, "data": {numbers}}``:
the text is for a person, the data replays the decision. Public-safe (no paths), rounded and capped to stay
under ~4 KB a frame. ``log_steps`` writes the same lines to the log at INFO."""
from __future__ import annotations

import logging
from datetime import datetime

import numpy as np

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
    kind = "a disc-like source" if disc else "a star-like source"
    return step("detect", f"Found {n} sources (star size about {sol.psf_px:.1f} px); brightest is {kind} at "
                          f"({d.x[b]:.0f}, {d.y[b]:.0f})", **data)


def solve_steps(sol) -> list[dict]:
    """The ASTAP attempts: failed ones in one step (capped list), the one that solved in its own."""
    recs = [r for r in getattr(sol, "trail", []) if r.get("kind") == "astap"]
    out = []
    failed = [r for r in recs if r.get("result") != "solved"]
    if failed:
        fovs = ", ".join(f"{r['fov']:g}" for r in failed[:8]) + (" ..." if len(failed) > 8 else "")
        dbs = "/".join(sorted({_db(r) for r in failed}))
        out.append(step("solve", f"Tried {len(failed)} field sizes ({fovs} deg; 0 = blind) on {dbs}: no solution",
                        radius_deg=180, downsample="ASTAP auto",
                        attempts=[[r["label"], r["fov"], r.get("database"), r.get("elapsed_s"), r["result"]]
                                  for r in failed[:MAX_ATTEMPTS]],
                        more=max(0, len(failed) - MAX_ATTEMPTS)))
    for r in recs:
        if r.get("result") == "solved":
            out.append(step("solve", f"Tried a {r['fov']:g} deg field on {_db(r)} ({r['label']}): ASTAP solved it in "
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
        how = (f"checked by the narrow-field rule ({narrow['matched']} of {narrow['n11']} catalog stars to V 11 "
               f"on detections, false-accept {narrow['false_rate']:.0e})")
    else:
        how = f"{sol.matched} catalog stars, fit error {sol.rms_px} px"
    return step("solve", f"Accepted: grade {sol.grade}, {how}; field {fw:.2f} x {fh:.2f} deg", **data)


def time_steps(fc, exif, t_true: datetime | None) -> list[dict]:
    from .timeutil import format_offset, iso

    raw = getattr(exif, "datetime_original", None)
    if fc.time_override is not None:
        return [step("time", f"Photo time {iso(t_true)} as set for this photo, tolerance +/- {fc.tolerance_min:g} min",
                     time_source=fc.time_source, true_time=iso(t_true), tolerance_min=fc.tolerance_min)]
    if raw is None or t_true is None:
        return [step("limit", "No photo time in EXIF: Sun, Moon and planets use the current clock and are capped "
                              "at candidate", time_source=fc.time_source)]
    if fc.timezone_set:
        zsrc = "set for the folder"
    elif getattr(exif, "utc_offset", None) is not None:
        zsrc = "from the EXIF offset"
    elif fc.timezone:
        zsrc = "from the site"
    else:
        zsrc = "from the PC (none in the file)"
    off = t_true.utcoffset()
    zone = t_true.strftime("%z")
    zone = f"{zone[:3]}:{zone[3:]}" if zone else "?"
    shift = format_offset(fc.offset)
    clock = "no clock offset" if not fc.offset else f"clock offset {shift}"
    return [step("time", f"Photo time {raw:%H:%M} from EXIF, {clock}, zone {zone} {zsrc}; tolerance +/- "
                         f"{fc.tolerance_min:g} min",
                 exif_raw=raw.isoformat(), offset_applied=shift, zone=zone, zone_source=zsrc,
                 utc_offset_min=None if off is None else int(off.total_seconds() // 60),
                 time_source=fc.time_source, true_time=iso(t_true), tolerance_min=fc.tolerance_min)]


def site_step(fc) -> dict:
    s = fc.site
    if s is None:
        return step("site", "No site: Sun, Moon and planets come from the geocentre, nothing is checked against "
                            "the horizon, and their confidence is capped at 79 (the Moon 70)", site_set=False)
    return step("site", f"Site set ({s.lat:.2f}, {s.lon:.2f}): Sun, Moon and planets computed from it and checked "
                        "against the horizon", site_set=True, lat=_r(s.lat, 2), lon=_r(s.lon, 2),
                elev_m=_r(getattr(s, "elev_m", None), 0))


def correct_steps(ident, t_true: datetime | None, time_source: str) -> list[dict]:
    out = []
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
        clock = f"clock about {h:+.1f} h" if abs(h) >= 1 else f"clock about {pf.delta_min:+.0f} min"
        head = f"{pf.body} was {off:.0f} px off its disc: {clock} (+/- {pf.uncertainty_min:g} min)"
        if pf.applied:
            text = f"{head}; placed {pf.body} on its disc and timed the Moon and planets from it"
        elif not pf.outside:
            text = f"{pf.body} sits on its disc at the photo time ({clock}, within the tolerance): no correction"
        elif not pf.clear:
            text = f"{head}; not placed: the fit is ambiguous ({pf.guard}), warning only"
        else:
            text = f"{head}; not placed: the clock was set by the user ({time_source}), warning only"
        out.append(step("correct", text, **data))
    if ident.best_fit_time is not None and t_true is not None:
        d = (ident.best_fit_time - t_true).total_seconds() / 60
        flag = "outside the tolerance: flagged" if ident.time_flag else "within the tolerance"
        out.append(step("correct", f"The Moon fits best at {d:+.1f} min from the photo time ({flag})",
                        body="Moon", delta_min=_r(d), time_flag=ident.time_flag))
    if ident.sky and ident.sky.get("below_horizon"):
        out.append(step("correct", "This sky was below the horizon at the photo time: the clock or the site is wrong; "
                                   "Sun, Moon and planets capped at candidate",
                        field_alt_deg=ident.sky.get("field_alt_deg"),
                        stars_below_fraction=ident.sky.get("stars_below_fraction")))
    return out


def limit_step(sol, ident, min_confidence: int) -> dict:
    n_hi = sum(1 for o in ident.objects if o.confidence >= min_confidence)
    lim, how = sol.lim_mag, getattr(sol, "lim_method", None)
    lim_text = (f"faintest stars about V {lim:.1f} ({how})" if lim is not None
                else "faintest stars unknown (V 6 assumed)")
    return step("limit", f"Named {n_hi} of {len(ident.objects)} objects at {min_confidence}+; {lim_text}",
                named=n_hi, objects=len(ident.objects), min_confidence=min_confidence, lim_mag=_r(lim, 2),
                lim_method=how)


def build(sol, exif, fc, t_true, ident=None, min_confidence: int = 65, error: str | None = None) -> list[dict]:
    """The steps of one frame, in order. ``ident`` None: the frame did not solve (``error`` says why)."""
    out = [detect_step(sol, exif)] if sol is not None else []
    if sol is not None:
        out += solve_steps(sol)
    if ident is None:
        out.append(step("solve", f"Not solved: {error or 'no plate solution'}", error=error))
        return out[:MAX_STEPS]
    out.append(accepted_step(sol))
    out += time_steps(fc, exif, t_true)
    out.append(site_step(fc))
    out += correct_steps(ident, t_true, fc.time_source)
    out.append(limit_step(sol, ident, min_confidence))
    if len(out) > MAX_STEPS:  # keep the first and the last (the result)
        out = out[:MAX_STEPS - 1] + [out[-1]]
    return out


def log_steps(name: str, steps: list[dict]) -> None:
    for i, s in enumerate(steps, 1):
        log.info("%s: step %d %s: %s", name, i, s["stage"], s["text"])
