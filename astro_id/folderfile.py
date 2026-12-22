"""The info files (0.13.0): ``astro-id.toml`` per folder and ``<photo file>.astro-id.toml`` per photo.

Owner 2026-12-20: "lets do this the notes and about per photo or folder time. can be saved toml, yaml or xml or md",
then "let astro id support both one file per image and one file per folder! can be auto read. if per folder then all
info is common per folder, otherwise per image". TOML because people can read and edit it, it takes comments, and
Python's ``tomllib`` reads it; it is written by :func:`to_toml` / :func:`photo_toml` below for this fixed schema (no
new dependency).

Folder file ``astro-id.toml``::

    [folder]            notes, site, timezone, clock_offset, clock_camera
    [settings]          every other setting (tolerance, solve mode and source, labels, export, cull, ...)
    [photos."name"]     notes, time, site of one photo (optional; a photo file beside the photo wins)

Photo file ``<photo file name>.astro-id.toml`` (beside the photo; never the results sidecar ``.astro-id.json``)::

    notes, camera_time (a copy of the camera's time, for reading), time | clock_offset, timezone, site

In memory the folder file is the flat dict callers have always read (``site``, ``timezone``, ``clock_offset``,
``time_tolerance_min``, ... at the top level) plus ``notes``, ``time`` and ``photos`` ({file name: {...}}). Only the
functions here know the sections.
"""
from __future__ import annotations

import json
import math
import re
import tomllib
from datetime import date, datetime
from datetime import time as dtime

FOLDER_NAME = "astro-id.toml"
FOLDER_KEYS = ("notes", "site", "timezone", "clock_offset", "clock_camera")
PHOTO_KEYS = ("notes", "camera_time", "time", "clock_offset", "timezone", "site")
SITE_KEYS = ("lat", "lon", "elev_m", "name")
PHOTO_SUFFIX = ".astro-id.toml"

HEADER = """\
# astro-id folder info. Optional: only used to name the Sun, Moon and planets.
# Stars, constellations and deep-sky objects are named without any of it.
#
# [folder]          for every photo in this folder
# [settings]        what the astro-id page saved (solve mode, labels, export ...)
# [photos."name"]   one photo (a file "<photo>.astro-id.toml" beside the photo wins over it)
#
# Time used, first that applies: the photo's own file or [photos] time > XMP sidecar time >
# camera time + clock_offset > camera time as is > dated from the planets > this computer's clock.
# A real time for one photo goes under [photos."name"] (time = "...") or in its own file.
# Site used: the photo's own file or [photos] site > XMP sidecar GPS > the photo's GPS > folder site > none.
# Zone of every time of a photo: its own timezone > the camera's EXIF offset > folder timezone > the site's zone.
#
# You can edit this file in any text editor. astro-id rewrites it when it saves:
# this header stays, other comments you add are not kept.
"""

PHOTO_HEADER = """\
# astro-id info for one photo. Optional: only used to name the Sun, Moon and planets.
# It wins over the folder's astro-id.toml for this photo.
#
# time          the real time the photo was taken (with +hh:mm, or read in timezone / the site's zone)
# clock_offset  or: the camera clock error for this photo, added to camera_time (never both)
# camera_time   the camera's own time, copied from the photo for reference; astro-id does not read it back
#
# You can edit this file in any text editor. astro-id rewrites it when it saves:
# this header stays, other comments you add are not kept.
"""

FOLDER_COMMENTS = {
    "site": "lat, lon in degrees, elev_m in metres",
    "timezone": "the zone the camera clock was set to (IANA name, UTC or +hh:mm); the camera's EXIF offset wins",
    "clock_offset": "camera clock error added to every photo's camera time; \"\" = the clock was right",
    "clock_camera": "the camera the clock correction is for (EXIF Make + Model)",
}
PHOTO_COMMENTS = {
    "camera_time": "from the camera, for reference",
    "time": "the real time",
    "clock_offset": "camera clock error for this photo",
    "site": "lat, lon in degrees, elev_m in metres",
}

_BARE = re.compile(r"^[A-Za-z0-9_-]+$")
_SURROGATE = re.compile("[\ud800-\udfff]")


def _tstr(text: str) -> str:
    """A TOML basic string. A JSON string is one (\\" \\\\ \\n \\t \\uXXXX escapes), except that TOML also forbids a raw
    DEL (0x7f), and a lone surrogate cannot be written as UTF-8 (review 2026-12-20): both are escaped or replaced."""
    text = _SURROGATE.sub("\ufffd", str(text))
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


def _key(k: str) -> str:
    return k if _BARE.match(k) else _tstr(k)


