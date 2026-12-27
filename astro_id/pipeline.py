"""Per-frame pipeline: EXIF time -> solve -> identify -> overlay -> contract dict + CSV rows."""
from __future__ import annotations

import csv
import json
import logging
import os
import traceback
from datetime import datetime, timedelta
from pathlib import Path

from . import catalogs  # noqa: F401  (sets the catalogue downloads)
from . import config as cfgmod
from .core.identify import Identification, identify
from .imageio import choose_source, read_exif
from .core.annotations import build_annotations, legend_text
from .overlay import draw_overlay
from .solve import solve_image
from . import capture as capturemod
from .capture import is_edit_time, time_line
from .timeutil import format_offset, iso, true_time

log = logging.getLogger("astro_id")

CSV_NAME = "astro-id-report.csv"
RESULTS_NAME = "astro-id-results.json"
CONTRACT_VERSION = 1
CSV_FIELDS = ["file", "true_time", "time_source", "tolerance_min", "best_fit_time", "time_flag", "solved",
              "solver", "grade", "stars", "rms_px", "lim_mag", "center_ra_deg", "center_dec_deg", "object",
              "kind", "confidence", "tier", "level", "magnitude", "parent", "member_of", "taggable", "x", "y",
              "alt_min_deg", "sep_to_source_deg", "stack_of", "error", "position_err_px", "held"]


def posix(p: Path | str | None) -> str | None:
    if p is None:
        return None
    s = str(p)
    if not s.startswith("\\\\"):
        try:
            s = str(Path(s).resolve())
        except OSError:
            pass
    return s.replace("\\", "/")


def default_overlay_dir(folder: Path) -> Path:
    return folder.parent / f"{folder.name}-annotated"


def empty_frame(path: Path) -> dict:
    return {
        "file": posix(path), "solved": False, "solver": None, "grade": None, "rms_px": None, "stars": 0,
        "center_ra_deg": None, "center_dec_deg": None, "fov_deg": None, "true_time": None,
        "time_tolerance_min": None, "time_source": "exif", "best_fit_time": None, "time_flag": None,
        "overlay": None, "error": None, "stack_of": None, "objects": [], "annotations": None, "solve_source": None,
        "best_fit_delta_min": None, "quality": None, "warnings": [], "time_hint": None, "planet_fit": None,
        "date_fit": None, "steps": [],
        # 0.12.8 tiered debug notes (steps.explain): tier 1 of the frame, the time used, the engine version
        "verdict": None, "summary": None, "cause_code": None, "cause": None, "next_step": None, "solve_trust": None,
        "solve_check": None, "assumed_time": None, "made_by": None,
        # 0.12.19: the camera (EXIF Make + Model), the per-camera clock note, and "the zone was this PC's guess"
        "camera": None, "clock": None, "zone_guess": False,
        # 0.15.0: EXIF Orientation of this photo; every pixel in the result is a stored one, not turned by it
        "orientation": 1,
        # 0.13.2: the time, zone and site really used, with their rules (astro_id/capture.py, CONTRACT "capture")
        "capture": None,
    }


WARN_NO_OFFSET = ("no clock offset configured: the EXIF time is used as is, so Sun, Moon and planets are "
                  "held (not tagged) unless the photo shows them on their own source")
WARN_OTHER_CAMERA = ("the folder's clock offset is for {clock} and this photo is from {camera}: its EXIF time is "
                     "used as is, so Sun, Moon and planets are held (not tagged) unless the photo shows them")
WARN_EDIT_TIME = ("this photo has no capture time, only the time its file was last changed (EXIF DateTime), so Sun, Moon "
                  "and planets are held (not tagged) unless the photo shows them; set the photo's time to fix it")
WARN_NO_SITE = ("no site (position): Sun, Moon and planets are computed from the geocentre (the Moon can be up to "
                "~1 deg off, in its position_err_px) and nothing is checked against the horizon; no default site is "
                "assumed")
WARN_NO_EXIF_TIME = ("no EXIF DateTimeOriginal: Sun, Moon and planets were computed for the current clock time "
                     "and are held (not tagged)")
