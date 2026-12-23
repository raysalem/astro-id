"""Find a photo's date from the planets it shows (owner 2026-12-15, plan docs/archive/plans/2026-12-15-planet-date.md).

A solved photo with no time of its own (no EXIF DateTimeOriginal) used the PC clock, so on a narrow field the planets
it shows were computed degrees away and nothing was named ("02 has no annotations at all"). The plate solve fixes
where the photo points; the planets on it fix when, because they move against the stars.

``run`` (called by the pipeline) decides whether to search, finds the photo's disc-like bright sources, re-centres
them on their saturated cores and calls ``search_date``:

1. coarse: daily geocentric positions 1990-2040 of Mercury to Neptune (one vectorized table per process) give the
   days a body is within the field radius + one day's motion of the field centre (the Moon only with a site: from
   the geocentre it can be 1 deg off);
2. refine: hourly samples over those days, then a 1-minute grid over +-90 min around each close minimum; a body
   *lands* on a source while it is within max(3 fit errors, 2 PSF) of it (the Moon: plus a third of its radius);
3. accept: two or more bodies on different sources at the same instant (all such instants within one day), or else
   exactly one landing over every body, source and pass, with a brightness consistent with the planet; every other
   body brighter than V 2 inside the frame at that instant must be on a detection. Anything else names nothing.

Positions are astrometric (light time, no aberration), as the catalog stars the solve was fitted on are.
"""
from __future__ import annotations

import logging
import math
import time as _time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import numpy as np

from . import catalogs  # noqa: F401  (sets the catalogue downloads)

log = logging.getLogger("astro_id")

START = datetime(1990, 1, 1, tzinfo=timezone.utc)  # digital sky photos; de421 covers 1900-2050
END = datetime(2040, 1, 1, tzinfo=timezone.utc)
BODIES = [("Mercury", "mercury"), ("Venus", "venus"), ("Mars", "mars"), ("Jupiter", "jupiter barycenter"),
          ("Saturn", "saturn barycenter"), ("Uranus", "uranus barycenter"), ("Neptune", "neptune barycenter")]
MOON = ("Moon", "moon")
MOON_PARALLAX_DEG = 1.1  # geocentric vs topocentric Moon, plus margin (coarse step only)
MOON_RADIUS_DEG = 0.26
DISC_RATIO = 5.0  # disc-like: npix at least this many times the median of the 20 next by flux (steps.DISC_RATIO)
DISC_FLUX = 5.0  # ... and flux at least this many times the median of the 20 brightest others
DISC_MAX = 5  # at most this many sources are searched
CORE_LEVEL = 0.9  # a disc's core: pixels at this share of the local peak, largest connected part
REFINE_HALF_MIN = 90  # the 1-minute refine spans at least +-this; longer when the body takes longer to cross
REFINE_MAX_HALF_MIN = 24 * 60  # ... twice its tolerance (wide fields), at most +-1 day
SAME_DAY_MIN = 24 * 60  # two-body solutions this close are one date
BRIGHT_MAG = 2.0  # bodies this bright inside the frame at the found instant must be on a detection
MAG_BRIGHTER, MAG_FAINTER = 1.5, 5.0  # single landing: brightness vs the planet's (identify.PLANET_MAG_*)
STAR_MAG = 8.0  # sources on a catalog star this bright are never a planet (identify.PLANET_STAR_MAG)


@dataclass
class Landing:
    body: str
    key: str
    src: int
    minutes: np.ndarray  # minutes since START (1-minute grid)
    dist: np.ndarray  # px from the source per minute
    tol: float

    @property
    def inside(self) -> np.ndarray:
        return self.minutes[self.dist <= self.tol]

    @property
    def best(self) -> int:
        return int(self.minutes[int(np.argmin(self.dist))])


