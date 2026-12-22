"""Identify catalog objects in a solved frame and score them."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np

from . import confidence as C
from . import data
from . import tagpolicy as TP
from .config import Site
from .solve import Solution, safe_world2pix
from .timeutil import window

PLANETS = [  # (display name, ephemeris key, kind, fallback magnitude)
    ("Mercury", "mercury", "planet", 0.0), ("Venus", "venus", "planet", -4.2), ("Mars", "mars", "planet", 1.0),
    ("Jupiter", "jupiter barycenter", "planet", -2.3), ("Saturn", "saturn barycenter", "planet", 0.7),
    ("Uranus", "uranus barycenter", "planet", 5.7), ("Neptune", "neptune barycenter", "planet", 7.8),
    ("Moon", "moon", "moon", -10.0), ("Sun", "sun", "star", -26.7),
]
BRIGHT_BODY_MAG = 2.0  # bodies at least this bright must coincide with one of the brightest sources
MOON_PARALLAX_DEG = 0.95  # the Moon's largest geocentric parallax: its position error without a site (accuracy)
STAR_MAG_MAX = 4.5  # named stars fainter than this are not reported (clutter)


@dataclass
class Obj:
    name: str
    kind: str
    confidence: int
    x: float | None
    y: float | None
    radius_px: float = 0.0
    alt_min: float | None = None
    sep_deg: float | None = None  # planets/Moon: distance from prediction to nearest bright source
    mag: float | None = None
    figure: list[tuple[float, float, float, float]] = field(default_factory=list)  # constellation segments
    figure_sky: list[tuple[float, float, float, float]] = field(default_factory=list)  # same segments, (ra,dec,ra,dec) deg
    level: int = TP.LEVEL_STAR
    ra: float | None = None
    dec: float | None = None
    parent: str | None = None  # tag of the constellation it lies in (None for constellations)
    member_of: str | None = None  # tag of the cluster/asterism that subsumes it
    groups: list[str] = field(default_factory=list)  # every group it is geometrically part of
    taggable: bool = True
    style: str = "plain"
    hips: tuple[int, ...] = ()  # star: its HIP id; asterism: member HIP ids
    placed: str | None = None  # "photo": a planet put on its detected disc by a clear time fit
    confirmed: str | None = None  # deep-sky object the photo confirms (B-G9): "pair" | "shape" | "seen"
    # plate accuracy, never in ``confidence`` (2026-12-18): how far the label may sit from the object, and why a
    # body is held from tagging ("clock": its place rests on a clock that is not confirmed)
    position_err_px: float | None = None
    held: str | None = None

    @property
    def tier(self) -> str:
        return C.tier(self.confidence)

    @property
    def tag(self) -> str:
        return TP.styled_tag(self.name, self.level, self.kind, self.style)

    def as_dict(self) -> dict:
        return {
            "name": self.name, "tag": self.tag, "kind": self.kind, "confidence": int(self.confidence),
            "tier": self.tier,
            "x": None if self.x is None else round(float(self.x), 1),
            "y": None if self.y is None else round(float(self.y), 1),
            "level": int(self.level),
            "magnitude": None if self.mag is None or self.level == TP.LEVEL_CONSTELLATION
            else round(float(self.mag), 2),
            "parent": self.parent, "member_of": self.member_of,
            "taggable": bool(self.taggable) and not self.held,
            **({"position_err_px": round(float(self.position_err_px), 1)} if self.position_err_px is not None else {}),
            **({"held": self.held} if self.held else {}),
            **({"placed": self.placed} if self.placed else {}),
            **({"confirmed": self.confirmed} if self.confirmed else {}),
        }


make_tag = TP.make_tag


@dataclass
class Identification:
    objects: list[Obj]
    best_fit_time: datetime | None = None
    time_flag: str | None = None
    checks: dict = field(default_factory=dict)
    sky: dict | None = None  # sky_check(): does the solved field agree with the time and site? None without a site
    planet_fit: "PlanetFit | None" = None  # the time a planet pins (planet_best_fit), None without one


@dataclass
class PlanetFit:
    """The time at which a planet's ephemeris position lands on a bright source next to it."""
    body: str
    best_fit_time: datetime
    delta_min: float  # best_fit_time - photo time
    uncertainty_min: float  # the fit's position error expressed as time along the planet's track
    rate_px_h: float  # how fast the planet moves across the frame
    src_x: float
    src_y: float
    clear: bool = False  # one source, far brighter than the frame's stars: safe to place the planet on it
    outside: bool = False  # off by more than its own uncertainty and the time tolerance (set by identify)
    applied: bool = False  # the planet was placed on the source and the other bodies use best_fit_time
    pred_x: float | None = None  # the planet's predicted spot at the photo time
    pred_y: float | None = None
    guard: str | None = None  # the first ``clear`` guard that failed (None when clear)


# The solved frame is its own proof that the stars the fit matched were above the horizon when it was taken. When a
# good share of them sits below the horizon at the time used, the clock (or the site) is wrong, not the sky.
SKY_BELOW_DEG = -2.0        # refraction (~0.5 deg) plus ~150 km of site error: a matched star below this was not up
SKY_BELOW_FRACTION = 0.25   # this share of the matched stars below SKY_BELOW_DEG over the whole time window
SKY_BELOW_CENTRE_DEG = -10.0  # fewer than 3 matched stars: judge by the field centre (a frame may hold foreground)


def sky_check(sol, cra, cdec, hip_index, matched: set[int], times: list[datetime], site: Site | None) -> dict | None:
    """Is the solved field above the horizon at ``times`` from ``site``? ``None`` without a site (nothing to check).

    ``below_horizon`` is True when at least SKY_BELOW_FRACTION of the stars the fit matched are below SKY_BELOW_DEG at
    every sampled time (or, with fewer than 3 matched stars, the field centre is below SKY_BELOW_CENTRE_DEG)."""
    if site is None or sol.center is None:
        return None
    _, cmax = altitude_window([sol.center[0]], [sol.center[1]], times, site)
    centre = float(cmax[0])
    ii = [hip_index[h] for h in matched if h in hip_index]
    frac = None
    if len(ii) >= 3:
        _, amax = altitude_window(cra[ii], cdec[ii], times, site)
        frac = float(np.mean(amax < SKY_BELOW_DEG))
        below = frac >= SKY_BELOW_FRACTION
    else:
        below = centre < SKY_BELOW_CENTRE_DEG
    return {"below_horizon": bool(below), "field_alt_deg": round(centre, 1),
            "stars_below_fraction": None if frac is None else round(frac, 2)}


# ---------------------------------------------------------------- sky helpers
def _skyfield_times(times: list[datetime]):
    ts, _ = data.ephemeris()
    return ts.from_datetimes(times)


def altitudes(ra_deg: np.ndarray, dec_deg: np.ndarray, times: list[datetime], site: Site) -> np.ndarray:
    """Geometric altitude (deg) of fixed ICRS positions; shape (n_times, n_objects).

    Precession since J2000 (~0.4 deg) and refraction are ignored: both are far below the 3 deg margin."""
    t = _skyfield_times(times)
    lst = (np.atleast_1d(t.gast) * 15.0 + site.lon)[:, None]
    ha = np.radians(lst - np.asarray(ra_deg)[None, :])
    phi = math.radians(site.lat)
    dec = np.radians(np.asarray(dec_deg))[None, :]
    s = math.sin(phi) * np.sin(dec) + math.cos(phi) * np.cos(dec) * np.cos(ha)
    return np.degrees(np.arcsin(np.clip(s, -1, 1)))


