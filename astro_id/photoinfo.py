"""Per-photo info (0.13.0): the photo's own file ``<photo>.astro-id.toml``, its ``[photos."name"]`` entry in the folder
file, and an XMP sidecar beside it (darktable, Lightroom).

Precedence, first that applies (docs/GUIDE.md "Time and place", CONTRACT.md):
- time: photo file > folder file ``[photos]`` > XMP time (only when it is not the camera's own time) > camera time +
  clock offset > camera time as is > dated from the planets > this computer's clock
- site: photo file > folder file ``[photos]`` > XMP GPS > the photo's EXIF GPS > folder site > none
- notes: photo file > folder file ``[photos]``; an XMP ``dc:description`` is shown apart, read only

XMP is read only, never written. Facet's XMP export (branch ``wip/time-correction``, PLUGIN_BOUNDARY v0.6.10) writes
the corrected capture time (``exif:DateTimeOriginal`` with ``facet:DateState`` = ``set``), the camera's own time
(``facet:CameraDateTimeOriginal``), the correction (``facet:TimeCorrection``) and GPS, so a Facet-exported sidecar is a
real time for a standalone folder too (rule ``xmp``). In Facet mode the same date and GPS come from its database
(``sync.facet_hints``, rule ``hint``). An older Facet export writes none of these (its caption is ``dc:description``).
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from . import folderfile

log = logging.getLogger("astro_id")

XMP_MAX_BYTES = 2_000_000
XMP_SAME_S = 2.0   # an XMP time this close to the camera's is the camera's own (sub-seconds, rounding)
NS = {"rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#", "exif": "http://ns.adobe.com/exif/1.0/",
      "dc": "http://purl.org/dc/elements/1.1/", "photoshop": "http://ns.adobe.com/photoshop/1.0/",
      "facet": "https://github.com/ncoevoet/facet/ns/1.0/"}
_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


@dataclass
class Xmp:
    path: Path
    time: datetime | None = None     # exif:DateTimeOriginal (else a full-datetime photoshop:DateCreated), aware with a zone
    gps: list | None = None          # [lat, lon] or [lat, lon, elev_m]
    notes: str | None = None         # dc:description
    date_set: bool = False           # facet:DateState = set and still consistent (:func:`correction_holds`)
    camera_time: datetime | None = None   # facet:CameraDateTimeOriginal: the camera's own time, beside a correction
    correction: str | None = None    # facet:TimeCorrection: the correction as text ("+3m", "-9h41m")
    stale: bool = False              # facet:DateState = set, but the time no longer equals camera time + correction


def photo_file(path: Path) -> Path:
    """The photo's own info file: ``<photo file name>.astro-id.toml`` beside it (never the results sidecar
    ``<photo file name>.astro-id.json``)."""
    path = Path(path)
    return path.with_name(path.name + folderfile.PHOTO_SUFFIX)


def is_info_file(path: Path | str) -> bool:
    """A per-photo or folder info file (not a photo, not a results sidecar)."""
    n = Path(path).name.lower()
    return n.endswith(folderfile.PHOTO_SUFFIX) or n == folderfile.FOLDER_NAME


def load_photo_file(path: Path) -> dict:
    """The photo's own info file as a dict; {} when there is none. A damaged file reads as ``{"problem": ...}``
    (the photo is solved as if it had none; the viewer says so)."""
    f = photo_file(path)
    try:
        if not f.is_file():
            return {}
        return folderfile.photo_from_toml(f.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        log.warning("%s: cannot read (%s)", f.name, exc)
        return {"problem": f"{f.name} cannot be read: {exc}"[:200]}


def folder_entry(cfg: dict, name: str) -> dict:
    """The ``[photos."name"]`` entry of the folder file for a photo (file name matched ignoring case)."""
    photos = cfg.get("photos") if isinstance(cfg, dict) else None
    if not isinstance(photos, dict):
        return {}
    if isinstance(photos.get(name), dict):
        return photos[name]
    low = name.lower()
    return next((e for n, e in photos.items() if str(n).lower() == low and isinstance(e, dict)), {})


def layers(path: Path, cfg: dict) -> list[tuple[str, dict]]:
    """[(rule, dict)]: the photo file, then the folder file's ``[photos]`` entry (most specific first)."""
    path = Path(path)
    return [("photo_file", load_photo_file(path)), ("folder_photo", folder_entry(cfg, path.name))]