@dataclass
class DateFit:
    accepted: bool
    reason: str
    time: datetime | None = None
    bodies: list[str] = field(default_factory=list)
    xy: list[tuple[float, float]] = field(default_factory=list)  # each body's source (its core), same order
    dist_px: list[float] = field(default_factory=list)
    radius_px: list[float] = field(default_factory=list)  # ring radius per body (its core), 0 when unknown
    uncertainty_min: float | None = None
    tol_px: float | None = None
    sources: int = 0
    landings: list[str] = field(default_factory=list)  # every landing found, "Body YYYY-MM-DD HH:MM"
    elapsed_s: float = 0.0
    trigger: str = "no_time"  # no_time | set_time_contradicted
    set_time: datetime | None = None  # #23: the set time the planets overruled (set_time_contradicted), else None

    def note(self) -> str:
        if not self.accepted:
            return f"no date found from the planets: {self.reason}"
        who = " and ".join(self.bodies) if len(self.bodies) <= 2 else ", ".join(self.bodies[:-1]) + " and " + self.bodies[-1]
        unc = f" (+/- {self.uncertainty_min:.0f} min)" if self.uncertainty_min is not None else ""
        return f"date found from {who}: {self.time:%Y-%m-%d ~%H:%M} UTC{unc}"

    def as_dict(self) -> dict:
        return {"accepted": self.accepted, "reason": self.reason,
                "time": None if self.time is None else self.time.isoformat(timespec="minutes"),
                "bodies": list(self.bodies), "xy": [[round(x, 1), round(y, 1)] for x, y in self.xy],
                "dist_px": [round(d, 1) for d in self.dist_px], "uncertainty_min": self.uncertainty_min,
                "tol_px": None if self.tol_px is None else round(self.tol_px, 1), "sources": self.sources,
                "landings": self.landings[:8], "elapsed_s": round(self.elapsed_s, 2), "trigger": self.trigger,
                "set_time": None if self.set_time is None else self.set_time.isoformat(timespec="minutes")}


# ---------------------------------------------------------------- ephemeris
def _minutes_to_t(minutes):
    from .core import data

    ts, _ = data.ephemeris()
    return ts.utc(START.year, START.month, START.day, 0, np.asarray(minutes, float))


def _when(minute: float) -> datetime:
    return START + timedelta(minutes=float(minute))