def altitude_window(ra, dec, times: list[datetime], site: Site | None):
    """(worst-case = minimum, maximum) altitude over the sampled time window, per object."""
    if site is None:
        return None, None
    a = altitudes(np.atleast_1d(ra), np.atleast_1d(dec), times, site)
    return a.min(axis=0), a.max(axis=0)


def body_positions(key: str, times: list[datetime], site: Site | None):
    """Apparent (topocentric if site) RA/Dec (deg, ICRS-aligned) and altitude (deg or None) per time."""
    from skyfield.api import wgs84

    ts, eph = data.ephemeris()
    t = _skyfield_times(times)
    earth = eph["earth"]
    obs = earth + wgs84.latlon(site.lat, site.lon, elevation_m=site.elev_m) if site else earth
    app = obs.at(t).observe(eph[key]).apparent()
    ra, dec, _ = app.radec()
    alt = app.altaz()[0].degrees if site else None
    return np.atleast_1d(ra._degrees), np.atleast_1d(dec.degrees), (None if alt is None else np.atleast_1d(alt))


def body_magnitude(key: str, t: datetime, fallback: float) -> float:
    try:
        from skyfield.magnitudelib import planetary_magnitude

        ts, eph = data.ephemeris()
        tt = ts.from_datetime(t)
        m = float(planetary_magnitude(eph["earth"].at(tt).observe(eph[key])))
        return m if math.isfinite(m) else fallback
    except Exception:
        return fallback


# ---------------------------------------------------------------- frame helpers
def project(sol: Solution, ra, dec):
    """Pixel coords (full res); NaN where the fitted projection cannot be trusted."""
    return safe_world2pix(sol.wcs, ra, dec, sol.width, sol.height)


def in_frame(sol: Solution, x, y, pad: float = 0.0):
    x, y = np.asarray(x), np.asarray(y)
    return np.isfinite(x) & np.isfinite(y) & (x >= -pad) & (y >= -pad) & (x <= sol.width - 1 + pad) & (y <= sol.height - 1 + pad)


def local_scale_deg(sol: Solution, x: float, y: float) -> float:
    a = sol.wcs.pixel_to_world([x, x + 10], [y, y])
    return float(a[0].separation(a[1]).deg) / 10.0


def fraction_inside(sol: Solution, x: float, y: float, r: float, n: int = 24) -> float:
    if r <= 1:
        return 1.0
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return float(np.mean(in_frame(sol, x + r * np.cos(ang), y + r * np.sin(ang))))


def bright_order(sol: Solution, n: int = 150) -> np.ndarray:
    """Indices into ``sol.det`` of the ``n`` brightest sources, brightest first."""
    d = sol.det
    # A photo worked at its own pixels clips hundreds of stars in 8 bits, so peaks no longer rank them
    # (B-E1); a halved frame keeps peak order, which sinks bright diffuse blobs (twilight sky, glow).
    return (d.order_by_brightness() if getattr(sol, "reduce", 2) == 1 else d.order_by_peak())[:n]


def bright_sources(sol: Solution, n: int = 150):
    o = bright_order(sol, n)
    d = sol.det
    return d.x[o], d.y[o], d.flux[o]


def bright_radii(sol: Solution, n: int = 150) -> np.ndarray:
    """Blob radius (px, a disc of the source's pixel count) of each of the ``n`` brightest sources."""
    d = sol.det
    o = bright_order(sol, n)
    if getattr(d, "npix", None) is None:
        return np.zeros(len(o))
    return np.sqrt(np.asarray(d.npix, float)[o] / math.pi)


def _disc_radius(sol: Solution, x: float, y: float, psf: float) -> float:
    """The ring radius for a planet at (x, y): the nearest detection within 3 star widths, as a disc of its pixel
    count, plus one star width of margin, at most 4 % of the frame width. 0 when nothing is detected there."""
    d = sol.det
    if d is None or not len(d.x) or getattr(d, "npix", None) is None:
        return 0.0
    dist = np.hypot(d.x - x, d.y - y)
    j = int(np.argmin(dist))
    if dist[j] > 3 * psf:
        return 0.0
    return float(min(math.sqrt(float(d.npix[j]) / math.pi) + psf, 0.04 * sol.width))


PLANET_GLOW_DEG = 0.5  # a bright planet's glow is looked for this far from its predicted spot
PLANET_GLOW_VS_STARS = 3.0  # ... larger than this many times a matched star's pixels
PLANET_GLOW_FLUX = 5.0  # ... and this many times the flux of the median of the 20 brightest other sources


def _planet_glow(sol: Solution, x: float, y: float, psf: float, others=(), moon=None):
    """(x, y) of a bright planet's glow near its predicted spot, or None: the brightest detection within
    PLANET_GLOW_DEG, larger than PLANET_GLOW_VS_STARS matched stars, PLANET_GLOW_FLUX times the frame's bright
    stars, and not on a matched star or a catalog star to PLANET_STAR_MAG (its own radius + 2 PSF). Never the
    Moon's glow (within PLANET_MOON_DEG of its prediction), and never a source nearer another body's prediction
    (``others``) than this planet's: two planets do not share a glow. A satellite trail is not ruled out by shape
    (the detections carry no elongation); the brightness and size guards make one unlikely."""
    d = sol.det
    if d is None or len(d) < 5 or getattr(d, "npix", None) is None or len(sol.match_xy) == 0:
        return None
    from scipy.spatial import cKDTree

    sc = local_scale_deg(sol, x, y)
    tree = cKDTree(np.c_[d.x, d.y])
    near = tree.query_ball_point([x, y], max(PLANET_GLOW_DEG / sc, 3 * psf))
    if not near:
        return None
    j = max(near, key=lambda k: float(d.flux[k]))
    sx, sy = float(d.x[j]), float(d.y[j])
    if moon is not None and math.hypot(sx - moon[0], sy - moon[1]) * sc <= PLANET_MOON_DEG:
        return None
    mine = math.hypot(sx - x, sy - y)
    if any(math.hypot(sx - ox, sy - oy) < mine for ox, oy in others):
        return None
    _, mi = tree.query(sol.match_xy)
    if float(d.npix[j]) < PLANET_GLOW_VS_STARS * float(np.median(d.npix[np.atleast_1d(mi)])):
        return None
    others = np.sort(np.delete(np.asarray(d.flux, float), j))[::-1][:PLANET_STARS_N]
    if not len(others) or float(d.flux[j]) < PLANET_GLOW_FLUX * float(np.median(others)):
        return None
    _, cx, cy = solve_catalog_in_view(sol, PLANET_STAR_MAG)
    bright = np.r_[np.asarray(sol.match_xy, float).reshape(-1, 2), np.c_[cx, cy].reshape(-1, 2)]
    rb = math.sqrt(float(d.npix[j]) / math.pi) + 2.0 * psf
    if len(bright) and np.hypot(bright[:, 0] - d.x[j], bright[:, 1] - d.y[j]).min() <= rb:
        return None
    return float(d.x[j]), float(d.y[j])


