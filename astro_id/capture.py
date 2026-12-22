"""The ``capture`` block (0.13.2, review 2026-12-21): the time, zone and site a frame was really solved with, and the
rule behind each, so Facet and the user can see and correct it.

One block, the same in the CLI frame result (``capture``) and in the annotation payload sent to Facet (beside
``quality``, ``facet/sync.annotation_payload``)::

    {"time_utc", "utc_offset_min", "zone", "time_rule", "zone_rule", "camera_time", "correction_s",
     "tolerance_min", "confirmed", "site_rule"}  (+ "site" only when the folder opts in: ``share_site = true``)

``site`` is off by default (privacy: a backyard position is not sent anywhere unless the user says so).
"""
from __future__ import annotations

from datetime import datetime, timezone

CONFIRMED_SOURCES = ("config", "facet")   # identify's trusted clock (a set time, or camera time + a stated offset)


def is_edit_time(fr: dict) -> bool:
    """The one rule (0.15.0, #15): this frame's time is only when its file was last changed. No output may show it as the
    photo's time or judge the camera clock by it. A date from the sky or set by the user is a real time. ``fr``: a frame
    result, or its saved calibration (``edit_time``, or its steps)."""
    return fr.get("time_source") == "exif" and (
        bool(fr.get("edit_time")) or (fr.get("clock") or {}).get("note") == "edit_time"
        or any((s.get("data") or {}).get("clock_note") == "edit_time" for s in fr.get("steps") or [] if isinstance(s, dict)))


def time_line(fr: dict) -> str:
    """The time line drawn on a labeled copy."""
    if is_edit_time(fr):
        return "time not in the photo"
    return f"time {fr['true_time']} +/- {fr['time_tolerance_min']} min ({fr['time_source']})"


def base(fc, exif) -> dict:
    """What the frame's time and site setup says before solving (``pipeline._frame_time``)."""
    raw = getattr(exif, "datetime_original", None)
    if getattr(fc, "clock_note", None) == "edit_time":
        raw = None      # only when the file was last changed: not the camera's time
    out = {"camera_time": raw.replace(microsecond=0).isoformat() if raw is not None else None,
           "zone_rule": getattr(fc, "zone_rule", None), "site_rule": getattr(fc, "site_rule", None),
           "tolerance_min": fc.tolerance_min, "_zone": getattr(fc, "timezone", None)}
    if getattr(fc, "zone_note", None):
        out["zone_note"] = fc.zone_note
    if getattr(fc, "share_site", False) and fc.site is not None:
        out["site"] = {"lat": round(fc.site.lat, 6), "lon": round(fc.site.lon, 6),
                       "elev_m": round(float(fc.site.elev_m or 0.0), 1)}
    return out


def _zone_text(t: datetime, zone_name: str | None) -> str | None:
    if zone_name:
        return zone_name
    z = t.strftime("%z")
    return f"{z[:3]}:{z[3:]}" if z else None


def finish(fr: dict, zone_name: str | None = None) -> dict | None:
    """The full block from the finished frame (its ``true_time``, ``time_rule``, ``time_source``); None when the
    frame never got a time setup (it failed before)."""
    b = fr.get("capture")
    if not isinstance(b, dict):
        return None
    out = {k: v for k, v in b.items() if k not in ("_zone",)}
    zone_name = zone_name or b.get("_zone") or b.get("zone")   # a second call keeps the first one's zone name
    t = None
    if fr.get("true_time"):
        try:
            t = datetime.fromisoformat(fr["true_time"])
        except ValueError:
            t = None
    off = t.utcoffset() if t is not None else None
    out["time_utc"] = (t.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
                       if t is not None and off is not None else None)
    out["utc_offset_min"] = int(off.total_seconds() // 60) if off is not None else None
    out["zone"] = _zone_text(t, zone_name) if t is not None else None
    out["time_rule"] = fr.get("time_rule")
    if fr.get("time_source") == "clock":
        out["zone_rule"] = None    # the PC clock: no zone was applied to a photo wall time
    cam = b.get("camera_time")
    if t is not None and cam and fr.get("time_source") not in ("sky", "clock"):
        out["correction_s"] = int(round((t.replace(tzinfo=None) - datetime.fromisoformat(cam)).total_seconds()))
    else:
        out["correction_s"] = None
    out["confirmed"] = fr.get("time_source") in CONFIRMED_SOURCES and bool(fr.get("true_time"))
    tol = out.get("tolerance_min")
    if isinstance(tol, float) and tol.is_integer():
        out["tolerance_min"] = int(tol)
    order = ("time_utc", "utc_offset_min", "zone", "time_rule", "zone_rule", "camera_time", "correction_s",
             "tolerance_min", "confirmed", "site_rule", "site", "zone_note")
    return {k: out[k] for k in order if k in out}