def _value(v) -> str:
    """One TOML value (inline form). None values are dropped by the callers."""
    if isinstance(v, (datetime, date, dtime)):
        return json.dumps(v.isoformat())
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if math.isnan(v):
            return "nan"
        if math.isinf(v):
            return "inf" if v > 0 else "-inf"
        r = repr(v)
        return r if any(c in r for c in ".en") else r + ".0"
    if isinstance(v, str):
        return _tstr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_value(x) for x in v if x is not None) + "]"
    if isinstance(v, dict):
        items = [(k, x) for k, x in v.items() if x is not None]
        return "{ " + ", ".join(f"{_key(str(k))} = {_value(x)}" for k, x in items) + " }" if items else "{}"
    return _tstr(str(v))


def _site(v):
    """A site dict in a fixed key order, None values dropped."""
    if not isinstance(v, dict):
        return v
    out = {k: v[k] for k in SITE_KEYS if v.get(k) is not None}
    out.update({k: x for k, x in v.items() if k not in SITE_KEYS and x is not None})
    return out


def _entry_lines(entry: dict, comments: dict | None = None) -> list[str]:
    out = []
    for k in PHOTO_KEYS:
        v = entry.get(k)
        if v in (None, ""):
            continue
        out.append(f"{k} = {_value(_site(v) if k == 'site' else v)}"
                   + (f"   # {comments[k]}" if comments and k in comments else ""))
    out += [f"{_key(str(k))} = {_value(v)}" for k, v in entry.items() if k not in PHOTO_KEYS and v is not None]
    return out


def to_toml(cfg: dict) -> str:
    """The flat in-memory folder setup as the text of ``astro-id.toml``."""
    cfg = dict(cfg or {})
    photos = cfg.pop("photos", None)
    lines = [HEADER.rstrip("\n"), "", "[folder]"]
    for k in FOLDER_KEYS:
        v = cfg.pop(k, None)
        if v is None:
            continue
        lines.append(f"{k} = {_value(_site(v) if k == 'site' else v)}"
                     + (f"   # {FOLDER_COMMENTS[k]}" if k in FOLDER_COMMENTS else ""))
    settings = [(k, v) for k, v in cfg.items() if v is not None and not isinstance(v, dict)]
    tables = [(k, v) for k, v in cfg.items() if isinstance(v, dict)]
    if settings or tables:
        lines += ["", "[settings]"]
        lines += [f"{_key(str(k))} = {_value(v)}" for k, v in settings]
    for k, v in tables:               # a nested setting (cull, tag_policy, sky_labels ...) as its own table
        lines += ["", f"[settings.{_key(str(k))}]"]
        lines += [f"{_key(str(a))} = {_value(x)}" for a, x in v.items() if x is not None]
    photos = photos if isinstance(photos, dict) else {}
    for name in sorted(photos, key=str.lower):
        body = _entry_lines(photos[name] if isinstance(photos[name], dict) else {})
        if body:
            lines += ["", f"[photos.{_tstr(name)}]"] + body
    return "\n".join(lines) + "\n"


def _plain(v):
    """TOML dates and times (unquoted ``time = 2026-08-14T22:10:00``) as ISO strings, as a quoted value reads."""
    if isinstance(v, (datetime, date, dtime)):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_plain(x) for x in v]
    return v


def from_toml(text: str) -> dict:
    """``astro-id.toml`` text -> the flat in-memory dict. Raises ``tomllib.TOMLDecodeError`` (a ValueError)."""
    data = _plain(tomllib.loads(text))
    out: dict = {}
    for k, v in data.items():          # keys outside any table (a hand-written flat file): settings
        if k not in ("folder", "settings", "photos"):
            out[k] = v
    if isinstance(data.get("settings"), dict):
        out.update(data["settings"])
    if isinstance(data.get("folder"), dict):
        out.update(data["folder"])     # the folder's own keys win over a same-named setting
    photos = data.get("photos")
    if isinstance(photos, dict):
        out["photos"] = {str(n): dict(e) for n, e in photos.items() if isinstance(e, dict)}
    return out


def photo_toml(entry: dict) -> str:
    """One photo's info as the text of ``<photo>.astro-id.toml``."""
    return "\n".join([PHOTO_HEADER.rstrip("\n"), ""] + _entry_lines(entry or {}, PHOTO_COMMENTS)) + "\n"


def photo_from_toml(text: str) -> dict:
    """``<photo>.astro-id.toml`` text -> {notes, camera_time, time, clock_offset, timezone, site, ...}. A hand-written
    file may also put the keys under ``[photo]``."""
    data = _plain(tomllib.loads(text))
    out = {k: v for k, v in data.items() if k != "photo"}
    if isinstance(data.get("photo"), dict):
        out.update(data["photo"])
    return out