# ---------------------------------------------------------------- main
def identify(sol: Solution, t_true: datetime, tol_min: float, site: Site | None, time_source: str,
             policy: TP.TagPolicy | None = None, min_confidence: int = 65, clock_default: bool = False) -> Identification:
    """``clock_default``: the clock offset is the page's untouched default (+0m from a folder setup), so a clear
    planet fit may still overrule it (0.8.1: the standalone page saves +0m before the user ever looks at 2. Time)."""
    # 2026-12-18: every confidence below is visibility only (confidence.py, THE RULE); the plate's grade, the fit
    # error and the clock stay on the accuracy side (Solve check, position_err_px, held)
    times = window(t_true, tol_min)
    epoch = t_true.year + (t_true.timetuple().tm_yday - 0.5) / 365.25
    psf = max(sol.psf_px, 2.0)
    lim = sol.lim_mag
    objs: list[Obj] = []
    cat = data.hipparcos()
    cra, cdec = cat.at_epoch(epoch)
    hip_index = cat.index_of()
    matched = set(int(h) for h in sol.match_hip)
    center_scale = local_scale_deg(sol, sol.width / 2, sol.height / 2)
    psf_arcmin = psf * center_scale * 60

    # Horizon checks need a time we can trust. Stars, constellations, asterisms and deep-sky objects are placed by the
    # plate solve, not by the clock, so a wrong or unconfirmed clock must never drop or lower them; a star the fit
    # matched is never dropped or lowered at all (it is in the photo). The check is used only when the time is
    # confirmed (an offset, even +0m, --time or Facet's corrected time), a site is known and the solved field agrees
    # with them; then it rules out catalog objects the fit did not see that sit below the horizon (behind the ground)
    # and the Sun, Moon and planets below it.
    sky = sky_check(sol, cra, cdec, hip_index, matched, times, site)
    sky_wrong = bool(sky and sky["below_horizon"])
    trust_horizon = site is not None and time_source in ("config", "facet") and not sky_wrong

    def alt_window(ra, dec):
        return altitude_window(ra, dec, times, site) if trust_horizon else (None, None)

    bx, by, bflux = bright_sources(sol)
    brad = bright_radii(sol)

    # ---- named stars
    names = data.star_names()
    star_terms: dict[int, int] = {}   # id(Obj) -> hip, for _star_discs
    hips = [h for h, (_, v) in names.items() if v <= STAR_MAG_MAX and h in hip_index]
    if hips:
        ii = np.array([hip_index[h] for h in hips])
        x, y = project(sol, cra[ii], cdec[ii])
        inf = in_frame(sol, x, y)
        amin, amax = alt_window(cra[ii], cdec[ii])
        for k in np.nonzero(inf)[0]:
            h = hips[k]
            seen = h in matched
            if amax is not None and amax[k] < 0 and not seen:
                continue
            name, vmag = names[h]
            err = sol.local_error(x[k], y[k])
            blob = None if seen else _star_blob(sol, x[k], y[k], bx, by, brad)
            # B-G6: a bright star the fit skipped (clipped, or its glow merged with a nebula: Antares) that sits on
            # a bright source's blob is seen
            dd = 1.0 if seen or blob is not None else C.detectability(vmag, lim)
            m = C.horizon_margin(None if amin is None or seen else float(amin[k]))
            objs.append(Obj(name, "star", C.combine(dd, m, seen or blob is not None), float(x[k]), float(y[k]),
                            alt_min=None if amin is None else float(amin[k]), mag=vmag, level=TP.LEVEL_STAR,
                            ra=float(cra[ii[k]]), dec=float(cdec[ii[k]]), hips=(h,), position_err_px=err))
            star_terms[id(objs[-1])] = h

    # ---- deep-sky objects
    dsos = data.deep_sky()
    seen_dsos: list[tuple] = []  # (Obj, DSO, fit error) of every seen one, for _dso_confirm
    if dsos:
        ra = np.array([o.ra for o in dsos])
        dec = np.array([o.dec for o in dsos])
        x, y = project(sol, ra, dec)
        inf = in_frame(sol, x, y)
        amin, amax = alt_window(ra, dec)
        for k in np.nonzero(inf)[0]:
            if amax is not None and amax[k] < 0:
                continue
            o = dsos[k]
            sc = local_scale_deg(sol, x[k], y[k])
            r_px = (o.size_arcmin / 60 / 2) / sc
            err = sol.local_error(x[k], y[k])
            seen = _dso_seen(sol, x[k], y[k], r_px, err, psf) or _glow_seen(sol, o, x[k], y[k], r_px, err, psf)
            dd = 1.0 if seen else C.detectability(C.extended_mag(o.vmag, o.size_arcmin, psf_arcmin), lim)
            m = C.frame_margin(fraction_inside(sol, x[k], y[k], r_px)) * C.horizon_margin(
                None if amin is None else float(amin[k]))
            objs.append(Obj(o.name, o.kind, C.combine(dd, m, seen), float(x[k]), float(y[k]), radius_px=r_px,
                            alt_min=None if amin is None else float(amin[k]), mag=o.vmag, level=TP.LEVEL_CATALOG,
                            ra=o.ra, dec=o.dec, position_err_px=err))
            if seen:
                seen_dsos.append((objs[-1], o, err))
        # B-G9: name the evidence for a seen object whose footprint, pair or shape the photo confirms
        _dso_confirm(sol, seen_dsos, psf)

    # ---- Sun, Moon, planets (time-dependent)
    bx, by, bflux = bright_sources(sol)
    brad = bright_radii(sol)
    # unconfirmed clock, or a clock the photo itself contradicts: a body's place rests on an unchecked time, so it is
    # held from tagging (plate accuracy: ``held``), whatever the photo shows there (2026-12-18, was a 64 cap)
    hold = "clock" if (time_source not in ("config", "facet") or sky_wrong) else None

    def bodies(t_b: datetime):
        """Sun, Moon and planets at time ``t_b``: (objects, checks, Moon best fit, planet fits)."""
        times_b = window(t_b, tol_min)
        objs_b: list[Obj] = []
        checks: dict = {}
        best_fit = None
        mid = len(times_b) // 2
        planet_fits: list[PlanetFit] = []
        for name, key, kind, mag_fb in PLANETS:
            ra, dec, alt = body_positions(key, times_b, site)
            if not trust_horizon:
                alt = None  # topocentric position kept; no horizon verdict at a time we cannot trust
            x, y = project(sol, ra, dec)
            if not in_frame(sol, x[mid:mid + 1], y[mid:mid + 1])[0]:
                continue
            if alt is not None and alt.max() < 0:
                continue
            mag = body_magnitude(key, t_b, mag_fb)
            spread = float(np.nanmax(np.hypot(x - x[mid], y - y[mid]))) if np.isfinite(x).all() else 0.0
            err = math.hypot(sol.local_error(x[mid], y[mid]), spread)
            sc = local_scale_deg(sol, x[mid], y[mid])
            bright = mag <= BRIGHT_BODY_MAG
            # without a site the Moon's geocentric place can be up to MOON_PARALLAX_DEG off (accuracy)
            par_px = MOON_PARALLAX_DEG / sc if (key == "moon" and site is None) else 0.0
            if bright:  # Moon, Venus, Jupiter...: must be one of the brightest sources, within 0.5 deg
                cx_, cy_ = bx, by
                search = max(3 * err, 0.5 / sc) + par_px
            else:  # Uranus, Neptune, faint Mercury: any detection, but only within the fit error
                cx_, cy_ = sol.det.x, sol.det.y
                search = max(3 * err, 2 * psf)
            sep_deg = None
            found = False
            dist_j = None
            if len(cx_):
                dist = np.hypot(cx_ - x[mid], cy_ - y[mid])
                j = int(np.argmin(dist))
                dist_j = float(dist[j])
                sep_deg = dist_j * sc
                found = dist_j <= search
                checks[name] = {"pred_x": float(x[mid]), "pred_y": float(y[mid]), "src_x": float(cx_[j]),
                                "src_y": float(cy_[j]), "sep_deg": round(sep_deg, 3), "found": bool(found),
                                "bright": bright}
            # visibility (2026-12-18, review): a body counts as shown only on its own source: the Moon on a bright
            # source in its search, a planet on a source that is not a catalog star within its fit error (B-G4).
            # Not shown: 0.5 x detectability; a bright body with no detection at all near its spot is not in this
            # photo there: 0.
            seen = found and (key == "moon" or _on_planet_source(sol, float(x[mid]), float(y[mid]), float(cx_[j]),
                                                                 float(cy_[j]), psf))
            if seen:
                dd = 1.0
            elif bright and not _any_detection(sol, float(x[mid]), float(y[mid]), max(3 * err, 2 * psf) + par_px):
                dd = 0.0
            else:
                dd = 0.5 * C.detectability(mag, lim)
            if name in checks:
                checks[name]["seen"] = bool(seen)
            m = C.horizon_margin(None if alt is None else float(alt.min()))
            conf = C.combine(dd, m, seen)
            pos_err = math.hypot(min(err, dist_j) if found else err, par_px)
            objs_b.append(Obj(name, kind, conf, float(x[mid]), float(y[mid]), alt_min=None if alt is None else float(alt.min()),
                            sep_deg=sep_deg, mag=mag, level=TP.LEVEL_BODY, ra=float(ra[mid]), dec=float(dec[mid]),
                            position_err_px=pos_err, held=hold))
            if key == "moon" and found:
                best_fit = moon_best_fit_time(sol, cx_[j], cy_[j], t_b, site)
            if key not in ("moon", "sun"):
                pf = planet_best_fit(sol, name, key, float(x[mid]), float(y[mid]), t_b, site, bx, by, bflux,
                                     planet_mag=mag)
                if pf is not None:
                    planet_fits.append(pf)
        return objs_b, checks, best_fit, planet_fits

    body_objs, checks, best_fit, planet_fits = bodies(t_true)
    # the planet that moves fastest across the frame pins the time best (slow planets give coarse fits)
    planet_fit = max(planet_fits, key=lambda f: f.rate_px_h) if planet_fits else None
    if planet_fit is not None:
        planet_fit.outside = abs(planet_fit.delta_min) > max(planet_fit.uncertainty_min, tol_min)
    # Lock on the strongest object, then do the rest (owner 2026-12-13): a clear fit that disagrees with the
    # clock puts that planet on its disc, and every other moving body is computed at the fitted time. Stars
    # and deep-sky objects do not depend on the time. An ambiguous fit changes nothing (warning only).
    # Only an unconfirmed clock (EXIF, or "clock" = no photo time, the PC clock, B-E6) is overruled: an offset the
    # user set, Facet's date or --time is kept and the fit only warns (review 2026-12-13).
    if planet_fit is not None and planet_fit.clear and planet_fit.outside \
            and (time_source in ("exif", "clock") or clock_default):
        planet_fit.applied = True
        body_objs, checks, best_fit, _ = bodies(planet_fit.best_fit_time)
        for o in body_objs:
            if o.name == planet_fit.body:
                o.x, o.y, o.placed, o.sep_deg = planet_fit.src_x, planet_fit.src_y, "photo", 0.0
                # 0.8.1: it sits on its own disc, found by the photo, so it is shown (visibility) and its place no
                # longer rests on the unconfirmed clock: not held, unless the sky contradicts the clock
                o.confidence = max(o.confidence, C.combine(1.0, C.horizon_margin(o.alt_min)))
                o.held = "clock" if sky_wrong else None
                o.position_err_px = sol.local_error(o.x, o.y)
    # 0.8.1 owner "Venus, circle is smaller than the object; Mars is just very small": a planet found on a
    # detected disc gets a ring sized from that disc (its glow in the photo), not the fixed minimum.
    # Lock on: a bright planet near its predicted spot whose glow the photo plainly shows (much brighter than the
    # stars, larger than a star, not a catalog star) gets its ring on that glow, even without a clock fit (photo 03:
    # Venus 46 px off its glow). Position only: the time and the other bodies are unchanged.
    for o in body_objs:
        if o.kind == "planet" and o.placed != "photo" and o.x is not None and o.mag is not None \
                and o.mag <= BRIGHT_BODY_MAG and (checks.get(o.name) or {}).get("found"):
            others = [(b.x, b.y) for b in body_objs if b is not o and b.x is not None]
            moon = next(((b.x, b.y) for b in body_objs if b.kind == "moon" and b.x is not None), None)
            hit = _planet_glow(sol, o.x, o.y, psf, others, moon)
            if hit is not None and not any(b.placed == "photo" and (b.x, b.y) == hit for b in body_objs):
                o.x, o.y, o.placed = hit[0], hit[1], "photo"
    for o in body_objs:
        if o.kind == "planet" and o.x is not None and (o.placed == "photo" or (checks.get(o.name) or {}).get("found")):
            o.radius_px = max(o.radius_px, _disc_radius(sol, o.x, o.y, psf))
    # B-G4: the photo shows the planet. A bright planet placed on its own glow (the lock-on above: far brighter and
    # larger than the stars, on no catalog star), or whose spot at the photo's own time is on a source that is not a
    # star within the fit error, has been seen there: it is shown (visibility 100 x margin) and its name no longer
    # rests on the unconfirmed clock, so it is not held, as for a clock fit that placed it (0.8.1).
    for o in body_objs:
        if o.kind != "planet" or o.mag is None or o.mag > BRIGHT_BODY_MAG or o.x is None:
            continue
        ch = checks.get(o.name) or {}
        if "pred_x" not in ch:
            continue
        if o.placed == "photo" or ch.get("seen"):
            o.confidence = max(o.confidence, C.combine(1.0, C.horizon_margin(o.alt_min)))
            if not sky_wrong:
                o.held = None
    objs.extend(body_objs)

    # ---- constellations
    lines = data.constellation_lines()
    for abbr, segs in lines.items():
        figure_hips = sorted({h for s in segs for h in s if h in hip_index})
        if len(figure_hips) < 2:
            continue
        ii = np.array([hip_index[h] for h in figure_hips])
        x, y = project(sol, cra[ii], cdec[ii])
        inf = in_frame(sol, x, y)
        if trust_horizon:
            amin, amax = alt_window(cra[ii], cdec[ii])
            inf &= (amax >= 0) | np.array([h in matched for h in figure_hips])
        if inf.sum() < 2:
            continue
        pos = {h: (x[n], y[n]) for n, h in enumerate(figure_hips)}
        n_matched = sum(1 for n, h in enumerate(figure_hips) if inf[n] and _star_seen(sol, h, matched, x[n], y[n], bx, by, brad))
        conf = C.constellation_confidence(n_matched, len(figure_hips), int(inf.sum()))
        figure = []
        figure_sky = []
        for a, b in segs:
            if a in pos and b in pos:
                ia, ib = hip_index[a], hip_index[b]
                figure_sky.append((float(cra[ia]), float(cdec[ia]), float(cra[ib]), float(cdec[ib])))
                if np.isfinite(pos[a]).all() and np.isfinite(pos[b]).all():
                    figure.append((*pos[a], *pos[b]))
        objs.append(Obj(data.CONSTELLATION_NAMES.get(abbr, abbr), "constellation", conf, None, None, figure=figure,
                        level=TP.LEVEL_CONSTELLATION, figure_sky=figure_sky))

    # ---- asterisms (named star groups): >= 80% of the member stars in frame and matched
    for aname, ahips in TP.ASTERISMS.items():
        members = [h for h in ahips if h in hip_index]
        if len(members) < 2:
            continue
        ii = np.array([hip_index[h] for h in members])
        x, y = project(sol, cra[ii], cdec[ii])
        inf = in_frame(sol, x, y)
        amin = None
        fit = np.array([h in matched for h in members])
        if trust_horizon:
            amin, amax = alt_window(cra[ii], cdec[ii])
            inf &= (amax >= 0) | fit
        seen = [bool(inf[n]) and _star_seen(sol, h, matched, x[n], y[n], bx, by, brad) for n, h in enumerate(members)]
        frac = sum(seen) / len(ahips)
        if frac < TP.ASTERISM_MIN_FRACTION:
            continue
        unfit = None if amin is None or fit.all() else amin[~fit]   # the margin judges only members the fit missed
        m = C.horizon_margin(None if unfit is None else float(np.min(unfit)))
        conf = C.combine(frac, m)
        vis = [n for n in range(len(members)) if inf[n]]
        order = list(range(len(members))) + ([0] if aname in TP.ASTERISM_CLOSED else [])
        figure = [(float(x[a]), float(y[a]), float(x[b]), float(y[b])) for a, b in zip(order, order[1:])
                  if inf[a] and inf[b]]
        rr = np.radians(cra[ii])
        figure_sky = [(float(cra[ii[a]]), float(cdec[ii[a]]), float(cra[ii[b]]), float(cdec[ii[b]]))
                      for a, b in zip(order, order[1:])]
        objs.append(Obj(aname, "asterism", conf, float(np.mean(x[vis])), float(np.mean(y[vis])), figure=figure,
                        figure_sky=figure_sky,
                        level=TP.LEVEL_ASTERISM, mag=float(np.min(cat.vmag[ii])), hips=tuple(members),
                        alt_min=None if amin is None else float(np.min(amin)),
                        ra=float(np.degrees(np.arctan2(np.mean(np.sin(rr)), np.mean(np.cos(rr)))) % 360),
                        dec=float(np.mean(cdec[ii]))))

    # B-G7: a named star whose own disc the photo shows is drawn on it
    _star_discs(sol, objs, star_terms, cra, cdec, cat, bx, by, brad)

    # a solve without an A/B/C grade is no plate: it names nothing (plate rule, not a factor in each number)
    if sol.grade not in C.PLATE_GRADES:
        for o in objs:
            o.confidence = 0

    _hierarchy(objs, cra, cdec, hip_index, policy or TP.TagPolicy(), min_confidence)

    # ---- time check
    time_flag = None
    if best_fit is not None and abs((best_fit - t_true).total_seconds()) > tol_min * 60:
        time_flag = "best_fit_outside_tolerance"
    objs.sort(key=lambda o: (-o.confidence, o.name))
    return Identification(objs, best_fit, time_flag, checks, sky, planet_fit)