def first(lays: list[tuple[str, dict]], *keys) -> tuple[str | None, dict]:
    """The first layer that holds any of ``keys`` with a value: (rule, that layer); (None, {}) when none does."""
    for rule, d in lays:
        if any(d.get(k) not in (None, "") for k in keys):
            return rule, d
    return None, {}


# ------------------------------------------------------------------------- XMP ---

def xmp_path(path: Path) -> Path | None:
    """``name.jpg.xmp`` (darktable: one per file) first, then ``name.xmp`` (Lightroom; a RAW twin may share it)."""
    path = Path(path)
    for cand in (path.with_name(path.name + ".xmp"), path.with_name(path.name + ".XMP"), path.with_suffix(".xmp"),
                 path.with_suffix(".XMP")):
        try:
            if cand.is_file():
                return cand
        except OSError:
            continue
    return None


def _xmp_time(v: str | None) -> datetime | None:
    if not v:
        return None
    s = str(v).strip().replace("Z", "+00:00")
    if re.fullmatch(r"\d{4}:\d\d:\d\d[ T]\d\d:\d\d:\d\d.*", s):      # the EXIF form some tools write
        s = s[:10].replace(":", "-") + "T" + s[11:]
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def _full_datetime(v: str | None) -> str | None:
    """``v`` when it carries a time of day (``...T21:00`` or ``... 21:00``), else None: a date alone, or a date
    stored as midnight (``T00:00`` / ``T00:00:00``, how IPTC tools often fill a date-only field)."""
    m = re.search(r"\d[T ](\d{1,2}):(\d\d)(?::(\d\d))?", str(v or "").strip())
    if not m or (int(m.group(1)) == 0 and int(m.group(2)) == 0 and int(m.group(3) or 0) == 0):
        return None
    return v


def _xmp_coord(v: str | None) -> float | None:
    """XMP GPS coordinate: "DDD,MM.mmmmN", "DDD,MM,SSN" or a decimal."""
    if not v:
        return None
    s = str(v).strip().upper()
    m = re.fullmatch(r"(\d+(?:\.\d+)?),(\d+(?:\.\d+)?)(?:,(\d+(?:\.\d+)?))?([NSEW])", s)
    if m:
        out = float(m.group(1)) + float(m.group(2)) / 60 + (float(m.group(3)) / 3600 if m.group(3) else 0)
        return -out if m.group(4) in "SW" else out
    try:
        return float(s)
    except ValueError:
        return None


def _rational(v: str | None) -> float | None:
    if not v:
        return None
    try:
        a, _, b = str(v).partition("/")
        return float(a) / float(b) if b else float(a)
    except (ValueError, ZeroDivisionError):
        return None


def _field(root, prefix: str, name: str) -> str | None:
    """A property as an attribute of any rdf:Description, or as a child element (plain text or rdf:Alt / Seq)."""
    tag = "{%s}%s" % (NS[prefix], name)
    for d in root.iter("{%s}Description" % NS["rdf"]):
        if tag in d.attrib:
            return d.attrib[tag]
        el = d.find(tag)
        if el is not None:
            lis = el.findall(".//{%s}li" % NS["rdf"])
            if lis:
                pick = next((li for li in lis if li.get(_LANG) == "x-default"), lis[0])
                return (pick.text or "").strip() or None
            return (el.text or "").strip() or None
    return None