@lru_cache(maxsize=1)
def _coarse() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Daily geocentric astrometric (ra, dec) in degrees, START..END, per body key (0.4 s, once per process)."""
    from .core import data

    _, eph = data.ephemeris()
    n = (END - START).days + 1
    e = eph["earth"].at(_minutes_to_t(np.arange(n) * 1440.0))
    out = {}
    for _, key in BODIES + [MOON]:
        ra, dec, _ = e.observe(eph[key]).radec()
        out[key] = (np.asarray(ra._degrees), np.asarray(dec.degrees))
    return out


def positions(key: str, minutes, site=None) -> tuple[np.ndarray, np.ndarray]:
    """Astrometric (ra, dec) deg of ``key`` at ``minutes`` since START, from the site when given."""
    from .core import data

    _, eph = data.ephemeris()
    obs = eph["earth"]
    if site is not None:
        from skyfield.api import wgs84

        obs = obs + wgs84.latlon(site.lat, site.lon, elevation_m=site.elev_m)
    ra, dec, _ = obs.at(_minutes_to_t(minutes)).observe(eph[key]).radec()
    return np.atleast_1d(ra._degrees), np.atleast_1d(dec.degrees)


def _sep_deg(ra1, dec1, ra2, dec2):
    r1, d1, r2, d2 = (np.radians(np.asarray(v, float)) for v in (ra1, dec1, ra2, dec2))
    c = np.sin(d1) * np.sin(d2) + np.cos(d1) * np.cos(d2) * np.cos(r1 - r2)
    return np.degrees(np.arccos(np.clip(c, -1.0, 1.0)))


# ---------------------------------------------------------------- sources
def disc_sources(sol) -> list[int]:
    """Indices into ``sol.det`` of disc-like bright sources (brightest first): npix at least DISC_RATIO x the median
    of the 20 next by flux, flux at least DISC_FLUX x the median of the 20 brightest others, not on a matched star
    or a Hipparcos star to STAR_MAG (within max(3 fit errors, 2 PSF, 3 px))."""
    d = sol.det
    if d is None or len(d) < 5 or getattr(d, "npix", None) is None:
        return []
    from .core.identify import solve_catalog_in_view

    order = np.argsort(-np.asarray(d.flux, float))
    flux = np.asarray(d.flux, float)
    npix = np.asarray(d.npix, float)
    _, cx, cy = solve_catalog_in_view(sol, STAR_MAG)
    stars = np.r_[np.asarray(sol.match_xy, float).reshape(-1, 2), np.c_[cx, cy].reshape(-1, 2)]
    out = []
    for rank, j in enumerate(order[:DISC_MAX * 2]):
        rest = order[rank + 1:rank + 21]
        others = np.delete(order[:21], np.nonzero(order[:21] == j)[0])
        if not len(rest) or npix[j] < DISC_RATIO * max(float(np.median(npix[rest])), 1.0):
            continue
        if flux[j] < DISC_FLUX * max(float(np.median(flux[others])), 1e-9):
            continue
        r = max(3.0 * sol.local_error(d.x[j], d.y[j]), 2.0 * sol.psf_px, 3.0)
        if len(stars) and np.hypot(stars[:, 0] - d.x[j], stars[:, 1] - d.y[j]).min() <= r:
            continue
        out.append(int(j))
        if len(out) >= DISC_MAX:
            break
    return out


def refine_cores(gray: np.ndarray | None, factor: float, sol, idx: list[int]) -> list[tuple[float, float, float]]:
    """Re-centre each source on its core in ``gray`` (the photo at 1/``factor`` scale): the largest connected part
    of the pixels at CORE_LEVEL of the peak within the blob's radius. A bright disc's glare and diffraction spikes
    pull the blob's centroid off the disc (Jupiter on gold photo 02: 83 px; its core: 10 px). Falls back to the
    centroid when there is no image. Each entry is (x, y, ring radius): the core as a disc of its pixel count plus one
    star width (0 without an image)."""
    d = sol.det
    out = []
    for j in idx:
        x, y = float(d.x[j]), float(d.y[j])
        if gray is None:
            out.append((x, y, 0.0))
            continue
        from scipy import ndimage

        r = max(math.sqrt(float(d.npix[j]) / math.pi), 3.0 * sol.psf_px) / factor
        xb, yb = (x + 0.5) / factor - 0.5, (y + 0.5) / factor - 0.5
        h, w = gray.shape
        x0, x1 = max(0, int(xb - r)), min(w, int(xb + r) + 1)
        y0, y1 = max(0, int(yb - r)), min(h, int(yb + r) + 1)
        sub = gray[y0:y1, x0:x1]
        if sub.size == 0:
            out.append((x, y, 0.0))
            continue
        lab, n = ndimage.label(sub >= CORE_LEVEL * float(sub.max()))
        if n == 0:
            out.append((x, y, 0.0))
            continue
        sizes = ndimage.sum(np.ones_like(lab), lab, index=np.arange(1, n + 1))
        k = int(np.argmax(sizes)) + 1
        cy_, cx_ = ndimage.center_of_mass(lab == k)
        ring = math.sqrt(float(sizes[k - 1]) / math.pi) * factor + sol.psf_px
        out.append(((cx_ + x0 + 0.5) * factor - 0.5, (cy_ + y0 + 0.5) * factor - 0.5, ring))
    return out


# ---------------------------------------------------------------- search
def _tolerance(sol, key: str) -> float:
    from .core.identify import local_scale_deg

    tol = max(3.0 * sol.local_error(sol.width / 2, sol.height / 2), 2.0 * sol.psf_px)
    if key == "moon":
        tol += MOON_RADIUS_DEG / local_scale_deg(sol, sol.width / 2, sol.height / 2) / 3.0
    return tol


def _landings(sol, key: str, name: str, src_xy: np.ndarray, site, rfield: float, ra0: float, dec0: float):
    from .core.solve import safe_world2pix

    ra, dec = _coarse()[key]
    step = np.r_[_sep_deg(ra[1:], dec[1:], ra[:-1], dec[:-1]), 0.0]
    step = np.maximum(step, np.r_[0.0, step[:-1]])
    from .core.identify import local_scale_deg

    margin = MOON_PARALLAX_DEG if key == "moon" else 0.05
    tol = _tolerance(sol, key)
    days = np.nonzero(_sep_deg(ra, dec, ra0, dec0) <= rfield + step + margin)[0]
    if not len(days):
        return []
    # only the days whose daily track passes near a source (a wide field holds a planet for months)
    sky = sol.wcs.pixel_to_world(src_xy[:, 0], src_xy[:, 1])
    near = np.zeros(len(days), bool)
    for (sx, sy), sra, sdec in zip(src_xy, np.atleast_1d(sky.ra.deg), np.atleast_1d(sky.dec.deg)):
        reach = 2.0 * tol * local_scale_deg(sol, float(sx), float(sy))
        near |= _sep_deg(ra[days], dec[days], sra, sdec) <= step[days] + reach + margin
    days = days[near]
    if not len(days):
        return []
    hours = np.unique((days[:, None] * 24 + np.arange(25)[None, :]).ravel())
    hra, hdec = positions(key, hours * 60.0, site)
    hx, hy = safe_world2pix(sol.wcs, hra, hdec, sol.width, sol.height)
    step_px = np.hypot(np.diff(hx), np.diff(hy))  # hourly motion across the frame (NaN off it)
    step_px = np.where((np.diff(hours) == 1) & np.isfinite(step_px), step_px, 0.0)
    motion = np.maximum(np.r_[0.0, step_px], np.r_[step_px, 0.0])
    out = []
    for s, (sx, sy) in enumerate(src_xy):
        dd = np.hypot(hx - sx, hy - sy)
        dd = np.where(np.isfinite(dd), dd, np.inf)
        contiguous_prev = np.r_[False, np.diff(hours) == 1]
        contiguous_next = np.r_[np.diff(hours) == 1, False]
        prev = np.r_[np.inf, dd[:-1]]
        nxt = np.r_[dd[1:], np.inf]
        prev = np.where(contiguous_prev, prev, np.inf)
        nxt = np.where(contiguous_next, nxt, np.inf)
        cand = np.nonzero((dd <= prev) & (dd <= nxt) & np.isfinite(dd) & (dd <= tol + 0.5 * motion + 1.0))[0]
        seen: list[tuple[int, int]] = []
        for i in cand:
            m0 = int(hours[i]) * 60
            if any(abs(m0 - m) < max(180, h) for m, h in seen):
                continue
            # wide enough to hold the whole landing (twice the tolerance at the local hourly motion), so the
            # reported uncertainty is not clipped and two bodies' landings can overlap (review 2026-12-15)
            cross = 60.0 * 2.0 * tol / max(float(motion[i]), 1e-6)
            half = int(min(max(REFINE_HALF_MIN, cross), REFINE_MAX_HALF_MIN))
            mins = np.arange(m0 - half, m0 + half + 1, dtype=float)
            fra, fdec = positions(key, mins, site)
            fx, fy = safe_world2pix(sol.wcs, fra, fdec, sol.width, sol.height)
            fd = np.hypot(fx - sx, fy - sy)
            fd = np.where(np.isfinite(fd), fd, np.inf)
            if fd.min() <= tol:
                seen.append((m0, half))
                out.append(Landing(name, key, s, mins.astype(int), fd, tol))
    return out


def _pairs(landings: list[Landing]):
    """(score, minute, [landings]) for each pair of bodies on different sources that land at the same minute."""
    sols = []
    for a_i, a in enumerate(landings):
        for b in landings[a_i + 1:]:
            if a.body == b.body or a.src == b.src:
                continue
            common, ia, ib = np.intersect1d(a.minutes, b.minutes, return_indices=True)
            if not len(common):
                continue
            score = np.maximum(a.dist[ia] / a.tol, b.dist[ib] / b.tol)
            ok = score <= 1.0
            if not ok.any():
                continue
            k = int(np.argmin(score))
            span = common[ok]
            sols.append((float(score[k]), int(common[k]), [a, b], (int(span.min()), int(span.max()))))
    return sols


def search_date(sol, src_xy, site=None, src_flux=None) -> DateFit:
    """The date at which planets (and, with a site, the Moon) land on the sources ``src_xy`` (full-res px), or a
    rejected fit saying why. ``src_flux`` (detection flux per source) enables the single-landing brightness check."""
    t0 = _time.perf_counter()
    src_xy = np.asarray(src_xy, float).reshape(-1, 2)
    fit = DateFit(False, "no disc-like bright source", sources=len(src_xy))
    if not len(src_xy) or sol.wcs is None:
        return fit
    c = sol.wcs.pixel_to_world((sol.width - 1) / 2, (sol.height - 1) / 2)
    corner = sol.wcs.pixel_to_world(0, 0)
    rfield = float(c.separation(corner).deg)
    ra0, dec0 = float(c.ra.deg), float(c.dec.deg)
    bodies = BODIES + ([MOON] if site is not None else [])
    landings: list[Landing] = []
    for name, key in bodies:
        landings += _landings(sol, key, name, src_xy, site, rfield, ra0, dec0)
    fit.tol_px = _tolerance(sol, "mars")
    fit.landings = [f"{l.body} {_when(l.best):%Y-%m-%d %H:%M}" for l in sorted(landings, key=lambda l: l.best)]
    pairs = _pairs(landings)
    chosen: list[Landing] = []
    if pairs:
        pairs.sort(key=lambda p: p[0])
        best = pairs[0]
        if any(abs(p[1] - best[1]) > SAME_DAY_MIN for p in pairs[1:]):
            fit.reason = "planets land together at more than one date"
            fit.elapsed_s = _time.perf_counter() - t0
            return fit
        minute, span = best[1], best[3]
        chosen = list(best[2])
        for p in pairs[1:]:  # a third body on another source at the same instant joins
            for l in p[2]:
                if l.body not in {c_.body for c_ in chosen} and l.src not in {c_.src for c_ in chosen}:
                    hit = np.nonzero(l.minutes == minute)[0]
                    if len(hit) and l.dist[hit[0]] <= l.tol:
                        chosen.append(l)
        fit.reason = f"{len(chosen)} planets land on their discs at the same instant"
    else:
        if not landings:
            fit.reason = "no planet lands on a disc-like source between 1990 and 2040"
            fit.elapsed_s = _time.perf_counter() - t0
            return fit
        if len(landings) > 1:
            fit.reason = f"ambiguous: {len(landings)} possible dates for one planet"
            fit.elapsed_s = _time.perf_counter() - t0
            return fit
        l = landings[0]
        minute = l.best
        ins = l.inside
        span = (int(ins.min()), int(ins.max()))
        chosen = [l]
        why = _brightness_mismatch(sol, l, minute, src_flux)
        if why:
            fit.reason = f"one possible date ({l.body} {_when(minute):%Y-%m-%d}), but {why}"
            fit.elapsed_s = _time.perf_counter() - t0
            return fit
        fit.reason = "one planet lands on its disc at only one date"
    t = _when(minute)
    missing = _missing_bright(sol, t, site, {l.body for l in chosen})
    if missing:
        fit.reason = f"at {t:%Y-%m-%d %H:%M} UTC {missing} would be in the frame with nothing there"
        fit.elapsed_s = _time.perf_counter() - t0
        return fit
    order = sorted(chosen, key=lambda l: [b for b, _ in BODIES + [MOON]].index(l.body))
    fit.accepted = True
    fit.time = t
    fit.bodies = [l.body for l in order]
    fit.xy = [(float(src_xy[l.src][0]), float(src_xy[l.src][1])) for l in order]
    fit.dist_px = [float(l.dist[np.nonzero(l.minutes == minute)[0][0]]) for l in order]
    fit.uncertainty_min = float(max(minute - span[0], span[1] - minute, 1))
    fit.elapsed_s = _time.perf_counter() - t0
    return fit


def _brightness_mismatch(sol, l: Landing, minute: int, src_flux) -> str | None:
    """A reason the single landing's source is not that planet by brightness, or None when it matches."""
    from .core.identify import _zero_point, body_magnitude

    if l.key == "moon":
        return None
    if src_flux is None or len(src_flux) <= l.src or not src_flux[l.src] > 0:
        return "its brightness cannot be checked"
    zp = _zero_point(sol)
    if zp is None:
        return "its brightness cannot be checked (no zero point)"
    est = zp - 2.5 * math.log10(float(src_flux[l.src]))
    mag = body_magnitude(l.key, _when(minute), 99.0)
    if not mag - MAG_BRIGHTER <= est <= mag + MAG_FAINTER:
        return f"the source (V {est:.1f}) is not as bright as {l.body} (V {mag:.1f})"
    return None