def _hierarchy(objs: list[Obj], cra, cdec, hip_index, policy: TP.TagPolicy, min_confidence: int) -> None:
    """Tag style, parent constellation, group membership and the taggable flag (in place)."""
    for o in objs:
        o.style = policy.tag_style
    need = [o for o in objs if o.level != TP.LEVEL_CONSTELLATION and o.ra is not None]
    if need:
        abbrs = TP.constellation_of(np.array([o.ra for o in need]), np.array([o.dec for o in need]))
        for o, a in zip(need, abbrs):
            o.parent = TP.constellation_tag(a, policy.tag_style) if a else None
            if o.level == TP.LEVEL_ASTERISM and len(o.hips) > 1:
                # an asterism spanning several constellations has no single parent
                ii = [hip_index[h] for h in o.hips]
                ab = set(TP.constellation_of(cra[ii], cdec[ii]))
                o.parent = TP.constellation_tag(ab.pop(), policy.tag_style) if len(ab) == 1 else None
    # membership: stars inside a cluster's radius (and fainter than it), asterism member stars
    clusters = sorted((o for o in objs if o.level == TP.LEVEL_CATALOG and o.kind == "cluster"
                       and o.radius_px > 0 and o.x is not None), key=lambda c: c.radius_px)
    asterisms = sorted((o for o in objs if o.level == TP.LEVEL_ASTERISM), key=lambda a: -a.confidence)
    for s in objs:
        if s.level != TP.LEVEL_STAR or s.x is None:
            continue
        groups = [c.tag for c in clusters if math.hypot(s.x - c.x, s.y - c.y) <= c.radius_px
                  and (s.mag is None or c.mag is None or s.mag > c.mag)]
        groups += [a.tag for a in asterisms if s.hips and s.hips[0] in a.hips]
        s.groups = groups
    TP.apply_policy(objs, policy, min_confidence)