def read_xmp(path: Path) -> Xmp | None:
    """The XMP sidecar beside ``path``, or None. Never raises (a bad file is logged and skipped)."""
    xp = xmp_path(path)
    if xp is None:
        return None
    try:
        raw = xp.read_bytes()[:XMP_MAX_BYTES]
        if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:       # no entities: nothing to expand
            raise ValueError("DOCTYPE not allowed")
        root = ET.fromstring(raw)
    except (OSError, ValueError, ET.ParseError) as exc:
        log.warning("%s: XMP not read (%s)", xp.name, exc)
        return None
    out = Xmp(xp)
    # 0.13.2 (review 2026-12-21): exif:DateTimeOriginal first; photoshop:DateCreated only as a full date and time
    # (Facet v0.6.12 writes both) and only in a sidecar Facet wrote (facet:DateState or facet:CameraDateTimeOriginal);
    # elsewhere it is often an IPTC date, which never becomes a capture time
    facet_marked = _field(root, "facet", "DateState") is not None or _field(root, "facet", "CameraDateTimeOriginal") is not None
    out.time = (_xmp_time(_field(root, "exif", "DateTimeOriginal"))
                or (_xmp_time(_full_datetime(_field(root, "photoshop", "DateCreated"))) if facet_marked else None))
    out.camera_time = _xmp_time(_field(root, "facet", "CameraDateTimeOriginal"))
    secs = (_field(root, "facet", "TimeCorrectionSeconds") or "").strip()
    # facet:TimeCorrection (Facet PLUGIN_BOUNDARY v0.6.11); the v0.6.10 spelling facet:TimeOffset is not read (Facet
    # renamed it before release, with no alias)
    out.correction = ((correction_text(int(secs)) if re.fullmatch(r"-?\d{1,9}", secs) else None)
                      or (_field(root, "facet", "TimeCorrection") or "").strip()[:20] or None)
    stated = (_field(root, "facet", "DateState") or "").strip().lower() == "set" and out.time is not None
    out.date_set = stated and correction_holds(out.time, out.camera_time, out.correction)
    out.stale = stated and not out.date_set
    lat, lon = _xmp_coord(_field(root, "exif", "GPSLatitude")), _xmp_coord(_field(root, "exif", "GPSLongitude"))
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180 and (lat, lon) != (0, 0):
        out.gps = [round(lat, 6), round(lon, 6)]
        alt = _rational(_field(root, "exif", "GPSAltitude"))
        if alt is not None:
            out.gps.append(round(-alt if (_field(root, "exif", "GPSAltitudeRef") or "0").strip() == "1" else alt, 1))
    desc = _field(root, "dc", "description")
    out.notes = desc[:2000] if desc else None
    return out