WARN_SKY_BELOW = ("this frame's sky was below the horizon at the recorded time ({time}, field centre {alt:+.0f} deg): "
                  "the camera clock or the site is probably wrong; set a clock offset (or use Auto). Stars, "
                  "constellations and deep-sky objects come from the plate solve and are kept at full confidence; "
                  "Sun, Moon and planets are held (not tagged)")
_warned: set[str] = set()   # each distinct message is logged once per run; every frame still carries it


def planet_fit_warning(body: str, delta_min: float, applied: bool = False, edited: bool = False) -> str:
    """Plain words for a planet that sits where it was at another time than the photo's clock says.

    ``applied``: the planet was placed on its disc and the other moving bodies use the fitted time. ``edited``: the photo
    has only the time its file was last changed, so this says nothing about the camera clock."""
    span = abs(delta_min)
    amount = f"about {round(span / 60)} h" if span >= 90 else f"about {round(span)} min"
    if edited:
        return (f"the photo has no capture time; {body} shows it was taken {amount} {'before' if delta_min < 0 else 'after'} the "
                "time its file was last changed" + (" (the other planets and the Moon use that time)" if applied else "")
                + "; set the photo's time to make it exact")
    if applied:
        return (f"{body} was placed on its disc in the photo: the camera clock or its time zone looks {amount} off "
                f"(the other planets and the Moon use that time too); set the clock offset in 1. Folder info (Time) to make it exact")
    side = "earlier" if delta_min < 0 else "later"
    return (f"{body} sits where it was {amount} {side} than the photo's clock says: the camera clock or its "
            "time zone is probably off; set the clock offset in 1. Folder info (Time)")


def reset_warnings() -> None:
    _warned.clear()


def _warn(fr: dict, msg: str) -> None:
    fr.setdefault("warnings", []).append(msg)
    if msg not in _warned:
        _warned.add(msg)
        log.warning("%s", msg)


def _quality(path: Path, fr: dict, scale_deg: float | None, matched: int | None, enabled: bool) -> None:
    """Fill ``fr["quality"]`` (never raises: metrics are an extra, the frame keeps its tags without them)."""
    if not enabled:
        return
    try:
        from .quality import frame_quality

        fr["quality"] = frame_quality(path, scale_deg * 3600 if scale_deg else None, matched)
    except Exception as exc:
        log.warning("%s: quality metrics failed (%s)", path.name, exc)
        log.debug(traceback.format_exc())


