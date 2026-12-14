"""B-E5: galaxies on narrow (telephoto) fields scored 0 although the photo plainly shows them.

Causes: the limiting magnitude needs 20 catalog stars and stayed unset on narrow fields (so V 6 was assumed),
and a deep-sky object never counted as "seen" from a detection. Synthetic: a 1.5 deg frame on M81/M82 at
grade C with a handful of matched catalog stars; the galaxies are extended detections, or absent.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

import numpy as np
from astropy.wcs import WCS

from astro_id import data
from astro_id import identify as I
from astro_id import solve
from astro_id.solve import Solution
from astro_id.stars import Detections

W = H = 2600
ZP = 21.0
T_PHOTO = datetime(2025, 5, 27, 7, 0, tzinfo=timezone.utc)


def _wcs():
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [148.95, 69.4]
    w.wcs.crpix = [(W + 1) / 2, (H + 1) / 2]
    s = 1.5 / H
    w.wcs.cd = np.array([[-s, 0.0], [0.0, s]])
    w.pixel_shape = (W, H)
    return w


def _dso(name: str):
    return next(o for o in data.deep_sky() if o.name.startswith(name))


def _frame(galaxies: bool = True, blob_on_star: bool = False):
    """7 matched catalog stars (V 9-11, fluxes on one zero point, ~2000 px each), 400 faint field
    detections, and (``galaxies``) an extended detection on M81 and on M82."""
    w = _wcs()
    rng = np.random.default_rng(3)
    cat = data.hipparcos()
    pick = np.nonzero((cat.vmag > 9.0) & (cat.vmag < 11.0))[0][:7]
    star_xy = rng.uniform(200, W - 200, (7, 2))
    field_xy = rng.uniform(20, W - 20, (400, 2))
    xy = [star_xy, field_xy]
    flux = [10 ** (-0.4 * (cat.vmag[pick] - ZP)), rng.uniform(5, 80, 400)]
    npix = [np.full(7, 2000.0), rng.uniform(4, 40, 400)]
    if galaxies:
        for name, big in (("M81", 38000.0), ("M82", 18000.0)):
            o = _dso(name)
            gx, gy = (float(v) for v in w.wcs_world2pix(o.ra, o.dec, 0))
            xy.append([[gx + 20, gy - 15]])
            flux.append([6.0e5])
            npix.append([big])
    if blob_on_star:  # a big detection, but it is a matched star's
        o = _dso("M82")
        gx, gy = (float(v) for v in w.wcs_world2pix(o.ra, o.dec, 0))
        star_xy[0] = [gx, gy]
        npix[0][0] = 30000.0
    xy = np.concatenate(xy)
    flux = np.concatenate(flux).astype(float)
    npix = np.concatenate(npix).astype(float)
    det = Detections(xy[:, 0], xy[:, 1], flux, flux / 20, npix, 3.0, 20.0)
    sol = Solution(True, solver="astap", wcs=w, width=W, height=H, matched=7, rms_px=1.0, grade="C",
                   psf_px=6.0, det=det, match_xy=star_xy.copy(), match_resid=np.full(7, 1.0),
                   match_hip=cat.hip[pick], reduce=1)
    return sol, cat.vmag[pick]


def test_zero_point_limit_sits_between_the_faintest_matched_star_and_two_magnitudes_fainter():
    sol, v = _frame()
    lim = solve.limiting_mag_from_zero_point(sol.det, sol.match_xy, sol.match_hip)
    assert lim is not None and v.max() <= lim <= v.max() + solve.LIM_BEYOND_MATCHED
    assert abs(solve.zero_point(sol.det, sol.match_xy, sol.match_hip)[0] - ZP) < 1e-6
    # fewer than three matched stars: no estimate
    assert solve.limiting_mag_from_zero_point(sol.det, sol.match_xy[:2], sol.match_hip[:2]) is None


def _conf(ident, name):
    return next((o.confidence for o in ident.objects if o.name.startswith(name)), None)


def test_galaxies_on_extended_detections_are_seen_on_a_narrow_field():
    sol, _ = _frame()
    sol.lim_mag = solve.limiting_mag_from_zero_point(sol.det, sol.match_xy, sol.match_hip)
    ident = I.identify(sol, T_PHOTO,
                       15.0, None, "exif")
    assert _conf(ident, "M81") >= 65 and _conf(ident, "M82") >= 65


def test_no_detection_at_the_galaxy_means_it_is_not_invented():
    sol, _ = _frame(galaxies=False)
    sol.lim_mag = solve.limiting_mag_from_zero_point(sol.det, sol.match_xy, sol.match_hip)
    o81, o82 = _dso("M81"), _dso("M82")
    for o in (o81, o82):
        x, y = (float(v) for v in sol.wcs.wcs_world2pix(o.ra, o.dec, 0))
        r_px = (o.size_arcmin / 60 / 2) / (1.5 / H)
        assert not I._dso_seen(sol, x, y, r_px, 2.0, sol.psf_px)
    ident = I.identify(sol, T_PHOTO,
                       15.0, None, "exif")
    assert (_conf(ident, "M81") or 0) < 65 and (_conf(ident, "M82") or 0) < 65


def test_a_matched_star_is_never_taken_for_the_galaxy():
    sol, _ = _frame(galaxies=False, blob_on_star=True)
    o = _dso("M82")
    x, y = (float(v) for v in sol.wcs.wcs_world2pix(o.ra, o.dec, 0))
    r_px = (o.size_arcmin / 60 / 2) / (1.5 / H)
    assert not I._dso_seen(sol, x, y, r_px, 2.0, sol.psf_px)


def test_an_unresolved_object_is_never_seen_from_a_blob():
    """On a wide frame a small galaxy is a few pixels: a blob there is more likely a star or Milky Way."""
    sol, _ = _frame()
    o = _dso("M82")
    x, y = (float(v) for v in sol.wcs.wcs_world2pix(o.ra, o.dec, 0))
    assert not I._dso_seen(sol, x + 20, y - 15, 2.5 * sol.psf_px, 2.0, sol.psf_px)
    assert math.isfinite(x)


# ---------------------------------------------------------------- review 2026-12-14: guards on "seen"


def _m82(sol):
    """(x, y, r_px) of M82 and the index of its blob (the last detection of ``_frame``)."""
    o = _dso("M82")
    x, y = (float(v) for v in sol.wcs.wcs_world2pix(o.ra, o.dec, 0))
    return x, y, (o.size_arcmin / 60 / 2) / (1.5 / H), len(sol.det) - 1


def test_the_m82_blob_is_seen_on_the_narrow_frame():
    sol, _ = _frame()
    x, y, r, _ = _m82(sol)
    assert I._dso_seen(sol, x, y, r, 2.0, sol.psf_px)


def test_a_wide_frame_never_boosts_a_blob():
    sol, _ = _frame()
    x, y, r, _ = _m82(sol)
    sol.fov_deg = lambda: (30.0, 20.0)  # a wide field whose limit came from the catalog stars
    sol.lim_method = "catalog stars detected"
    assert not I._dso_seen(sol, x, y, r, 2.0, sol.psf_px)
    sol.lim_method = I.ZP_LIMIT  # the zero-point limit marks a frame the catalog cannot check: allowed
    assert I._dso_seen(sol, x, y, r, 2.0, sol.psf_px)


def test_a_milky_way_blob_bigger_than_the_object_is_not_the_object():
    sol, _ = _frame()
    x, y, r, j = _m82(sol)
    sol.det.npix[j] = 3.0 * math.pi * r ** 2  # a merged star cloud three times the galaxy's disc
    assert not I._dso_seen(sol, x, y, r, 2.0, sol.psf_px)


def test_a_bright_star_halo_is_not_the_object(monkeypatch):
    sol, _ = _frame()
    x, y, r, j = _m82(sol)
    bx, by = float(sol.det.x[j]), float(sol.det.y[j])
    monkeypatch.setattr(I, "solve_catalog_in_view", lambda s, m: (np.array([0]), np.array([bx + 30.0]),
                                                                  np.array([by])))  # a V <= 8 star in the blob
    assert not I._dso_seen(sol, x, y, r, 2.0, sol.psf_px)
    monkeypatch.undo()
    sol.match_xy = np.r_[sol.match_xy, [[bx - 40.0, by + 10.0]]]  # a matched star's glare
    assert not I._dso_seen(sol, x, y, r, 2.0, sol.psf_px)


def test_an_off_centre_blob_is_not_the_object():
    sol, _ = _frame()
    x, y, r, j = _m82(sol)
    sol.det.x[j] = x + 0.35 * r
    sol.det.y[j] = y
    assert not I._dso_seen(sol, x, y, r, 2.0, sol.psf_px)