def _star_seen(sol: Solution, hip: int, matched: set[int], x: float, y: float, bx, by, brad=None) -> bool:
    """A figure star counts as matched if the fit used it, or (bright, saturated stars the fit may skip)
    a bright source sits within a few fit-errors of it. ``brad`` (each bright source's blob radius): the
    distance may also reach the source's own radius, since a clipped bright star's blob, or its glow merged with
    a nebula, has its centroid off the star (B-G3: Aldebaran 19 px, Antares 29 px off their blobs' centroids)."""
    if hip in matched:
        return True
    if len(bx) == 0:
        return False
    r = max(3 * sol.local_error(x, y), 2 * sol.psf_px)
    dist = np.hypot(bx - x, by - y)
    if brad is not None and len(brad) == len(dist):
        return bool(np.any(dist <= r + np.asarray(brad)))
    return bool(np.min(dist) <= r)


def _star_blob(sol: Solution, x: float, y: float, bx, by, brad) -> float | None:
    """Radius of the largest bright source whose blob covers a star's spot (within its own radius plus
    max(3 fit errors, 2 PSF)), or None (B-G6)."""
    if len(bx) == 0 or brad is None or len(brad) != len(bx):
        return None
    r = max(3 * sol.local_error(x, y), 2 * sol.psf_px)
    hit = np.hypot(np.asarray(bx) - x, np.asarray(by) - y) <= r + np.asarray(brad)
    return float(np.max(np.asarray(brad)[hit])) if hit.any() else None


STAR_DISC_OFF = 0.5       # B-G7: a star's own blob has its centroid within this share of its radius of the star,
STAR_DISC_PAIR_MAG = 1.0  # ... no other catalogue star to STAR_DISC_CAT_MAG on it less than this many mag fainter,
STAR_DISC_CAT_MAG = 6.5   # ... (a close pair or a cluster core share one blob), no Sun, Moon or planet on it,
STAR_DISC_MAX = 0.04      # ... and a radius of at most this share of the frame width (wider: nebula or Milky Way)
STAR_DISC_RING = 1.5      # the ring drawn round it: this many times the disc's radius (the glow outside the core)


def bright_discs(sol: Solution, n: int = 150) -> np.ndarray:
    """Visible disc radius (px, full resolution) of each of the ``n`` brightest sources: a uniform disc at the
    source's peak (above the background) that holds its flux, sqrt(flux / (pi x peak)). Unlike ``bright_radii``
    (the 5-sigma pixel count) it does not grow with the faint halo: Aldebaran on a clipped frame 50 px (the
    half-light ring; blob 68 px), a small trailed star on a dark, long-PSF frame 7 px (blob 30 px)."""
    d = sol.det
    o = bright_order(sol, n)
    if not len(o):
        return np.zeros(0)
    above = np.maximum(np.asarray(d.peak, float)[o] - float(getattr(d, "background", 0.0) or 0.0), 1.0)
    scale = float(getattr(d, "scale", 1.0) or 1.0)   # flux and peak are per work-image pixel
    return scale * np.sqrt(np.maximum(np.asarray(d.flux, float)[o], 0.0) / (math.pi * above))