def correction_text(seconds: int) -> str:
    """Facet's text form of a correction: +3m, -9h41m, +1d2h5s, 0s."""
    if seconds == 0:
        return "0s"
    n = abs(int(seconds))
    parts = [f"{v}{u}" for v, u in ((n // 86400, "d"), (n % 86400 // 3600, "h"), (n % 3600 // 60, "m"), (n % 60, "s")) if v]
    return ("-" if seconds < 0 else "+") + "".join(parts)


def correction_holds(time: datetime | None, camera: datetime | None, correction: str | None) -> bool:
    """0.13.2 (review 2026-12-21): a Facet ``DateState = set`` is trusted only while the XMP time still equals the
    camera's time plus the stated correction (within ``XMP_SAME_S``). Another editor that changed
    ``exif:DateTimeOriginal`` and left Facet's fields behind makes it a plain XMP time again."""
    if time is None or camera is None or not correction:
        return False
    from .timeutil import parse_offset

    try:
        stated = parse_offset(correction).total_seconds()
    except ValueError:
        return False
    actual = (time.replace(tzinfo=None) - camera.replace(tzinfo=None)).total_seconds()
    return abs(actual - stated) < XMP_SAME_S


def xmp_real_time(xmp_time: datetime | None, exif_time: datetime | None, date_set: bool = False) -> bool:
    """An XMP time is the photo's real time only when it is not the camera's own: most XMP files copy the camera's
    time unchanged, and trusting that copy would silently drop the folder's clock offset. Real = the photo has no
    EXIF time, or the XMP wall time differs from it by XMP_SAME_S or more (someone corrected it). A zone alone never
    makes it real (editors stamp the editing PC's zone; reviewed with Fable 2026-12-20): see :func:`xmp_zone`.
    A Facet sidecar that says ``facet:DateState`` = ``set`` (``date_set``) is real whatever the EXIF holds (0.13.1)."""
    if xmp_time is None:
        return False
    if date_set:
        return True
    if exif_time is None:
        return True
    return abs((xmp_time.replace(tzinfo=None) - exif_time).total_seconds()) >= XMP_SAME_S


def xmp_zone(xmp_time: datetime | None, exif_time: datetime | None, date_set: bool = False) -> timedelta | None:
    """The zone an XMP copy of the camera's time carries (same wall time), for a photo whose EXIF has none: ranked
    below EXIF OffsetTime and the folder's ``timezone``."""
    if xmp_time is None or xmp_time.tzinfo is None or exif_time is None or xmp_real_time(xmp_time, exif_time, date_set):
        return None
    return xmp_time.utcoffset()


# ---------------------------------------------------------------- one view ---

def summary(path: Path, cfg: dict) -> dict:
    """The per-photo values and where each came from, for the photo list and the viewer before a solve (no EXIF
    read). ``xmp`` is what the XMP sidecar holds (read only)."""
    lays = layers(path, cfg)
    out: dict = {}
    trule, tl = first(lays, "time", "clock_offset")
    if trule:
        out["time"] = {"rule": trule, **{k: str(tl[k]) for k in ("time", "clock_offset") if tl.get(k) not in (None, "")}}
    srule, sl = first(lays, "site")
    if srule and isinstance(sl.get("site"), dict):
        out["site"] = {"rule": srule, **sl["site"]}
    nrule, nl = first(lays, "notes")
    if nrule:
        out["notes"] = {"rule": nrule, "text": str(nl["notes"])}
    zrule, zl = first(lays, "timezone")
    if zrule:
        out["timezone"] = {"rule": zrule, "name": str(zl["timezone"])}
    own = lays[0][1]
    if own.get("camera_time"):
        out["camera_time"] = str(own["camera_time"])
    if own.get("problem"):
        out["problem"] = own["problem"]
    x = read_xmp(path)
    if x is not None:
        xs: dict = {"file": x.path.name}
        if x.time is not None:
            xs["time"] = x.time.isoformat()
        if x.date_set:
            xs["corrected"] = True       # Facet's correction: the time above is the corrected one
        elif x.stale:
            xs["stale"] = True           # Facet said corrected, but the time was changed since: a plain XMP time
        if x.camera_time is not None:
            xs["camera_time"] = x.camera_time.isoformat()
        if x.correction:
            xs["correction"] = x.correction
        if x.gps:
            xs["gps"] = x.gps
        if x.notes:
            xs["notes"] = x.notes
        out["xmp"] = xs
    return out


def list_site(path: Path, cfg: dict, exif_gps: list | None, folder_site) -> tuple[list | None, str | None]:
    """The position the photo list shows for a photo, by the solve's rule without a hint (``config.resolve``):
    (``[lat, lon]`` or ``[lat, lon, elev]``, rule) with rule ``photo_file``, ``folder_photo``, ``xmp``, ``exif_gps``,
    ``folder`` or None. ``folder_site`` is the folder file's site as (lat, lon) or None."""
    rule, d = first(layers(path, cfg), "site")
    s = d.get("site") if rule else None
    if isinstance(s, dict) and isinstance(s.get("lat"), (int, float)) and isinstance(s.get("lon"), (int, float)):
        return [float(s["lat"]), float(s["lon"])] + ([float(s["elev_m"])] if isinstance(s.get("elev_m"), (int, float)) else []), rule
    x = read_xmp(path)
    if x is not None and x.gps:
        return list(x.gps), "xmp"
    if isinstance(exif_gps, list) and len(exif_gps) >= 2:
        return list(exif_gps), "exif_gps"
    if folder_site:
        return [float(folder_site[0]), float(folder_site[1])], "folder"
    return None, None
