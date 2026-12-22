"""Clock-offset and tolerance parsing, true-time computation."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_OFFSET_RE = re.compile(
    r"^\s*(?P<sign>[+-])?\s*(?:(?P<d>\d+(?:\.\d+)?)\s*d)?\s*(?:(?P<h>\d+(?:\.\d+)?)\s*h)?\s*"
    r"(?:(?P<m>\d+(?:\.\d+)?)\s*m(?:in)?)?\s*(?:(?P<s>\d+(?:\.\d+)?)\s*s)?\s*$",
    re.IGNORECASE,
)
_HMS_RE = re.compile(r"^\s*(?P<sign>[+-])?\s*(?:(?P<d>\d+)\s*d\s*)?(?P<h>\d+):(?P<m>\d{2})(?::(?P<s>\d{2}))?\s*$")


def parse_offset(text: str | None) -> timedelta:
    """'+2559d11h08m', '-1h30m', '90m', '2559d 11:08', '-00:30' -> timedelta. Empty -> 0."""
    if text is None or str(text).strip() == "":
        return timedelta(0)
    s = str(text).strip()
    m = _HMS_RE.match(s)
    if m:
        td = timedelta(days=int(m["d"] or 0), hours=int(m["h"]), minutes=int(m["m"]), seconds=int(m["s"] or 0))
        return -td if m["sign"] == "-" else td
    m = _OFFSET_RE.match(s)
    if not m or not any(m[k] for k in ("d", "h", "m", "s")):
        raise ValueError(f"cannot parse clock offset {text!r} (expected e.g. +2559d11h08m)")
    td = timedelta(days=float(m["d"] or 0), hours=float(m["h"] or 0), minutes=float(m["m"] or 0),
                   seconds=float(m["s"] or 0))
    return -td if m["sign"] == "-" else td


def format_offset(td: timedelta) -> str:
    sign = "-" if td < timedelta(0) else "+"
    total = abs(int(td.total_seconds()))
    d, rem = divmod(total, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    out = sign + (f"{d}d" if d else "") + (f"{h}h" if h or d else "") + f"{m:02d}m"
    return out + (f"{s:02d}s" if s else "")


def parse_tolerance(text) -> float:
    """'15m', '15', '1h', '90s', 15 -> minutes (float)."""
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).strip().lower()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(m|min|h|s)?$", s)
    if not m:
        raise ValueError(f"cannot parse time tolerance {text!r} (expected e.g. 15m)")
    v = float(m.group(1))
    unit = m.group(2) or "m"
    return v * 60 if unit == "h" else v / 60 if unit == "s" else v


_FIXED_RE = re.compile(r"^(?:UTC|GMT)?\s*(?P<sign>[+-])(?P<h>\d{1,2}):?(?P<m>\d{2})?$", re.IGNORECASE)


def get_tz(name: str | None) -> tzinfo | None:
    """An IANA zone name ("Europe/Paris", "UTC"), or a fixed offset ("+02:00", "-0700", "UTC+2"; 0.13.2: a camera
    clock left on a fixed offset); None when it is neither."""
    if not name:
        return None
    s = str(name).strip()
    m = _FIXED_RE.match(s)
    if m:
        h, mi = int(m["h"]), int(m["m"] or 0)
        if h > 14 or mi > 59:
            return None
        td = timedelta(hours=h, minutes=mi)
        return timezone(-td if m["sign"] == "-" else td)
    try:
        return ZoneInfo(s)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def dst_note(naive: datetime, tz: tzinfo | None) -> str | None:
    """0.13.2 (review 2026-12-21): ``"gap"`` when this wall time does not exist in ``tz`` (the hour skipped when the
    clocks go forward), ``"fold"`` when it exists twice (the hour repeated when they go back; the first is used),
    else None. A fixed offset or no zone has neither."""
    if tz is None or naive is None or not isinstance(tz, ZoneInfo):
        return None
    a, b = naive.replace(tzinfo=tz, fold=0), naive.replace(tzinfo=tz, fold=1)
    if a.utcoffset() == b.utcoffset():
        return None
    back = a.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None)
    return "gap" if back != naive.replace(tzinfo=None) else "fold"


DST_WORDS = {"gap": "{t} does not exist in {zone} (the clocks went forward that night): read as {used}",
             "fold": "{t} happened twice in {zone} (the clocks went back that night): the first one is used"}


def system_local(naive: datetime) -> datetime:
    """This PC's zone for that date (one place, so a test can stand in for a PC elsewhere)."""
    return naive.astimezone()


def localize(naive: datetime, tz: tzinfo | None) -> datetime:
    """A naive wall time in ``tz`` (aware); no zone = this PC's zone for that date. A time in a DST gap is moved
    forward the way the clocks were (``fold=0``), an ambiguous one is the first (``fold=0``); :func:`dst_note`
    says which."""
    if naive.tzinfo is not None:
        return naive
    if tz is None:
        return system_local(naive)
    t = naive.replace(tzinfo=tz, fold=0)
    if dst_note(naive, tz) == "gap":
        t = t.astimezone(timezone.utc).astimezone(tz)   # normalised: 02:30 in a skipped hour -> 03:30
    return t


def true_time(exif_dt: datetime, offset: timedelta, tz_name: str | None, exif_utc_offset: timedelta | None = None,
              tz_set: bool = False) -> datetime:
    """Camera-local EXIF time + offset, made timezone-aware.

    Zone, first that applies: a zone the user set (``tz_set``: --timezone, the photo's own ``timezone``, or the
    folder's when the photo has no EXIF offset; ``config.resolve`` decides); the camera's own UTC offset from EXIF
    OffsetTimeOriginal / OffsetTime (``exif_utc_offset``); ``tz_name`` (the site's zone); the system's local zone for
    that date (DST-correct)."""
    naive = exif_dt + offset
    if exif_utc_offset is not None and not tz_set:
        return naive.replace(tzinfo=timezone(exif_utc_offset))
    return localize(naive, get_tz(tz_name))


def window(t: datetime, tol_min: float, steps: int = 5) -> list[datetime]:
    """Evenly spaced samples over [t - tol, t + tol] (always includes the ends and t)."""
    if tol_min <= 0:
        return [t]
    n = max(3, steps | 1)
    return [t + timedelta(minutes=tol_min * (2 * i / (n - 1) - 1)) for i in range(n)]


def iso(t: datetime | None) -> str | None:
    if t is None:
        return None
    return t.replace(microsecond=0).isoformat()


def to_utc(t: datetime) -> datetime:
    return t.astimezone(timezone.utc)