def _own_blob(sol: Solution, x: float, y: float, vmag: float | None, bx, by, brad, others) -> int | None:
    """Index of the bright source whose blob is this star's own disc, or None (B-G7).

    The nearest of the bright sources whose blob reaches the star's spot (the B-G6 reach: max(3 fit errors, 2 PSF)
    plus the blob radius ``brad``), kept only when it is the star's disc and not a shared or extended glow: its
    centroid within STAR_DISC_OFF of its radius of the spot (a clipped star's centroid sits off the projection by
    the local fit error, Aldebaran 0.28; a star merged with a nebula or a faint patch is further off: Antares 0.83,
    a trailed star on a halo 0.59), radius at most STAR_DISC_MAX of the frame width, and no entry of ``others``
    (rows x, y, V of the other catalogue stars to STAR_DISC_CAT_MAG, and the Sun, Moon and planets as V = -inf)
    within its radius of the centroid brighter than ``vmag`` + STAR_DISC_PAIR_MAG."""
    bx, by, brad = np.asarray(bx, float), np.asarray(by, float), np.asarray(brad, float)
    if len(bx) == 0 or len(brad) != len(bx):
        return None
    reach = max(3 * sol.local_error(x, y), 2 * sol.psf_px)
    dist = np.hypot(bx - x, by - y)
    hit = np.nonzero(dist <= reach + brad)[0]
    if not len(hit):
        return None
    j = int(hit[np.argmin(dist[hit])])
    cx, cy, r = float(bx[j]), float(by[j]), float(brad[j])
    if dist[j] > STAR_DISC_OFF * r or r > STAR_DISC_MAX * sol.width:
        return None
    o = np.asarray(others, float).reshape(-1, 3)
    if len(o):
        near = np.hypot(o[:, 0] - cx, o[:, 1] - cy) <= r
        if np.any(o[near, 2] < (99.0 if vmag is None else vmag) + STAR_DISC_PAIR_MAG):
            return None
    return j


def _star_ring(sol: Solution, disc_r: float) -> float:
    """Marker radius for a star drawn on its own disc: STAR_DISC_RING x the visible disc (``bright_discs``), at
    most STAR_DISC_MAX of the frame width. The payload keeps its 10 px floor for stars."""
    return float(min(STAR_DISC_RING * disc_r, STAR_DISC_MAX * sol.width))


def _star_discs(sol: Solution, objs: list[Obj], stars: dict, cra, cdec, cat, bx, by, brad) -> None:
    """B-G7, in place: a named star whose own disc the photo shows (``_own_blob``) is drawn on that disc (x, y =
    the blob's centroid) with a ring that encloses it (``radius_px`` = ``_star_ring``). Placement only: its
    confidence is its visibility, already set (the grade-B lift for a confirmed figure went with the grade factor,
    2026-12-18). ``stars``: id(Obj) -> hip."""
    if not stars or len(bx) == 0:
        return
    disc = bright_discs(sol, len(bx))
    sel = np.nonzero(np.asarray(cat.vmag) <= STAR_DISC_CAT_MAG)[0]
    sx, sy = project(sol, cra[sel], cdec[sel])
    ok = in_frame(sol, sx, sy, STAR_DISC_MAX * sol.width)
    sel, sx, sy = sel[ok], sx[ok], sy[ok]
    shp = np.asarray(cat.hip)[sel]
    sv = np.asarray(cat.vmag, float)[sel]
    bodies = np.array([(o.x, o.y, -np.inf) for o in objs
                       if o.level == TP.LEVEL_BODY and o.x is not None and o.y is not None], float).reshape(-1, 3)
    for o in objs:
        hip = stars.get(id(o))
        if hip is None:
            continue
        mine = shp == hip
        others = np.r_[np.c_[sx[~mine], sy[~mine], sv[~mine]].reshape(-1, 3), bodies]
        j = _own_blob(sol, o.x, o.y, o.mag, bx, by, brad, others)
        if j is None:
            continue
        o.x, o.y = float(bx[j]), float(by[j])
        o.radius_px = _star_ring(sol, float(disc[j]))


DSO_RESOLVED_PSF = 3.0  # a deep-sky object counts as "seen" only when its radius is this many PSFs or more,
DSO_EXT_VS_STARS = 3.0  # ... a detection at its centre has this many times the matched stars' median pixels,
DSO_EXT_AREA = 0.02  # ... and covers at least this share of the object's catalogued disc (B-E5),
DSO_MAX_AREA = 1.0  # ... but no more than its whole disc (a merged Milky Way blob is bigger than the object),
DSO_CENTRED = 0.2  # ... its centroid within this share of the object's radius of the catalogue centre,
DSO_STAR_MAG = 8.0  # ... and no matched star or Hipparcos star to this V on or next to it (a halo or glare)
DSO_SEEN_MAX_FOV = 10.0  # only on narrow fields (deg) or where the zero-point limit was used (review 2026-12-14)
ZP_LIMIT = "zero point of the matched stars"


def _dso_seen(sol: Solution, x: float, y: float, r_px: float, err: float, psf: float) -> bool:
    """True when a resolved deep-sky object on a narrow field sits on a compact, centred extended detection
    that is not a star's halo: a galaxy or nebula the photo plainly shows (as a matched star counts as seen).

    Only on narrow fields (at most DSO_SEEN_MAX_FOV, or the zero-point limit was used): on wide frames star
    clouds, halos and glare make blobs everywhere. The detection must lie within max(3 x fit error, 2 PSF,
    DSO_CENTRED x radius) of the catalogue centre, cover DSO_EXT_AREA to DSO_MAX_AREA of the disc and
    DSO_EXT_VS_STARS times a matched star's pixels, and have no matched star or Hipparcos star to DSO_STAR_MAG
    within its own radius + 2 PSF. No detection there gives False, so nothing is invented."""
    d = sol.det
    if d is None or len(d) == 0 or r_px < DSO_RESOLVED_PSF * psf or len(sol.match_xy) == 0:
        return False
    fov = sol.fov_deg()
    if sol.lim_method != ZP_LIMIT and (fov is None or max(fov) > DSO_SEEN_MAX_FOV):
        return False
    from scipy.spatial import cKDTree

    tree = cKDTree(np.c_[d.x, d.y])
    _, mi = tree.query(sol.match_xy)
    star_npix = float(np.median(d.npix[mi]))
    reach = max(3.0 * err, 2.0 * psf, DSO_CENTRED * r_px)
    stars = set(int(j) for j in np.atleast_1d(mi))
    near = [j for j in tree.query_ball_point([x, y], reach) if j not in stars]
    if not near:
        return False
    disc = math.pi * r_px ** 2
    need = max(DSO_EXT_VS_STARS * star_npix, DSO_EXT_AREA * disc)
    ok = [j for j in near if need <= d.npix[j] <= DSO_MAX_AREA * disc]
    if not ok:
        return False
    _, cx, cy = solve_catalog_in_view(sol, DSO_STAR_MAG)
    bright = np.r_[np.asarray(sol.match_xy, float).reshape(-1, 2), np.c_[cx, cy].reshape(-1, 2)]
    for j in ok:
        rb = math.sqrt(float(d.npix[j]) / math.pi) + 2.0 * psf
        if not len(bright) or np.hypot(bright[:, 0] - d.x[j], bright[:, 1] - d.y[j]).min() > rb:
            return True
    return False


GLOW_Z = 5.0  # a bright extended object is seen when the photo's star-free light at it stands this many sigma
#   above the annulus around it (glow.Glow.excess), on any field (B-G2: M42, M8, M31 on 24-50 mm frames)
GLOW_TYPES = {"G", "GPair", "GTrpl", "GGroup", "PN", "HII", "EmN", "Neb", "RfN", "SNR", "Cl+N"}  # diffuse light
GLOW_CLUSTER_MAG = 2.5  # ... a plain star cluster only this bright (Pleiades): fainter ones show as their stars
GLOW_MAG = 6.0  # ... and only objects this bright in the catalogue (V, or B - 0.7 when brighter), so a glow
#   never names a faint galaxy sitting on a brighter nebula or star cloud
GLOW_SEARCH = 0.75  # the glow may peak this share of the radius from the catalogue centre (M20's centre is beside
#   its bright part) ...
GLOW_HALO_MAG = 6.0  # ... but not on the halo of a catalogue star to this V: GLOW_HALO_PSF x PSF x 10^(0.2 (V0 - V))
GLOW_HALO_PSF = 3.0
EMISSION_TYPES = {"HII", "EmN", "Neb", "Cl+N", "SNR"}  # hydrogen-alpha: the red-minus-green excess counts too