def process(path: Path, offset_flag, tol_flag, site_flag, overlay_dir: Path | None, make_overlay: bool,
            use_fallback: bool, time_flag: str | None = None,
            tz_flag: str | None = None, policy_flags: dict | None = None, min_confidence: int = 65,
            ctx: dict | None = None, overlay_scores: bool = False,
            solve_source: str | None = None, quality: bool = True,
            overlay_lines: bool = True, solve_mode: str | None = None, hint_time: str | None = None,
            hint_site: str | None = None) -> tuple[dict, list[dict]]:
    """Solve and identify one frame. ``ctx`` (if given) receives the solution and identification,
    so a stacking sequence can reuse them."""
    fr = empty_frame(path)
    rows: list[dict] = []
    try:
        fc, exif, t_true = _frame_time(path, fr, offset_flag, tol_flag, site_flag, time_flag, tz_flag, policy_flags,
                                       solve_source, solve_mode, hint_time=hint_time, hint_site=hint_site)
        t_ep = t_true or datetime.now().astimezone()
        epoch = t_ep.year + (t_ep.timetuple().tm_yday - 0.5) / 365.25
        src, crop = choose_source(path, exif, fc.solve_source)
        fr["solve_source"] = "raw" if src != path else "jpg"
        # the speed choice only when it is not the default, so callers and test doubles of solve_image keep working
        mode_kw = {"mode": fc.solve_mode} if fc.solve_mode != "full" else {}
        sol = solve_image(path, exif, use_fallback=use_fallback, epoch=epoch, source=src, raw_crop=crop, **mode_kw)
        for a in sol.attempts:
            log.debug("  %s", a)
        fr["stars"] = int(sol.matched if sol.solved else (len(sol.det) if sol.det is not None else 0))
        if sol.solved:
            from .stack import _center_scale_deg

            scale = _center_scale_deg(sol)
        else:
            from .core.solve import pixel_scale_deg

            scale = pixel_scale_deg(exif, exif.width, exif.height)
        _quality(path, fr, scale, int(sol.matched) if sol.solved else None, quality)
        if not sol.solved:
            fr["error"] = sol.error or "no plate solution"
            fr["steps"] = _steps(path, sol, exif, fc, t_true, None, min_confidence, fr["error"])
            _explain(fr)
            log.info("%s: not solved (%s)", path.name, fr["error"])
            rows.append(_row(fr, None, sol))
            return fr, rows
        from .glow import measure as measure_glow

        sol.glow = measure_glow(src, sol.width, sol.psf_px, crop)  # extended-light evidence for deep-sky objects
        ra, dec = sol.center
        fw, fh = sol.fov_deg()
        fr.update(solved=True, solver=sol.solver, grade=sol.grade, rms_px=sol.rms_px, center_ra_deg=round(ra, 3),
                  center_dec_deg=round(dec, 3), fov_deg=[round(fw, 1), round(fh, 1)])
        for note in getattr(sol, "notes", []):
            _warn(fr, note)
        date_fit = _date_fit(path, src, crop, sol, fc, exif, t_true, fr)
        time_source = fc.time_source
        if date_fit is not None and date_fit.accepted:
            t_true = date_fit.time
            time_source = "sky"
            fr["time_rule"] = "sky"
        elif t_true is None:
            fr["error"] = "no EXIF DateTimeOriginal: Sun, Moon and planets computed for the current clock time"
            t_true = datetime.now().astimezone()
            # B-E6: the PC clock is never a confirmed time, whatever clock offset the folder states (identify caps
            # the bodies at candidate and checks no horizon; a clear planet fit may overrule it)
            time_source = "clock"
        ident: Identification = identify(sol, t_true, fc.tolerance_min, fc.site, time_source, fc.policy,
                                         min_confidence, clock_default=time_source == "config"
                                         and fc.time_override is None and not fc.offset)
        if date_fit is not None and date_fit.accepted:
            from .planetdate import place_bodies

            place_bodies(ident, date_fit, sol, fc.site)
        if ctx is not None:
            ctx.update(sol=sol, ident=ident)
        fr["objects"] = [o.as_dict() for o in ident.objects]
        fr["best_fit_time"] = iso(ident.best_fit_time.astimezone(t_true.tzinfo)) if ident.best_fit_time else None
        edited = is_edit_time(fr)          # nothing below may judge the clock by an edit time
        if ident.best_fit_time and fr["true_time"] and fr["time_source"] != "sky" and not edited:  # a sky date is not the clock
            fr["best_fit_delta_min"] = round((ident.best_fit_time - t_true).total_seconds() / 60, 1)
        fr["time_flag"] = None if edited else ident.time_flag
        pf = ident.planet_fit
        if pf is not None and fr["true_time"]:
            fr["planet_fit"] = {"body": pf.body, "best_fit_time": iso(pf.best_fit_time.astimezone(t_true.tzinfo)),
                                "delta_min": pf.delta_min, "uncertainty_min": pf.uncertainty_min,
                                "outside": bool(pf.outside), "clear": bool(pf.clear), "applied": bool(pf.applied)}
            if pf.outside:
                _warn(fr, planet_fit_warning(pf.body, pf.delta_min, pf.applied, edited))
        if ident.sky and ident.sky["below_horizon"] and not edited:
            fr["time_hint"] = {"code": "sky_below_horizon", "time": iso(t_true),
                               "field_alt_deg": ident.sky["field_alt_deg"],
                               "stars_below_fraction": ident.sky["stars_below_fraction"]}
            _warn(fr, WARN_SKY_BELOW.format(time=iso(t_true), alt=ident.sky["field_alt_deg"]))
        fr["annotations"] = _annotations(ident.objects, sol, sol.width, sol.height, legend_text(
            t_true if fr["true_time"] and not edited else None, fr["time_tolerance_min"], sol.solver, sol.grade, fr["stars"]))
        if make_overlay:
            od = overlay_dir or default_overlay_dir(path.parent)
            out = od / f"{path.stem}_astro.jpg"
            legend = [
                path.name,
                time_line(fr),
                f"solve {sol.solver} grade {sol.grade}: {sol.matched} stars, rms {sol.rms_px} px",
            ]
            if fr["best_fit_time"]:
                legend.append(f"best-fit time (Moon) {fr['best_fit_time']}" + (" OUTSIDE tolerance" if fr["time_flag"] else ""))
            draw_overlay(path, out, sol.width, ident.objects, legend, scores=overlay_scores, lines=overlay_lines)
            fr["overlay"] = posix(out)
        for o in ident.objects:
            rows.append(_row(fr, o, sol))
        fr["assumed_time"] = iso(t_true)
        fr["steps"] = _steps(path, sol, exif, fc, t_true if fr["true_time"] else None, ident, min_confidence,
                             date_fit=date_fit, t_used=t_true)
        _explain(fr)
        log.info("%s: solved %s grade %s, %d stars, rms %.2f px, %d objects", path.name, sol.solver, sol.grade,
                 sol.matched, sol.rms_px, len(ident.objects))
        for name, c in ident.checks.items():
            log.info("  %s: predicted vs nearest detected source %.3f deg (%s)", name, c["sep_deg"],
                     "found" if c["found"] else "not found")
    except Exception as exc:  # one bad frame never stops the run
        log.error("%s: %s", path.name, exc)
        log.debug(traceback.format_exc())
        fr["error"] = f"{type(exc).__name__}: {exc}"[:200]
        # 1.0.1: an error after the plate solved (identify, the labels: seen as a MemoryError) left the frame
        # "solved" with no objects and no labels, so Facet got plate-solved and nothing else. It did not finish:
        # it is a failed frame (solve it again), never a solved one.
        fr["solved"] = False
        fr["objects"] = []
        _explain(fr)
        rows.append(_row(fr, None, None))
    return fr, rows