def _missing_bright(sol, t: datetime, site, used: set[str]) -> str | None:
    """The first body brighter than BRIGHT_MAG inside the frame at ``t`` with no detection within the tolerance
    (or on a bright blob), or None."""
    from .core.identify import body_magnitude, bright_radii, bright_sources, in_frame
    from .core.solve import safe_world2pix

    d = sol.det
    bx, by, _ = bright_sources(sol)
    brad = bright_radii(sol)
    minute = (t - START).total_seconds() / 60
    for name, key in BODIES + ([MOON] if site is not None else []):
        if name in used:
            continue
        ra, dec = positions(key, [minute], site)
        x, y = safe_world2pix(sol.wcs, ra, dec, sol.width, sol.height)
        if not in_frame(sol, x, y)[0]:
            continue
        if key != "moon" and body_magnitude(key, t, 99.0) > BRIGHT_MAG:
            continue
        tol = _tolerance(sol, key)
        near = d is not None and len(d) and np.hypot(d.x - x[0], d.y - y[0]).min() <= tol
        blob = len(bx) and (np.hypot(bx - x[0], by - y[0]) <= tol + brad).any()
        if not (near or blob):
            return name
    return None


def lands_at(sol, t: datetime, site, src_xy, tol_min: float = 0.0) -> bool:
    """Does any planet (or, with a site, the Moon) land on one of ``src_xy`` at ``t`` (+-``tol_min``)?"""
    from .core.solve import safe_world2pix

    src_xy = np.asarray(src_xy, float).reshape(-1, 2)
    if not len(src_xy):
        return False
    m = (t - START).total_seconds() / 60
    mins = np.array([m - tol_min, m, m + tol_min])
    for name, key in BODIES + ([MOON] if site is not None else []):
        ra, dec = positions(key, mins, site)
        x, y = safe_world2pix(sol.wcs, ra, dec, sol.width, sol.height)
        dd = np.hypot(x[:, None] - src_xy[None, :, 0], y[:, None] - src_xy[None, :, 1])
        if np.isfinite(dd).any() and np.nanmin(dd) <= _tolerance(sol, key):
            return True
    return False