def _glow_seen(sol: Solution, o, x: float, y: float, r_px: float, err: float, psf: float) -> bool:
    """True when a resolved, catalogue-bright, diffuse deep-sky object stands out of the star-free photo
    (``sol.glow``, built by the pipeline): its brightness (or, for emission nebulae, its red-minus-green) at its
    centre, or at the brightest star-free spot within GLOW_SEARCH of its radius that is not a bright star's halo,
    is at least GLOW_Z sigma above the annulus around it. Plain star clusters fainter than GLOW_CLUSTER_MAG are left
    to their stars (a rich cluster's unresolved light is not a nebula)."""
    g = getattr(sol, "glow", None)
    if g is None or r_px < DSO_RESOLVED_PSF * psf:
        return False
    typ = getattr(o, "typ", "") or ""
    if not (typ in GLOW_TYPES or (o.kind == "cluster" and o.vmag <= GLOW_CLUSTER_MAG)):
        return False
    bmag = getattr(o, "bmag", None)
    if min(o.vmag, bmag - 0.7 if bmag is not None else o.vmag) > GLOW_MAG:
        return False
    if (g.excess(x, y, r_px) or -1.0) >= GLOW_Z:
        return True
    if typ in EMISSION_TYPES and (g.excess(x, y, r_px, red=True) or -1.0) >= GLOW_Z:
        return True
    at = g.peak(x, y, r_px, max(3.0 * err, GLOW_SEARCH * r_px))
    if at is None:
        return False
    idx, cx, cy = solve_catalog_in_view(sol, GLOW_HALO_MAG)
    if len(idx):
        vm = data.hipparcos().vmag[idx]
        halo = GLOW_HALO_PSF * psf * 10 ** (0.2 * (GLOW_HALO_MAG - vm))
        if (np.hypot(cx - at[0], cy - at[1]) <= halo).any():
            return False
    return (g.excess(x, y, r_px, at=at) or -1.0) >= GLOW_Z


def _dso_sane(sol: Solution, psf: float) -> bool:
    """B-G9: the frame may lift a deep-sky object only when the solve has a grade, a fit error under one PSF and
    the star-free image was measured."""
    return (sol.grade in C.PLATE_GRADES and sol.rms_px is not None and sol.rms_px <= psf
            and getattr(sol, "glow", None) is not None)


def _catalog_angle(sol: Solution, o) -> float | None:
    """The catalogue position angle (north through east) of ``o`` as a long-axis angle in the image (deg from +x
    towards +y, 0-180): the direction to a point 0.05 deg along it."""
    if o.pa_deg is None:
        return None
    pa, s = math.radians(o.pa_deg), 0.05
    ra2 = o.ra + s * math.sin(pa) / max(math.cos(math.radians(o.dec)), 1e-6)
    x, y = project(sol, np.array([o.ra, ra2]), np.array([o.dec, o.dec + s * math.cos(pa)]))
    return math.degrees(math.atan2(float(y[1] - y[0]), float(x[1] - x[0]))) % 180.0


def _dso_confirm(sol: Solution, seen: list[tuple], psf: float) -> None:
    """B-G9, in place: each seen deep-sky object (``seen``: (Obj, DSO, fit error)) whose glow footprint matches its
    catalogue place and size (``confidence.dso_footprint_ok``) gets ``confirmed`` = why (``confidence.dso_confirmed``):
    "pair" when a second such object sits at the catalogue offset from it (``dso_pair_ok``), "shape" when it is big
    and of the catalogue shape (``dso_shape_ok``), else "seen". Evidence only since 2026-12-18 (a seen object is
    already at visibility 100 x margin). Nothing on a frame that fails ``_dso_sane``."""
    if not seen or not _dso_sane(sol, psf):
        return
    g = sol.glow
    short = min(sol.width, sol.height)
    ok = []  # (Obj, DSO, Footprint)
    for ob, o, err in seen:
        r = ob.radius_px
        fp = g.footprint(ob.x, ob.y, r, C.DSO_FOOT_Z)
        if fp is None:
            continue
        reach = max(3.0 * err, 2.0 * psf, DSO_CENTRED * r)
        if C.dso_footprint_ok(math.hypot(fp.x - ob.x, fp.y - ob.y), reach, fp.a, r, fp.peak_z, fp.clipped):
            ok.append((ob, o, fp))
    for ob, o, fp in ok:
        pair = any(C.dso_pair_ok((f2.x - fp.x, f2.y - fp.y), (o2.x - ob.x, o2.y - ob.y), psf)
                   for o2, _d, f2 in ok if o2 is not ob)
        big = 2.0 * ob.radius_px >= C.DSO_BIG_SHARE * short
        ratio = None if not o.minor_arcmin or not o.size_arcmin else o.minor_arcmin / o.size_arcmin
        shape = big and C.dso_shape_ok(fp.a, fp.b, fp.angle_deg, ratio, _catalog_angle(sol, o))
        ob.confirmed = C.dso_confirmed(True, pair, shape)


def _any_detection(sol: Solution, x: float, y: float, reach: float) -> bool:
    """True when any detected source sits within ``reach`` px of (x, y) (a bright body that is not shown on its own
    source may still be there, merged or faint: visibility 0.5 x detectability, not 0)."""
    dx, dy = np.asarray(sol.det.x, float), np.asarray(sol.det.y, float)
    return bool(len(dx)) and float(np.hypot(dx - x, dy - y).min()) <= reach


def _on_planet_source(sol: Solution, px: float, py: float, sx: float, sy: float, psf: float) -> bool:
    """True when the source at (sx, sy) is within the fit error of a planet's predicted spot (px, py) (3 local fit
    errors or 2 star widths) and is not a matched star or a catalog star to PLANET_STAR_MAG (B-G4)."""
    reach = max(3.0 * sol.local_error(px, py), 2.0 * psf)
    if math.hypot(sx - px, sy - py) > reach:
        return False
    star_r = max(3.0 * sol.local_error(sx, sy), 2.0 * psf, 3.0)
    if len(sol.match_xy) and np.hypot(sol.match_xy[:, 0] - sx, sol.match_xy[:, 1] - sy).min() <= star_r:
        return False
    _, cx, cy = solve_catalog_in_view(sol, PLANET_STAR_MAG)
    return not (len(cx) and np.hypot(cx - sx, cy - sy).min() <= star_r)


PLANET_FIT_RADIUS_DEG = 0.25  # a source this close to the predicted planet may be the planet
PLANET_FIT_SPAN_H = 14.0  # search +-14 h (a camera on another zone's time, or AM/PM)
PLANET_FIT_STEP_MIN = 5.0
PLANET_CLEAR_RATIO = 5.0  # a clear fit: the source is this many times the flux of the frame's bright stars
PLANET_STARS_N = 20  # ... measured as the median of the 20 brightest other sources
PLANET_RIVAL_RATIO = 0.25  # ... and no other source in the search radius has this share of its flux
PLANET_TRACK_ERRS = 4.0  # ... and the +-14 h track is at least this many fit errors long (slow planets: coarse)
PLANET_MAG_BRIGHTER, PLANET_MAG_FAINTER = 1.5, 5.0  # ... and the source's magnitude (from the matched stars'
#   flux-magnitude zero point) is at most this much brighter / fainter than the planet. Bright planets clip in
#   8 bits: a V -2.6 Jupiter disc measured V 1.7 (4.3 fainter) on a JPEG. Stars to V 8 are excluded by position,
#   so the faint side only has to reject uncatalogued sources: planet moons (~8 fainter), hot pixels, galaxies.
PLANET_MOON_DEG = 0.5  # sources this close to the Moon's predicted spot are never a planet; a Moon whose track
#   comes within the search radius + this of the source makes the fit ambiguous
PLANET_STAR_MAG = 8.0  # sources on a catalog star this bright (matched or not) are never a planet
PLANET_MIN_ZP_STARS = 3  # matched stars needed for the zero point; fewer: never clear