def _explain(fr: dict) -> None:
    """0.12.8 owner "the debug should be tiered": tier 1 of the debug notes on the frame (``steps.explain``)."""
    from . import __version__
    from . import steps as stepsmod

    try:
        fr["capture"] = capturemod.finish(fr)
    except Exception as exc:  # noqa: BLE001 - the block never costs the frame
        log.warning("%s: capture block failed (%s)", Path(fr.get("file") or "?").name, exc)
        fr["capture"] = None
    try:
        fr["made_by"] = __version__
        fr.update(stepsmod.explain(fr))
        stepsmod.settle_levels(fr.get("steps") or [], fr.get("cause_code"))
        log.info("%s: %s %s Next: %s", Path(fr.get("file") or "?").name, fr["summary"], fr["cause"], fr["next_step"])
    except Exception as exc:  # noqa: BLE001 - notes never cost the frame
        log.warning("%s: debug summary failed (%s)", Path(fr.get("file") or "?").name, exc)
        log.debug(traceback.format_exc())


def _steps(path: Path, sol, exif, fc, t_true, ident, min_confidence: int, error: str | None = None,
           date_fit=None, t_used=None) -> list[dict]:
    """The frame's decision trail (``steps.build``), also logged at INFO; a failure here never costs the frame."""
    from . import steps as stepsmod

    try:
        out = stepsmod.build(sol, exif, fc, t_true, ident, min_confidence, error, date_fit=date_fit, t_used=t_used)
    except Exception as exc:
        log.warning("%s: decision trail failed (%s)", path.name, exc)
        log.debug(traceback.format_exc())
        return []
    stepsmod.log_steps(path.name, out)
    return out


def _date_fit(path: Path, src, crop, sol, fc, exif, t_true, fr: dict):
    """The planet date search (``planetdate.run``, plan 2026-12-15-planet-date) for a solved frame with no capture time;
    an accepted date becomes the frame's time (``time_source`` "sky") with a plain note. Never raises."""
    from .planetdate import run

    edited = getattr(fc, "clock_note", None) == "edit_time"     # no capture time: the sky may overrule it
    try:
        fit = run(sol, src, crop, fc.site, t_true, fc.tolerance_min,
                  exif.datetime_original is not None and not edited)
    except Exception as exc:  # noqa: BLE001 - a failed search leaves the frame as it was
        log.warning("%s: planet date search failed (%s)", path.name, exc)
        log.debug(traceback.format_exc())
        return None
    if fit is None:
        return None
    if edited:
        fit.set_time = None     # #23: a file's last-change time is no time the user set
    fr["date_fit"] = fit.as_dict()
    if fit.accepted:
        fr["true_time"] = iso(fit.time)
        fr["time_source"] = "sky"
        fr["warnings"] = [w for w in fr.get("warnings", []) if w not in (WARN_NO_EXIF_TIME, WARN_EDIT_TIME)]
        what = "the time its file was last changed" if edited else "the time set for this photo"
        _warn(fr, fit.note() + (f" ({what} disagrees with the sky; used for this photo only)"
                                if fit.trigger == "set_time_contradicted" else "")
              + "; the Sun, Moon and planets use that time")
    return fit