# ---------------------------------------------------------------- pipeline glue
def run(sol, path, crop, site, t_set: datetime | None, tol_min: float, has_exif_time: bool) -> DateFit | None:
    """The date search for one solved frame, or None when it does not apply: the photo has an EXIF time, or it has
    no disc-like bright source, or the time set for it (``t_set``: --time, Facet's date) already puts a planet or
    the Moon on one."""
    if has_exif_time or sol is None or not getattr(sol, "solved", False):
        return None
    t0 = _time.perf_counter()
    idx = disc_sources(sol)
    if not idx:
        return None
    gray, factor = None, 1.0
    try:
        from .imageio import load_gray

        gray, factor = load_gray(path, 2, crop=crop), 2.0
    except Exception as exc:  # noqa: BLE001 - no image: the blob centroids are used
        log.debug("planet date: cannot read %s (%s)", path, exc)
    cores = refine_cores(gray, factor, sol, idx)
    xy = [(x, y) for x, y, _ in cores]
    if t_set is not None and lands_at(sol, t_set, site, xy, tol_min):
        return None
    fit = search_date(sol, xy, site, src_flux=np.asarray(sol.det.flux, float)[idx])
    if fit.accepted:
        rings = {(round(x, 3), round(y, 3)): r for x, y, r in cores}
        fit.radius_px = [rings.get((round(x, 3), round(y, 3)), 0.0) for x, y in fit.xy]
    fit.trigger = "no_time" if t_set is None else "set_time_contradicted"
    fit.set_time = t_set
    fit.elapsed_s = _time.perf_counter() - t0
    log.info("%s: %s (%.2f s)", getattr(path, "name", path), fit.note(), fit.elapsed_s)
    return fit


