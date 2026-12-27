"""Golden reference: score astro-id against gold files made outside astro-id (plan 2026-12-15-golden-reference).

    uv run python tools/golden.py <gold dir> [--history <csv>] [--report <json>] [--settings default|sweep]
                                  [--astrometry [--refresh] [--fetch-only]]

``<gold dir>`` holds sky photos and one ``<photo>.gold.json`` each (schema in the plan). Each photo is solved the
way the standalone page solves it (``session.run_session`` with ``astro-id serve``'s defaults; the folder's
``astro-id.toml`` is read by the engine), the saved payload (``sync.annotation_payload``) is filtered per setting
with ``export.settings`` + ``export.visible_items`` (what the viewer draws), and each setting is scored against the
gold: recall, ``must_not`` names, names with no gold object, position error, centre and field error, and the
monotonic checks across the sweep. Each metric gets a band against the best run in the history CSV (green, amber,
red); the first run is the baseline. Prints one line per photo, appends the history, writes a JSON report and
exits 1 on any red.

``--astrometry [local|web]`` first fills ``solve`` (and ``astrometry_objects``) from Astrometry.net for each photo
whose gold has none (``--refresh``: all). ``local`` (the default): solve-field in the WSL distro ``astrometry``, in
a temporary copy folder; no account, nothing leaves the PC. ``web``: nova.astrometry.net, with the API key from
the environment variable ASTROMETRY_API_KEY only; uploads are private (publicly_visible, allow_commercial_use and
allow_modifications all "n"). Every answer is cached in ``<gold dir>/.astrometry-cache/`` so a solved photo is
never solved or uploaded again. Without WSL or the key the step is skipped with one line and the rest runs.
``--fetch-only`` stops after it (no engine run).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
import shutil
import subprocess
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from astro_id import export  # noqa: E402
from astro_id.core.image import open_image  # noqa: E402

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".fits", ".fit"}
GOLD_SUFFIX = ".gold.json"
DEFAULT_TOL_PX = 20.0
DEFAULT_TOL_ARCMIN = 10.0   # centre tolerance only when the gold solve has no pixel scale
CENTRE_TOL_PX = 3.0         # centre tolerance in pixels: at least this,
CENTRE_TOL_SHARE = 0.01     # ... or this share of the frame's larger side (B-G5: the reference's own centre on a
#                             wide lens is tens of px off where the stars put it)
KINDS = {"star", "planet", "moon", "catalog", "constellation"}
CLASSES = {"must", "should", "must_not"}

# bands (plan "Bands"): how far worse than the best run is still amber
BAND_RECALL = 1          # objects
BAND_POS_PX = 2.0
BAND_CENTRE_ARCMIN = 1.0
BAND_FIELD_PCT = 2.0
HISTORY_FIELDS = ["run", "time", "photo", "setting", "metric", "value"]


# ---------------------------------------------------------------- settings ---

def setting_id(score: int, stars: bool, star_mag: float) -> str:
    return f"c{score}-{'stars' if stars else 'nostars'}-m{star_mag:g}"


def make_settings(kind: str) -> list[dict]:
    """default: confidence 65, Stars on, Faintest star 4.5. sweep: 50/65/80 x Stars on/off x Faintest star 2/4.5."""
    grid = [(65, True, 4.5)] if kind == "default" else [
        (c, s, m) for c in (50, 65, 80) for s in (True, False) for m in (2.0, 4.5)]
    return [{"id": setting_id(c, s, m), "score": c, "stars": s, "star_mag": m} for c, s, m in grid]


DEFAULT_SETTING = setting_id(65, True, 4.5)


def view_of(setting: dict) -> dict:
    return {"score": setting["score"], "groups": {"star": setting["stars"]}, "star_mag": setting["star_mag"],
            "show_members": bool(setting.get("show_members"))}


# ------------------------------------------------------------------- names ---

_DESIG = re.compile(r"\b(m|messier|ngc|ic|sh2|mel|cr|caldwell|c)\s*-?\s*(\d+[a-z]?)\b")
_GENERIC = re.compile(r"\s+(cluster|nebula|galaxy|star cluster|open cluster|globular cluster)$")
_LEAD = re.compile(r"^(part of the constellation|the star|the)\s+")
# a few common names that differ between catalogues (small on purpose; add as gold files need them)
ALIASES = {"seven sisters": "pleiades", "beehive": "praesepe", "beehive cluster": "praesepe",
           "double cluster": "ngc869", "big dipper": "plough", "little dipper": "ursa minor asterism"}


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return _LEAD.sub("", s)


def name_keys(label: str) -> set[str]:
    """Normalized keys a name matches by: the whole name, each part split at '/', ',' or brackets, a catalogue
    designation (M, NGC, IC ...) on its own, the common name beside it, and that name without a trailing
    'cluster'/'nebula'/'galaxy'. Spaces are dropped, so 'M 45', 'Messier 45' and 'M45' are one key."""
    if "|" in (label or ""):   # gold alternatives: "Pleiades|M45" matches either
        return set().union(*(name_keys(alt) for alt in label.split("|") if alt.strip()))
    keys: set[str] = set()
    parts = [label] + re.split(r"\s*[/,()\[\]]\s*", label or "")
    for part in parts:
        n = _plain(part)
        if not n:
            continue
        cand = {n}
        found = [(m.group(1), m.group(2)) for m in _DESIG.finditer(n)]
        for pre, num in found:
            pre = {"messier": "m"}.get(pre, pre)
            cand.add(pre + num)
        if found:
            rest = _DESIG.sub(" ", n).split()
            if rest:
                cand.add(" ".join(rest))
        for c in list(cand):
            g = _GENERIC.sub("", c)
            if g and g != c:
                cand.add(g)
            if c in ALIASES:
                cand.add(ALIASES[c])
        keys |= {c.replace(" ", "") for c in cand if c}
    return keys


def same_name(a: set[str], b: set[str]) -> bool:
    return bool(a & b)


def same_kind(gold_kind: str | None, group: str | None) -> bool:
    """A constellation matches only a constellation, and an object only an object: 'Orion Nebula' and
    'Andromeda Galaxy' lose their trailing word to the generic rule, which must not make them the constellations
    Orion and Andromeda (05: M42 scored "misplaced 630 px" on the Orion figure's label). An item with no group
    is compared by name only."""
    if not gold_kind or not group:
        return True
    return (gold_kind == "constellation") == (group == "constellation")


# --------------------------------------------------------------- gold files ---

def validate_gold(g: dict) -> list[str]:
    errs = []
    if not isinstance(g.get("photo"), str):
        errs.append("photo: a file name is required")
    s = g.get("solve")
    if s is not None and not (isinstance(s, dict) and isinstance(s.get("ra_deg"), (int, float))
                              and isinstance(s.get("dec_deg"), (int, float))):
        errs.append("solve: null or {ra_deg, dec_deg, ...}")
    for i, o in enumerate(g.get("objects") or []):
        if not isinstance(o, dict) or not o.get("name"):
            errs.append(f"objects[{i}]: name is required")
            continue
        if o.get("kind") not in KINDS:
            errs.append(f"objects[{i}] {o['name']}: kind must be one of {sorted(KINDS)}")
        if o.get("class") not in CLASSES:
            errs.append(f"objects[{i}] {o['name']}: class must be one of {sorted(CLASSES)}")
        if o.get("kind") != "constellation" and o.get("class") != "must_not" and (
                not isinstance(o.get("x"), (int, float)) or not isinstance(o.get("y"), (int, float))):
            errs.append(f"objects[{i}] {o['name']}: x and y are required (null only for constellations)")
    return errs


def load_gold_dir(gold_dir: Path) -> list[dict]:
    """[{gold, gold_path, photo_path}] for every ``*.gold.json`` in the folder (sorted)."""
    out = []
    for gp in sorted(gold_dir.glob("*" + GOLD_SUFFIX)):
        g = json.loads(gp.read_text(encoding="utf-8"))
        g.setdefault("photo", gp.name[: -len(GOLD_SUFFIX)])
        errs = validate_gold(g)
        if errs:
            raise ValueError(f"{gp.name}: " + "; ".join(errs))
        out.append({"gold": g, "gold_path": gp, "photo_path": gold_dir / g["photo"]})
    return out


# ----------------------------------------------------------------- scoring ---

def _item_pos(it: dict):
    if isinstance(it.get("x"), (int, float)) and isinstance(it.get("y"), (int, float)):
        return float(it["x"]), float(it["y"])
    at = it.get("label_at")
    if isinstance(at, (list, tuple)) and len(at) == 2:
        return float(at[0]), float(at[1])
    return None


def sep_arcmin(ra1, dec1, ra2, dec2) -> float:
    r1, d1, r2, d2 = map(math.radians, (ra1, dec1, ra2, dec2))
    c = math.sin(d1) * math.sin(d2) + math.cos(d1) * math.cos(d2) * math.cos(r1 - r2)
    return math.degrees(math.acos(max(-1.0, min(1.0, c)))) * 60


def _big(fov):
    if isinstance(fov, (int, float)):
        return float(fov)
    if isinstance(fov, (list, tuple)) and fov and all(isinstance(v, (int, float)) for v in fov):
        return float(max(fov))
    return None


def visible(payload: dict | None, setting: dict) -> list[dict]:
    if not isinstance(payload, dict):
        return []
    return export.visible_items(payload, export.settings(payload, view_of(setting)))


def object_ids(objs: list[dict]) -> list[str]:
    """A key per gold object: its name, with '#<n>' (1-based, in file order) when the name repeats."""
    count: dict = {}
    for o in objs:
        count[o["name"]] = count.get(o["name"], 0) + 1
    seen: dict = {}
    out = []
    for o in objs:
        n = o["name"]
        seen[n] = seen.get(n, 0) + 1
        out.append(n if count[n] == 1 else f"{n}#{seen[n]}")
    return out


def score_setting(gold: dict, payload: dict | None, setting: dict) -> dict:
    """Metrics for one photo at one setting. ``payload`` None = not solved."""
    items = visible(payload, setting)
    drawn = [(it, name_keys(str(it.get("label") or "")), _item_pos(it)) for it in items]
    objs = gold.get("objects") or []
    gkeys = [name_keys(o["name"]) for o in objs]
    res = {"setting": setting["id"], "solved": isinstance(payload, dict), "drawn": [it.get("label") for it in items],
           "matched": [], "missed": [], "misplaced": [], "must_not_named": [], "unmatched": [], "pos_err": {}}
    oids = object_ids(objs)
    res["must_found"] = {oid: 0 for oid, o in zip(oids, objs) if o["class"] == "must"}
    hit = {"must": 0, "should": 0}
    tot = {"must": 0, "should": 0}
    for oid, o, keys in zip(oids, objs, gkeys):
        cls = o["class"]
        same = [(it, pos) for it, k, pos in drawn if same_name(keys, k) and same_kind(o.get("kind"), it.get("group"))]
        if cls == "must_not":
            if same:
                res["must_not_named"].append(oid)
            continue
        tot[cls] += 1
        d, tol = None, None
        if same and (o.get("x") is None or o.get("y") is None):
            ok = True
        elif same:
            tol = float(o.get("tol_px") or DEFAULT_TOL_PX)
            dists = [math.hypot(pos[0] - o["x"], pos[1] - o["y"]) for _it, pos in same if pos is not None]
            d = min(dists) if dists else None
            ok = d is not None and d <= tol
        else:
            ok = False
        if ok:
            hit[cls] += 1
            res["matched"].append(oid)
            if cls == "must":
                res["must_found"][oid] = 1
            if d is not None:
                res["pos_err"][oid] = round(d, 1)
            continue
        if same:
            res["misplaced"].append({"name": oid, "class": cls, "px": None if d is None else round(d, 1),
                                     "tol_px": tol})
        res["missed"].append({"name": oid, "class": cls})
    for it, k, _pos in drawn:
        if not any(same_name(k, gk) and same_kind(o.get("kind"), it.get("group")) for o, gk in zip(objs, gkeys)):
            res["unmatched"].append(it.get("label"))
    res["must_hit"], res["must_total"] = hit["must"], tot["must"]
    res["ms_hit"], res["ms_total"] = hit["must"] + hit["should"], tot["must"] + tot["should"]
    res["must_recall"] = round(hit["must"] / tot["must"], 3) if tot["must"] else None
    res["ms_recall"] = round(res["ms_hit"] / res["ms_total"], 3) if res["ms_total"] else None
    res["_ids"] = {it.get("id"): it.get("group") for it in items}
    shown = visible(payload, {**setting, "show_members": True}) if isinstance(payload, dict) else []
    res["_parent"] = {it.get("id"): it.get("member_of") for it in shown if it.get("member_of")}
    res["_names"] = [k for _it, k, _p in drawn]
    return res


def solve_metrics(gold: dict, payload: dict | None, result_time: str | None = None) -> dict:
    """Centre and field error against the gold ``solve`` (Astrometry.net), and the clock against gold ``time``."""
    out = {"centre_err_arcmin": None, "field_err_pct": None, "tol_arcmin": None, "time_err_min": None,
           "centre_err_px": None, "tol_px": None}
    s = gold.get("solve")
    cal = (payload or {}).get("calibration") or {} if isinstance(payload, dict) else {}
    if isinstance(s, dict):
        out["tol_arcmin"] = float(s.get("tol_arcmin") or DEFAULT_TOL_ARCMIN)
        if isinstance(cal.get("center_ra_deg"), (int, float)) and isinstance(cal.get("center_dec_deg"), (int, float)):
            out["centre_err_arcmin"] = round(sep_arcmin(s["ra_deg"], s["dec_deg"], cal["center_ra_deg"],
                                                        cal["center_dec_deg"]), 2)
        gf, af = _big(s.get("fov_deg")), _big(cal.get("fov_deg"))
        if gf and af:
            out["field_err_pct"] = round(abs(af - gf) / gf * 100, 2)
        ps = s.get("pixscale")   # arcsec per pixel
        if isinstance(ps, (int, float)) and ps > 0 and out["centre_err_arcmin"] is not None:
            out["centre_err_px"] = round(out["centre_err_arcmin"] * 60 / ps, 1)
            side = (gf or 0) * 3600 / ps
            out["tol_px"] = float(s.get("tol_px") or max(CENTRE_TOL_PX, round(CENTRE_TOL_SHARE * side, 1)))
    t = gold.get("time")
    rt = result_time or cal.get("true_time")
    if isinstance(t, dict) and t.get("utc") and rt:
        try:
            a = datetime.fromisoformat(str(t["utc"]).replace("Z", "+00:00"))
            b = datetime.fromisoformat(str(rt).replace("Z", "+00:00"))
            if a.tzinfo is None:
                a = a.replace(tzinfo=timezone.utc)
            if b.tzinfo is not None:
                out["time_err_min"] = round((b - a).total_seconds() / 60, 1)
        except ValueError:
            pass
    return out


def monotonic(per_setting: dict[str, dict]) -> list[str]:
    """Violations of: a lower cut never names fewer; Stars off drops only stars; Faintest star cuts only stars.
    Compared on the drawn item ids of settings that differ in one knob. A member the lower cut hides because its
    group item now shows (the viewer hides members under a drawn group) is not a loss."""
    bad = []
    parsed = {}
    parent: dict = {}
    for sid, r in per_setting.items():
        m = re.fullmatch(r"c(\d+)-(stars|nostars)-m([\d.]+)", sid)
        if m:
            parsed[(int(m.group(1)), m.group(2) == "stars", float(m.group(3)))] = r["_ids"]
            parent.update(r.get("_parent") or {})
    for (c, s, mag), ids in parsed.items():
        for (c2, s2, mag2), ids2 in parsed.items():
            lost = {i for i in set(ids2) - set(ids) if parent.get(i) not in ids}
            if s2 == s and mag2 == mag and c2 > c and lost:
                bad.append(f"cut {c} names fewer than cut {c2} ({setting_id(c, s, mag)}: lost {sorted(lost)[:5]})")
            if c2 == c and mag2 == mag and s and not s2:
                extra = set(ids2) - set(ids)
                dropped = {i for i in set(ids) - set(ids2) if ids.get(i) != "star"}
                extra = {i for i in extra if parent.get(i) not in ids}
                if extra or dropped:
                    bad.append(f"Stars off changed non-stars at cut {c}, faintest {mag:g}: "
                               f"{sorted(extra | dropped)[:5]}")
            if c2 == c and s2 == s and s and mag2 < mag:
                extra = set(ids2) - set(ids)
                dropped = {i for i in set(ids) - set(ids2) if ids.get(i) != "star"}
                extra = {i for i in extra if parent.get(i) not in ids}
                if extra or dropped:
                    bad.append(f"Faintest star {mag2:g} cut non-stars against {mag:g} at cut {c}: "
                               f"{sorted(extra | dropped)[:5]}")
    return bad


def astrometry_misses(gold: dict, per_setting: dict[str, dict]) -> list[str]:
    """``astrometry_objects`` names astro-id does not name at the loosest setting run (lowest cut, Stars on,
    faintest star limit highest). Reported, not failed on (a gold ``must`` already fails through recall)."""
    names = gold.get("astrometry_objects") or []
    if not names or not per_setting:
        return []

    def loose(sid):
        m = re.fullmatch(r"c(\d+)-(stars|nostars)-m([\d.]+)", sid)
        return (int(m.group(1)), m.group(2) != "stars", -float(m.group(3))) if m else (999, True, 0)
    sid = min(per_setting, key=loose)
    drawn = per_setting[sid]["_names"]
    return [n for n in names if not any(same_name(name_keys(n), k) for k in drawn)]


# ------------------------------------------------------------------- bands ---

# metric: (better = "high" | "low", amber band)
METRICS = {"solved": ("high", 0), "found": ("high", 0), "must_hit": ("high", 0), "ms_hit": ("high", BAND_RECALL),
           "must_not_named": ("low", 0), "centre_err_arcmin": ("low", BAND_CENTRE_ARCMIN),
           "field_err_pct": ("low", BAND_FIELD_PCT)}


def metric_rule(metric: str):
    if metric.startswith("pos:"):
        return "low", BAND_POS_PX
    return METRICS["found"] if metric.startswith("found:") else METRICS[metric]


def band(metric: str, value, best) -> tuple[str, str]:
    """(colour, why) for one metric against the best recorded value (None = baseline)."""
    if value is None:
        return "green", ""
    if best is None:
        return "green", "baseline"
    better, width = metric_rule(metric)
    worse = (best - value) if better == "high" else (value - best)
    if worse <= 1e-9:
        return "green", ""
    if metric == "must_hit":
        return "red", f"must lost ({value:g} of best {best:g})"
    if metric.startswith("found:"):
        return "red", f"must lost: {metric[6:]} (a recorded run found it)"
    if metric == "solved":
        return "red", "no longer solved"
    if worse <= width + 1e-9:
        return "amber", f"{metric} {value:g} (best {best:g})"
    return "red", f"{metric} {value:g}, beyond the band (best {best:g})"


def flat_metrics(r: dict, sm: dict) -> dict:
    out = {"solved": 1 if r["solved"] else 0, "must_hit": r["must_hit"], "ms_hit": r["ms_hit"],
           "must_not_named": len(r["must_not_named"]), "centre_err_arcmin": sm.get("centre_err_arcmin"),
           "field_err_pct": sm.get("field_err_pct")}
    for name, px in r["pos_err"].items():
        out["pos:" + name] = px
    for name, found in r["must_found"].items():
        out["found:" + name] = found
    return {k: v for k, v in out.items() if v is not None}


def read_best(history: Path) -> dict:
    """{(photo, setting, metric): best value} over every run in the CSV."""
    best: dict = {}
    if not history.exists():
        return best
    with history.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                v = float(row["value"])
                metric = row["metric"]
                better, _w = metric_rule(metric)
            except (KeyError, ValueError):
                continue
            k = (row["photo"], row["setting"], metric)
            if k not in best or (v > best[k] if better == "high" else v < best[k]):
                best[k] = v
    return best


def append_history(history: Path, run: str, stamp: str, rows: list[tuple]) -> None:
    new = not history.exists()
    history.parent.mkdir(parents=True, exist_ok=True)
    with history.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(HISTORY_FIELDS)
        for photo, sid, metric, value in rows:
            w.writerow([run, stamp, photo, sid, metric, value])


RANK = {"green": 0, "amber": 1, "red": 2}


def judge_photo(photo: str, gold: dict, per_setting: dict[str, dict], sm: dict, best: dict) -> dict:
    """Colour per metric and setting, plus the absolute reds; the photo's colour is its worst finding."""
    findings = []   # (colour, text)
    for sid, r in per_setting.items():
        for metric, v in flat_metrics(r, sm).items():
            col, why = band(metric, v, best.get((photo, sid, metric)))
            if col != "green":
                findings.append((col, f"{sid}: {why}"))
        if r["must_not_named"]:
            findings.append(("red", f"{sid}: must_not named: {', '.join(r['must_not_named'])}"))
        if sid == DEFAULT_SETTING:   # a must no recorded run found is an open gap: amber, never red
            gaps = [n for n, f in r["must_found"].items()
                    if not f and not best.get((photo, sid, "found:" + n))]
            if gaps:
                findings.append(("amber", f"{sid}: open gap, must never found: {', '.join(gaps)}"))
    if sm.get("centre_err_px") is not None and sm.get("tol_px") is not None:
        if sm["centre_err_px"] > sm["tol_px"]:
            findings.append(("red", f"centre {sm['centre_err_px']:g} px off (tolerance {sm['tol_px']:g} px)"))
    elif sm.get("centre_err_arcmin") is not None and sm["centre_err_arcmin"] > sm["tol_arcmin"]:
        findings.append(("red", f"centre {sm['centre_err_arcmin']:g}' off (tolerance {sm['tol_arcmin']:g}')"))
    for v in monotonic(per_setting):
        findings.append(("red", "monotonic: " + v))
    findings.sort(key=lambda f: -RANK[f[0]])
    colour = findings[0][0] if findings else "green"
    return {"colour": colour, "worst": findings[0][1] if findings else "", "findings": [
        {"colour": c, "text": t} for c, t in findings]}


# ------------------------------------------------------------------ engine ---

def run_engine(photos: list[Path], solve_mode: str | None = None) -> dict[str, dict | None]:
    """Solve the photos as the standalone page does (``astro-id serve`` defaults; ``solve_mode`` as the page's Speed
    choice, None = the folder's astro-id.toml, else full) and return the payload it saves per photo
    (``sync.annotation_payload``): None when it did not solve."""
    from astro_id.facet.sync import _UNSET, annotation_payload
    from astro_id.session import SessionOptions, run_session

    opts = SessionOptions(min_confidence=65, no_overlay=True, include_results=True, no_report=True,
                          no_fallback=True, solve_mode=solve_mode)
    done = run_session([str(p) for p in photos], opts)
    out = {}
    for p in photos:
        r = (done.get("results") or {}).get(str(p))
        pl = annotation_payload(r) if r else None
        out[str(p)] = None if pl is _UNSET else pl
    return out


# ----------------------------------------------------------- astrometry.net ---

NOVA = "https://nova.astrometry.net/api/"
KEY_ENV = "ASTROMETRY_API_KEY"


class NovaError(RuntimeError):
    pass


class NovaClient:
    """The few nova.astrometry.net API calls the gold needs, over urllib. Uploads are private."""

    def __init__(self, apikey: str, base: str = NOVA, opener=None, timeout: float = 120):
        self.apikey, self.base, self.timeout = apikey, base, timeout
        self.opener = opener or urllib.request.urlopen
        self.session = None

    def _call(self, req) -> dict:
        try:
            with self.opener(req, timeout=self.timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise NovaError(f"astrometry.net: {exc}") from None
        if isinstance(data, dict) and data.get("status") == "error":
            raise NovaError(f"astrometry.net: {data.get('errormessage') or 'error'}")
        return data

    def _post(self, path: str, payload: dict, file: Path | None = None) -> dict:
        body_json = json.dumps(payload)
        if file is None:
            data = urllib.parse.urlencode({"request-json": body_json}).encode()
            req = urllib.request.Request(self.base + path, data=data,
                                         headers={"Content-Type": "application/x-www-form-urlencoded"})
        else:
            b = uuid.uuid4().hex
            parts = [f"--{b}\r\nContent-Type: text/plain\r\nMIME-Version: 1.0\r\n"
                     f"Content-disposition: form-data; name=\"request-json\"\r\n\r\n{body_json}\r\n".encode(),
                     f"--{b}\r\nContent-Type: application/octet-stream\r\nMIME-Version: 1.0\r\n"
                     f"Content-disposition: form-data; name=\"file\"; filename=\"upload{file.suffix}\"\r\n\r\n"
                     .encode(), file.read_bytes(), f"\r\n--{b}--\r\n".encode()]
            req = urllib.request.Request(self.base + path, data=b"".join(parts),
                                         headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        return self._call(req)

    def _get(self, path: str) -> dict:
        return self._call(urllib.request.Request(self.base + path))

    def login(self) -> None:
        self.session = self._post("login", {"apikey": self.apikey})["session"]

    def upload(self, photo: Path) -> int:
        r = self._post("upload", {"session": self.session, "publicly_visible": "n", "allow_commercial_use": "n",
                                  "allow_modifications": "n"}, photo)
        return int(r["subid"])

    def submission(self, subid: int) -> dict:
        return self._get(f"submissions/{subid}")

    def job(self, job_id: int) -> dict:
        return self._get(f"jobs/{job_id}")

    def calibration(self, job_id: int) -> dict:
        return self._get(f"jobs/{job_id}/calibration/")

    def objects(self, job_id: int) -> list[str]:
        return list(self._get(f"jobs/{job_id}/objects_in_field/").get("objects_in_field") or [])


def _image_size(photo: Path):
    try:
        with open_image(photo) as im:
            return im.size
    except Exception:
        return None


def solve_from_calibration(cal: dict, photo: Path, prev: dict | None, job_id, fetched: str,
                           source: str = "astrometry.net") -> dict:
    if isinstance(cal.get("width_arcsec"), (int, float)) and isinstance(cal.get("height_arcsec"), (int, float)):
        fov = [round(cal["width_arcsec"] / 3600, 3), round(cal["height_arcsec"] / 3600, 3)]
    else:
        size = _image_size(photo)
        fov = ([round(size[0] * cal["pixscale"] / 3600, 3), round(size[1] * cal["pixscale"] / 3600, 3)]
               if size and isinstance(cal.get("pixscale"), (int, float))
               else round(2 * float(cal.get("radius") or 0), 3) or None)
    tol = (prev or {}).get("tol_arcmin") or DEFAULT_TOL_ARCMIN
    return {"ra_deg": cal["ra"], "dec_deg": cal["dec"], "fov_deg": fov, "tol_arcmin": tol,
            "pixscale": cal.get("pixscale"), "orientation": cal.get("orientation"), "radius_deg": cal.get("radius"),
            "source": source, "job_id": job_id, "fetched": fetched}


def fetch_astrometry(entry: dict, client, cache_dir: Path, refresh: bool = False, sleep=time.sleep,
                     poll_s: float = 5, timeout_s: float = 900, now=None) -> str:
    """Fill one gold file's ``solve`` and ``astrometry_objects``; the answer says what happened. Never uploads a
    photo whose cache holds a job id (``--refresh`` re-reads that job's answer instead)."""
    gold, gp, photo = entry["gold"], entry["gold_path"], entry["photo_path"]
    name = gold["photo"]
    if gold.get("solve") and not refresh:
        return f"{name}: has a solve, kept"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cp = cache_dir / (name + ".json")
    cache = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}

    def save():
        cp.write_text(json.dumps(cache, indent=1), encoding="utf-8")

    if cache.get("status") == "failure":
        if not refresh:
            return f"{name}: astrometry.net could not solve it (cached; --refresh to upload again)"
        cache = {}
    if not cache.get("job_id"):
        if not cache.get("subid"):
            if not photo.exists():
                return f"{name}: photo not found"
            cache["subid"] = client.upload(photo)
            save()
        t0 = time.monotonic()
        while True:
            jobs = [j for j in (client.submission(cache["subid"]).get("jobs") or []) if j]
            if jobs:
                cache["job_id"] = int(jobs[0])
                save()
                break
            if time.monotonic() - t0 > timeout_s:
                return f"{name}: still queued at astrometry.net (submission cached; run again later)"
            sleep(poll_s)
    if not cache.get("calibration"):
        t0 = time.monotonic()
        while True:
            st = client.job(cache["job_id"]).get("status")
            if st == "success":
                break
            if st == "failure":
                cache["status"] = "failure"
                save()
                return f"{name}: astrometry.net could not solve it"
            if time.monotonic() - t0 > timeout_s:
                return f"{name}: still solving at astrometry.net (job cached; run again later)"
            sleep(poll_s)
    if refresh or not cache.get("calibration"):
        cache["calibration"] = client.calibration(cache["job_id"])
        cache["objects"] = client.objects(cache["job_id"])
        cache["status"] = "success"
        cache["fetched"] = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
        save()
    gold["solve"] = solve_from_calibration(cache["calibration"], photo, gold.get("solve"), cache["job_id"],
                                           cache["fetched"])
    gold["astrometry_objects"] = list(cache.get("objects") or [])
    gp.write_text(json.dumps(gold, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return f"{name}: solved by astrometry.net (job {cache['job_id']}, {len(gold['astrometry_objects'])} names)"


def wsl_path(p: Path) -> str:
    """C:\\x\\y -> /mnt/c/x/y (``wslpath`` mangles backslashes when called from Windows)."""
    s = str(p).replace("\\", "/")
    if not re.match(r"^[A-Za-z]:/", s):  # resolve only a relative path; a drive path stays as given on every OS
        s = str(Path(p).resolve()).replace("\\", "/")
    m = re.match(r"^([A-Za-z]):/(.*)$", s)
    return f"/mnt/{m.group(1).lower()}/{m.group(2)}" if m else s


def parse_wcsinfo(text: str) -> dict:
    """``wcsinfo`` prints ``key value`` lines; numbers come back as floats."""
    out = {}
    for line in text.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            try:
                out[parts[0]] = float(parts[1])
            except ValueError:
                out[parts[0]] = parts[1].strip()
    return out


def parse_objects(text: str) -> list[str]:
    """``plot-constellations -L`` lines ("NGC 3031 / Bode's Galaxy / M 81") as gold alternatives
    ("NGC 3031|Bode's Galaxy|M81")."""
    names = []
    for line in text.splitlines():
        alts = [re.sub(r"^M\s+(\d+)$", r"M\1", a.strip()) for a in line.split(" / ") if a.strip()]
        if alts:
            n = "|".join(alts)
            if n not in names:
                names.append(n)
    return names


class LocalAstrometry:
    """Astrometry.net's solve-field in a WSL distro (default ``astrometry``); nothing leaves the PC. Each photo is
    solved in a temporary copy folder so solve-field's output files never land beside the gold."""

    def __init__(self, distro: str = "astrometry", run=subprocess.run, cpulimit: int = 120):
        self.distro, self.run, self.cpulimit = distro, run, cpulimit
        self.version = None

    def _bash(self, cmd: str, timeout: float = 600):
        env = {**os.environ, "MSYS_NO_PATHCONV": "1"}
        return self.run(["wsl", "-d", self.distro, "--", "bash", "-c", cmd], capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=timeout, env=env)

    def check(self) -> str | None:
        """None when ready, else why not (one line)."""
        try:
            r = self._bash("command -v solve-field >/dev/null && solve-field --version", timeout=60)
        except (FileNotFoundError, OSError, subprocess.SubprocessError) as exc:
            return f"WSL is not available ({exc})"
        if r.returncode != 0:
            return f"WSL distro '{self.distro}' with solve-field not found"
        self.version = (r.stdout or "").strip().splitlines()[-1].strip() if (r.stdout or "").strip() else None
        return None

    @property
    def source(self) -> str:
        return "astrometry.net local" + (f" {self.version}" if self.version else "")

    def solve(self, photo: Path) -> dict | None:
        """{calibration, objects} or None when solve-field finds no solution."""
        tmp = Path(tempfile.mkdtemp(prefix="golden-astrometry-"))
        try:
            img = tmp / ("img" + photo.suffix.lower())
            shutil.copyfile(photo, img)
            d = wsl_path(tmp)
            self._bash(f"cd '{d}' && solve-field --overwrite --no-plots --downsample 2 --cpulimit {self.cpulimit} "
                       f"'{img.name}'", timeout=self.cpulimit + 300)
            if not (tmp / "img.wcs").exists():
                return None
            info = parse_wcsinfo(self._bash(f"cd '{d}' && wcsinfo img.wcs", timeout=60).stdout or "")
            objs = parse_objects(self._bash(f"cd '{d}' && plot-constellations -w img.wcs -N -B -C -L",
                                            timeout=60).stdout or "")
            cal = {"ra": info.get("ra_center"), "dec": info.get("dec_center"), "pixscale": info.get("pixscale"),
                   "orientation": info.get("orientation")}
            if isinstance(info.get("imagew"), float) and isinstance(cal["pixscale"], float):
                cal["width_arcsec"] = info["imagew"] * cal["pixscale"]
                cal["height_arcsec"] = info["imageh"] * cal["pixscale"]
            if not isinstance(cal["ra"], float) or not isinstance(cal["dec"], float):
                return None
            return {"calibration": cal, "objects": objs}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def fetch_local(entry: dict, solver, cache_dir: Path, refresh: bool = False, now=None) -> str:
    """Fill one gold file from the local solve-field; cached in ``<photo>.local.json`` (a failure too)."""
    gold, gp, photo = entry["gold"], entry["gold_path"], entry["photo_path"]
    name = gold["photo"]
    if gold.get("solve") and not refresh:
        return f"{name}: has a solve, kept"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cp = cache_dir / (name + ".local.json")
    cache = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
    if cache.get("status") == "failure" and not refresh:
        return f"{name}: local astrometry.net could not solve it (cached; --refresh to try again)"
    if refresh or cache.get("status") != "success":
        if not photo.exists():
            return f"{name}: photo not found"
        t0 = time.monotonic()
        got = solver.solve(photo)
        cache = {"status": "failure" if got is None else "success", "source": solver.source,
                 "seconds": round(time.monotonic() - t0, 1),
                 "fetched": (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"), **(got or {})}
        cp.write_text(json.dumps(cache, indent=1), encoding="utf-8")
        if got is None:
            return f"{name}: local astrometry.net could not solve it"
    gold["solve"] = solve_from_calibration(cache["calibration"], photo, gold.get("solve"), None, cache["fetched"],
                                           cache.get("source") or "astrometry.net local")
    gold["astrometry_objects"] = list(cache.get("objects") or [])
    gp.write_text(json.dumps(gold, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return (f"{name}: solved by {gold['solve']['source']} ({cache.get('seconds')} s, "
            f"{len(gold['astrometry_objects'])} names)")


def astrometry_step(gold_dir: Path, entries: list[dict], refresh: bool, client=None, out=print,
                    backend: str = "local", solver=None, **kw) -> None:
    """Add a gold file for any photo without one (objects empty), then fill the solves: ``local`` (WSL
    solve-field, the default) or ``web`` (nova.astrometry.net)."""
    have = {e["photo_path"].name for e in entries}
    for p in sorted(gold_dir.iterdir()):
        if p.suffix.lower() in PHOTO_EXT and p.name not in have:
            gp = gold_dir / (p.name + GOLD_SUFFIX)
            g = {"photo": p.name, "solve": None, "time": None, "objects": []}
            gp.write_text(json.dumps(g, indent=1) + "\n", encoding="utf-8")
            entries.append({"gold": g, "gold_path": gp, "photo_path": p})
    if backend == "local":
        solver = solver or LocalAstrometry()
        why = solver.check()
        if why:
            out(f"local astrometry.net: {why}; skipped (setup in docs/TESTING.md; or --astrometry web)")
            return
        for e in entries:
            try:
                out(fetch_local(e, solver, gold_dir / ".astrometry-cache", refresh))
            except (OSError, subprocess.SubprocessError, KeyError, ValueError) as exc:
                out(f"{e['gold']['photo']}: {exc}")
        return
    if client is None:
        key = os.environ.get(KEY_ENV, "").strip()
        if not key:
            out(f"astrometry.net: {KEY_ENV} is not set; skipped (get a key at nova.astrometry.net, API page)")
            return
        client = NovaClient(key)
    try:
        client.login()
    except NovaError as exc:
        out(f"{exc}; astrometry.net step skipped")
        return
    for e in entries:
        try:
            out(fetch_astrometry(e, client, gold_dir / ".astrometry-cache", refresh, **kw))
        except (NovaError, KeyError, ValueError) as exc:
            out(f"{e['gold']['photo']}: {exc}")


# --------------------------------------------------------------------- run ---

def strip_private(r: dict) -> dict:
    return {k: v for k, v in r.items() if not k.startswith("_")}


def evaluate(entries: list[dict], payloads: dict, settings: list[dict], best: dict) -> list[dict]:
    photos = []
    for e in entries:
        g = e["gold"]
        pl = payloads.get(str(e["photo_path"]))
        per = {s["id"]: score_setting(g, pl, s) for s in settings}
        sm = solve_metrics(g, pl)
        verdict = judge_photo(g["photo"], g, per, sm, best)
        photos.append({"photo": g["photo"], **verdict, "solve": sm,
                       "astrometry_misses": astrometry_misses(g, per), "settings": per})
    return photos


def history_rows(photos: list[dict]) -> list[tuple]:
    rows = []
    for p in photos:
        for sid, r in p["settings"].items():
            for metric, v in flat_metrics(r, p["solve"]).items():
                rows.append((p["photo"], sid, metric, v))
    return rows


def main(argv: list[str] | None = None, engine=run_engine, client=None, out=print, solver=None) -> int:
    ap = argparse.ArgumentParser(prog="golden.py", description=__doc__.split("\n")[0])
    ap.add_argument("gold_dir", type=Path)
    ap.add_argument("--history", type=Path, help="history CSV (default <gold dir>/golden-history.csv)")
    ap.add_argument("--report", type=Path, help="JSON report (default <gold dir>/golden-report.json)")
    ap.add_argument("--settings", choices=("default", "sweep"), default="default")
    ap.add_argument("--astrometry", nargs="?", const="local", choices=("local", "web"),
                    help="fill missing gold solves from Astrometry.net: local (WSL solve-field, default) or web")
    ap.add_argument("--refresh", action="store_true", help="with --astrometry: re-read every photo's solve")
    ap.add_argument("--fetch-only", action="store_true", help="with --astrometry: stop before the engine run")
    ap.add_argument("--solve-mode", choices=("full", "fast", "coarse_fine"),
                    help="the engine's speed method (default: the folder's astro-id.toml, else full)")
    a = ap.parse_args(argv)
    gd = a.gold_dir
    if not gd.is_dir():
        out(f"not a folder: {gd}")
        return 2
    try:
        entries = load_gold_dir(gd)
    except (ValueError, json.JSONDecodeError) as exc:
        out(f"bad gold file: {exc}")
        return 2
    if a.astrometry:
        astrometry_step(gd, entries, a.refresh, client=client, out=out, backend=a.astrometry, solver=solver)
        if a.fetch_only:
            return 0
    if not entries:
        out("no *.gold.json files")
        return 2
    history = a.history or gd / "golden-history.csv"
    report = a.report or gd / "golden-report.json"
    settings = make_settings(a.settings)
    paths = [e["photo_path"] for e in entries]
    t0 = time.time()
    payloads = engine(paths, solve_mode=a.solve_mode) if a.solve_mode else engine(paths)
    took = time.time() - t0
    best = read_best(history)
    photos = evaluate(entries, payloads, settings, best)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    append_history(history, stamp, stamp, history_rows(photos))
    reds = sum(1 for p in photos if p["colour"] == "red")
    w = max(len(p["photo"]) for p in photos)
    for p in photos:
        out(f"{p['photo']:<{w}}  {p['colour']:<5}  {p['worst']}")
    out(f"{len(photos)} photos, settings {a.settings}: {reds} red, "
        f"{sum(1 for p in photos if p['colour'] == 'amber')} amber; report {report.name}, history {history.name}; "
        f"engine {took:.0f} s" + (f", solve mode {a.solve_mode}" if a.solve_mode else ""))
    doc = {"run": stamp, "solve_mode": a.solve_mode, "engine_s": round(took, 1), "settings": [s["id"] for s in settings], "photos": [
        {**{k: v for k, v in p.items() if k != "settings"},
         "settings": {sid: strip_private(r) for sid, r in p["settings"].items()}} for p in photos]}
    report.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    return 1 if reds else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")   # Greek letters in names on a cp1252 console
    sys.exit(main())