def _parse_iso(v):
    try:
        return datetime.fromisoformat(v) if v else None
    except ValueError:
        return None


def _annotations(objs, sol, width, height, legend, xform=None):
    """The annotations payload; a failure here never costs the frame its tags."""
    try:
        return build_annotations(objs, sol, width, height, legend, xform)
    except Exception as exc:
        log.warning("annotations failed (%s)", exc)
        log.debug(traceback.format_exc())
        return None


def _clock_for_camera(fc, camera: str | None, has_time: bool):
    """0.12.19 (owner 2026-12-18: "different dates and times, and same offset"): a clock offset belongs to one camera
    clock. With the folder's ``clock_camera`` set, a photo from that camera gets the offset ("camera_match"); a photo
    from another camera ("other_camera") or with no camera name ("camera_unknown", reviewed with Fable: a wrong shift
    is silent, a held body is visible) keeps its EXIF time as is (time source "exif": Sun, Moon and planets held).
    No ``clock_camera``: every photo gets the offset, as before. A set time (``--time``) is not touched."""
    import dataclasses

    if (not fc.clock_camera or fc.photo_offset or fc.time_override is not None or not has_time
            or fc.time_source != "config" or not fc.offset):
        # a zero offset ("the camera clock was right") shifts nothing: it stays the folder-wide statement it was
        # before 0.12.19, so a For camera choice alone never holds other cameras' bodies (review 2026-12-18)
        return fc
    if cfgmod.same_camera(camera, fc.clock_camera):
        return dataclasses.replace(fc, clock_note="camera_match")
    return dataclasses.replace(fc, offset=timedelta(0), time_source="exif", time_rule="exif",
                               clock_note="other_camera" if camera else "camera_unknown")


def _frame_time(path: Path, fr: dict, offset_flag, tol_flag, site_flag, time_flag, tz_flag, policy_flags,
                solve_source=None, solve_mode=None, hint_time=None, hint_site=None):
    exif = read_exif(path)
    # 0.13.0: the per-photo layers (its own file, the folder file's [photos], hints, XMP, its EXIF GPS) in one rule
    fc = cfgmod.resolve(path.parent, offset_flag, tol_flag, site_flag, time_flag, tz_flag, policy_flags,
                        solve_source, solve_mode, photo=path, exif=exif, hint_time=hint_time, hint_site=hint_site)
    fc = _clock_for_camera(fc, getattr(exif, "camera", None), exif.datetime_original is not None)
    fr["camera"] = getattr(exif, "camera", None)
    fr["orientation"] = getattr(exif, "orientation", 1)
    fr["time_rule"], fr["site_rule"] = fc.time_rule, fc.site_rule
    fr["capture"] = capturemod.base(fc, exif)   # finished in _explain, once the time used is known
    if fc.notes:
        fr["notes"] = fc.notes
    if fc.clock_note:
        fr["clock"] = {"camera": fr["camera"], "clock_camera": fc.clock_camera, "note": fc.clock_note}
    utc = getattr(exif, "utc_offset", None) if getattr(exif, "utc_offset", None) is not None else fc.xmp_zone
    if (exif.datetime_original is not None and fc.time_override is None and not fc.timezone_set
            and utc is None and not fc.timezone):
        # 0.12.19: the camera's wall time was read in this PC's zone (no zone in the file, none set, no site): a
        # planet or Moon fit then measures the zone difference too, so Auto must not turn it into a clock offset
        fr["zone_guess"] = True
    fr["time_tolerance_min"] = int(fc.tolerance_min) if float(fc.tolerance_min).is_integer() else fc.tolerance_min
    fr["time_source"] = fc.time_source
    t_true = None
    if fc.time_override is not None:
        t_true = fc.time_override
        fr["true_time"] = iso(t_true)
    elif exif.datetime_original is not None:
        t_true = true_time(exif.datetime_original, fc.offset, fc.timezone, utc, fc.timezone_set)
        fr["true_time"] = iso(t_true)
    log.info("%s: true time %s (offset %s, %s)", path.name, fr["true_time"], format_offset(fc.offset), fc.time_source)
    if fc.time_override is None and exif.datetime_original is None:
        # 0.12.8: "clock" = no photo time, the current clock is used; "config" was stored here before and also meant
        # "a clock offset is set" (0.12.12, B-E6: identify gets "clock" too, so the PC clock is never confirmed)
        fr["time_source"] = "clock"
        fr["time_rule"] = "clock"
        _warn(fr, WARN_NO_EXIF_TIME)
    elif fc.clock_note in ("other_camera", "camera_unknown"):
        _warn(fr, WARN_OTHER_CAMERA.format(clock=fc.clock_camera, camera=fr.get("camera") or "an unknown camera"))
    elif fc.clock_note == "edit_time":
        _warn(fr, WARN_EDIT_TIME)
    elif fc.time_source == "exif":
        _warn(fr, WARN_NO_OFFSET)
    if fc.site is None:
        _warn(fr, WARN_NO_SITE)
    if fc.zone_warning and fr.get("true_time"):
        _warn(fr, fc.zone_warning)   # 0.13.2: a wall time in a DST gap or fold
    return fc, exif, t_true