def place_bodies(ident, fit: DateFit, sol, site) -> None:
    """Put the bodies that fixed the date on their cores (``placed: photo``): they are shown (visibility 100 x
    horizon margin) and their place no longer rests on the unconfirmed clock, so they are not held, as an applied
    planet clock fit does (2026-12-18: the hold replaced the 64 cap; the no-site cap is gone, its error is in
    ``position_err_px``). The planet clock fit (``ident.planet_fit``) is dropped: the date fit supersedes it (it
    measured against the blob centroid)."""
    from .core import confidence as C
    from .core.identify import _disc_radius

    if sol.grade not in C.PLATE_GRADES:  # no plate, nothing named (identify zeroed every object): keep it so
        return
    psf = max(sol.psf_px, 2.0)
    rings = list(fit.radius_px) + [0.0] * (len(fit.bodies) - len(fit.radius_px))
    for name, (x, y), ring in zip(fit.bodies, fit.xy, rings):
        o = next((o for o in ident.objects if o.name == name and o.kind in ("planet", "moon")), None)
        if o is None:
            continue
        o.x, o.y, o.placed, o.sep_deg = x, y, "photo", 0.0
        o.radius_px = max(o.radius_px, ring or _disc_radius(sol, x, y, psf))
        o.confidence = max(o.confidence, C.combine(1.0, C.horizon_margin(o.alt_min)))
        o.held = None
        o.position_err_px = sol.local_error(x, y)
    ident.planet_fit = None
    ident.objects.sort(key=lambda o: (-o.confidence, o.name))