def solve_catalog_in_view(sol: Solution, mag_max: float):
    """Hipparcos stars to ``mag_max`` inside the solved frame: (index, x, y)."""
    from .solve import _catalog_in_view

    return _catalog_in_view(sol.wcs, sol.width, sol.height, mag_max, 2026.0)


def _zero_point(sol: Solution) -> float | None:
    """Median V + 2.5 log10(flux) over the matched catalog stars (their detections' flux), or None."""
    from .solve import zero_point

    zp = zero_point(sol.det, sol.match_xy, sol.match_hip)
    return None if zp is None else zp[0]


def planet_best_fit(sol: Solution, name: str, key: str, px: float, py: float, t: datetime, site: Site | None,
                    bx, by, bflux=None, radius_deg: float = PLANET_FIT_RADIUS_DEG, span_h: float = PLANET_FIT_SPAN_H,
                    step_min: float = PLANET_FIT_STEP_MIN, planet_mag: float | None = None) -> PlanetFit | None:
    """Time at which planet ``key`` lands on the brightest source within ``radius_deg`` of its predicted
    spot (``px``, ``py`` at time ``t``), like ``moon_best_fit_time`` for the Moon.

    Sources on catalog stars (matched, or Hipparcos to V 8 at the solved position) and next to the Moon's
    predicted spot are skipped. The planet's track over +-``span_h`` must pass through the source (within 3x
    the fit error), and the best time must not sit at the window's edge; otherwise None.

    ``clear`` (safe to place the planet on the source) needs all of: no rival source in the radius, far
    brighter than the frame's bright stars, a magnitude consistent with the planet's against the matched
    stars' zero point, a track at least PLANET_TRACK_ERRS fit errors long, and no Moon near the track."""
    if t is None or len(bx) == 0:
        return None
    bx, by = np.asarray(bx, float), np.asarray(by, float)
    sc = local_scale_deg(sol, px, py)
    ok = np.hypot(bx - px, by - py) <= radius_deg / sc
    star_r = max(3.0 * sol.local_error(px, py), 2.0 * sol.psf_px, 3.0)
    from scipy.spatial import cKDTree

    if len(sol.match_xy):
        ok &= cKDTree(sol.match_xy).query(np.c_[bx, by])[0] > max(2.0 * sol.psf_px, 3.0)
    _, sxy_x, sxy_y = solve_catalog_in_view(sol, PLANET_STAR_MAG)
    if len(sxy_x):
        ok &= cKDTree(np.c_[sxy_x, sxy_y]).query(np.c_[bx, by])[0] > star_r
    n = int(2 * span_h * 60 / step_min) + 1
    grid = [t + timedelta(minutes=-span_h * 60 + i * step_min) for i in range(n)]
    mra, mdec, _ = body_positions("moon", grid, site)
    mx, my = project(sol, mra, mdec)
    mid_g = n // 2
    if np.isfinite(mx[mid_g]) and np.isfinite(my[mid_g]):
        ok &= np.hypot(bx - mx[mid_g], by - my[mid_g]) > PLANET_MOON_DEG / sc
    if not ok.any():
        return None
    j = int(np.argmax(ok))  # bright_sources lists the brightest first
    sx, sy = float(bx[j]), float(by[j])
    clear, guard = False, "no source fluxes"
    if bflux is not None and len(bflux) > 1:
        bflux = np.asarray(bflux, float)
        others = np.delete(bflux, j)
        rivals = np.delete(ok, j) & (others >= PLANET_RIVAL_RATIO * bflux[j])
        stars = float(np.median(np.sort(others)[::-1][:PLANET_STARS_N]))
        clear, guard = True, None
        if rivals.any():
            clear, guard = False, "a rival source in the radius"
        elif bflux[j] < PLANET_CLEAR_RATIO * max(stars, 1e-9):
            clear, guard = False, "not much brighter than the frame's stars"
        zp = _zero_point(sol)
        if clear and planet_mag is not None and zp is not None and bflux[j] > 0:
            est = zp - 2.5 * math.log10(bflux[j])
            if not planet_mag - PLANET_MAG_BRIGHTER <= est <= planet_mag + PLANET_MAG_FAINTER:
                clear, guard = False, f"brightness V {est:.1f} does not match the planet's {planet_mag:.1f}"
        elif clear and planet_mag is not None:
            clear, guard = False, "no zero point to check the brightness"  # brightness cannot be checked
    moon_d = np.hypot(mx - sx, my - sy)
    if np.isfinite(moon_d).any() and np.nanmin(moon_d) <= (radius_deg + PLANET_MOON_DEG) / sc:
        if clear:
            guard = "the Moon is near the track"
        clear = False
    ra, dec, _ = body_positions(key, grid, site)
    gx, gy = project(sol, ra, dec)
    d = np.hypot(gx - sx, gy - sy)
    if not np.isfinite(d).any():
        return None
    k = int(np.nanargmin(d))
    if k in (0, n - 1):
        return None
    rate = float(np.hypot(gx[-1] - gx[0], gy[-1] - gy[0])) / (2 * span_h)
    err = max(sol.local_error(sx, sy), 1.0)
    if rate <= 0 or d[k] > max(3.0 * err, 2.0 * sol.psf_px):
        return None
    if 2 * span_h * rate < PLANET_TRACK_ERRS * err:
        if clear:
            guard = "the planet moves too little to pin the time"
        clear = False  # a slow planet: any source within a few fit errors would fit as well
    # sub-step refinement: parabola through the three distances around the minimum
    d0, d1, d2 = float(d[k - 1]), float(d[k]), float(d[k + 1])
    den = d0 - 2 * d1 + d2
    frac = 0.5 * (d0 - d2) / den if den > 0 else 0.0
    best = grid[k] + timedelta(minutes=max(-1.0, min(1.0, frac)) * step_min)
    return PlanetFit(name, best, round((best - t).total_seconds() / 60, 1), round(60 * err / rate, 1),
                     round(rate, 2), sx, sy, clear, pred_x=float(px), pred_y=float(py), guard=guard)


def moon_best_fit_time(sol: Solution, sx: float, sy: float, t: datetime, site: Site | None,
                       span_h: float = 3.0, step_min: float = 1.0) -> datetime | None:
    """Time at which the ephemeris Moon best matches the detected Moon (it moves ~0.5 deg/h on the stars)."""
    sky = sol.wcs.pixel_to_world(sx, sy)
    n = int(2 * span_h * 60 / step_min) + 1
    grid = [t + timedelta(minutes=-span_h * 60 + i * step_min) for i in range(n)]
    ra, dec, _ = body_positions("moon", grid, site)
    r1, d1 = math.radians(sky.ra.deg), math.radians(sky.dec.deg)
    cosang = np.sin(np.radians(dec)) * math.sin(d1) + np.cos(np.radians(dec)) * math.cos(d1) * np.cos(np.radians(ra) - r1)
    k = int(np.argmax(cosang))
    if math.degrees(math.acos(min(1.0, cosang[k]))) > 1.0 or k in (0, n - 1):
        return None
    return grid[k]