def process_copy(path: Path, rep_fr: dict, rep_sol, rep_ident: Identification, m, offset_flag, tol_flag, site_flag,
                 overlay_dir: Path | None, make_overlay: bool, tz_flag: str | None = None,
                 policy_flags: dict | None = None, overlay_scores: bool = False,
                 quality: bool = True, overlay_lines: bool = True) -> tuple[dict, list[dict]]:
    """A stacking-sequence frame whose pointing matches the representative: reuse its objects."""
    from .stack import map_objects

    fr = empty_frame(path)
    rows: list[dict] = []
    try:
        fc, exif, t_true = _frame_time(path, fr, offset_flag, tol_flag, site_flag, None, tz_flag, policy_flags)
        objs = map_objects(rep_ident.objects, m, rep_sol.width, rep_sol.height)
        cx, cy = m.inverse([(rep_sol.width - 1) / 2], [(rep_sol.height - 1) / 2])
        c = rep_sol.wcs.pixel_to_world(float(cx[0]), float(cy[0]))
        fr.update(solved=True, solver="stack-copy", grade=rep_fr["grade"], rms_px=round(m.rms_px, 2),
                  stars=int(m.pairs), center_ra_deg=round(float(c.ra.deg), 3), center_dec_deg=round(float(c.dec.deg), 3),
                  fov_deg=rep_fr["fov_deg"], solve_source=rep_fr.get("solve_source"), best_fit_time=None, time_flag=None, stack_of=rep_fr["file"],
                  objects=[o.as_dict() for o in objs])
        from .stack import _center_scale_deg

        _quality(path, fr, _center_scale_deg(rep_sol), int(m.pairs), quality)
        log.info("%s: stack-copy of %s (shift %.2f deg, %d pairs)", path.name, Path(rep_fr["file"]).name,
                 m.offset_deg, m.pairs)
        from .steps import step, time_steps

        fr["steps"] = [step("solve", f"Same sky as {Path(rep_fr['file']).name}: matched {int(m.pairs)} stars to it "
                                     f"(shift {m.offset_deg:.2f} deg, fit error {m.rms_px:.2f} px) and reused its "
                                     "solution", stack_of=Path(rep_fr["file"]).name, pairs=int(m.pairs),
                            shift_deg=round(float(m.offset_deg), 3), rms_px=round(float(m.rms_px), 2))]
        fr["steps"][0]["level"] = "ok"
        if is_edit_time(fr):
            fr["steps"] += [s | {"level": "note"} for s in time_steps(fc, exif, t_true)]
        _explain(fr)
        fr["annotations"] = _annotations(objs, rep_sol, rep_sol.width, rep_sol.height, legend_text(
            None if is_edit_time(fr) else _parse_iso(fr["true_time"]), fr["time_tolerance_min"], "stack-copy", rep_fr["grade"], int(m.pairs)),
            xform=m.apply)
        if make_overlay:
            od = overlay_dir or default_overlay_dir(path.parent)
            out = od / f"{path.stem}_astro.jpg"
            legend = [path.name, time_line(fr),
                      f"stack-copy of {Path(rep_fr['file']).name}: shift {m.offset_deg:.2f} deg, {m.pairs} stars matched"]
            draw_overlay(path, out, rep_sol.width, objs, legend, scores=overlay_scores, lines=overlay_lines)
            fr["overlay"] = posix(out)
        for o in objs:
            rows.append(_row(fr, o, rep_sol))
    except Exception as exc:
        log.error("%s: %s", path.name, exc)
        log.debug(traceback.format_exc())
        fr = empty_frame(path) | {"error": f"{type(exc).__name__}: {exc}"[:200]}
        rows = [_row(fr, None, None)]
    return fr, rows


def _row(fr: dict, o, sol) -> dict:
    return {
        "file": Path(fr["file"]).name, "true_time": fr["true_time"], "time_source": fr["time_source"],
        "tolerance_min": fr["time_tolerance_min"], "best_fit_time": fr["best_fit_time"], "time_flag": fr["time_flag"],
        "solved": fr["solved"], "solver": fr["solver"], "grade": fr["grade"], "stars": fr["stars"],
        "rms_px": fr["rms_px"], "lim_mag": round(sol.lim_mag, 2) if sol is not None and sol.lim_mag else None,
        "center_ra_deg": fr["center_ra_deg"], "center_dec_deg": fr["center_dec_deg"],
        "object": o.name if o else None, "kind": o.kind if o else None, "confidence": o.confidence if o else None,
        "tier": o.tier if o else None, "level": o.level if o else None,
        "magnitude": None if o is None or o.mag is None or o.kind == "constellation" else round(o.mag, 2),
        "parent": o.parent if o else None, "member_of": o.member_of if o else None,
        "taggable": (bool(o.taggable) and not o.held) if o else None, "x": None if o is None or o.x is None else round(o.x, 1),
        "y": None if o is None or o.y is None else round(o.y, 1),
        "alt_min_deg": None if o is None or o.alt_min is None else round(o.alt_min, 2),
        "sep_to_source_deg": None if o is None or o.sep_deg is None else round(o.sep_deg, 3),
        "stack_of": Path(fr["stack_of"]).name if fr.get("stack_of") else None, "error": fr["error"],
        "position_err_px": None if o is None or o.position_err_px is None else round(float(o.position_err_px), 1),
        "held": o.held if o else None,
    }


def write_csv(path: Path, rows: list[dict]) -> Path:
    """Write the report, keeping rows of other files already in it: a single-file run (the Facet
    catch-up) replaces only its own frames, never the rest of the folder's report."""
    path.parent.mkdir(parents=True, exist_ok=True)
    mine = {r["file"] for r in rows}
    keep: list[dict] = []
    if path.exists():
        try:
            with open(path, newline="", encoding="utf-8") as fh:
                keep = [r for r in csv.DictReader(fh) if r.get("file") and r["file"] not in mine]
        except (OSError, csv.Error, UnicodeDecodeError) as exc:
            log.warning("could not read existing report %s (%s); rewriting it", path, exc)
            keep = []
    merged = sorted(keep + list(rows), key=lambda r: str(r.get("file") or ""))  # stable: object order kept
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS, restval="", extrasaction="ignore")
        w.writeheader()
        for r in merged:
            w.writerow(r)
    return path


def write_results(path: Path, frames: list[dict]) -> Path:
    """Write the per-frame results next to the CSV report: ``{"contract": 1, "results": [<frame>, ...]}``, the same
    document ``solve --json`` prints. Like the report it keeps entries of other files already there (a single-file
    run replaces only its own frame), sorted by file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    mine = {f["file"] for f in frames}
    keep: list[dict] = []
    if path.exists():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            keep = [r for r in old.get("results", []) if isinstance(r, dict) and r.get("file") not in mine]
        except (OSError, ValueError, AttributeError) as exc:
            log.warning("could not read existing results %s (%s); rewriting it", path, exc)
    merged = sorted(keep + list(frames), key=lambda r: str(r.get("file") or ""))
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"contract": CONTRACT_VERSION, "results": merged}, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path
