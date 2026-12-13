"""A planet pins the photo's clock (planet best-fit time), and EXIF OffsetTimeOriginal sets the zone.

Synthetic: a 1.5 deg telephoto WCS centred on Jupiter at a known time, a bright source where Jupiter really was,
and a photo clock 10 h off. A clear fit places Jupiter on the source and recomputes the moving bodies at the
fitted time; an ambiguous one (a rival bright source) only reports and warns.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from astropy.wcs import WCS
from PIL import Image

from astro_id import data
from astro_id import identify as I
from astro_id.imageio import read_exif
from astro_id.pipeline import planet_fit_warning
from astro_id.solve import Solution
from astro_id.stars import Detections
from astro_id.timeutil import true_time

W = H = 1500
T_REAL = datetime(2026, 3, 1, 4, 0, tzinfo=timezone.utc)  # when the photo was really taken
CLOCK_OFF = timedelta(hours=10)  # the photo's clock reads 10 h late


ZP = 20.0  # synthetic flux zero point: flux = 10 ** (-0.4 * (V - ZP))
JUPITER = "jupiter barycenter"


def _flux(v):
    return 10 ** (-0.4 * (np.asarray(v, float) - ZP))


def _frame(rival: bool = False, key: str = JUPITER, src_dmag: float = 2.0):
    """The planet's real spot holds a source ``src_dmag`` fainter than the planet (a clipped 8-bit disc
    measures fainter); 30 matched catalog stars carry fluxes on the same zero point."""
    ra, dec, _ = I.body_positions(key, [T_REAL], None)
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [float(ra[0]) + 0.1, float(dec[0]) - 0.05]
    w.wcs.crpix = [(W + 1) / 2, (H + 1) / 2]
    s = 1.5 / H
    w.wcs.cd = np.array([[-s, 0.0], [0.0, s]])
    w.pixel_shape = (W, H)
    jx, jy = (float(v) for v in w.wcs_world2pix(ra[0], dec[0], 0))
    rng = np.random.default_rng(0)
    stars = rng.uniform(60, W - 60, (80, 2))
    stars = stars[np.hypot(stars[:, 0] - jx, stars[:, 1] - jy) > 300]
    cat = data.hipparcos()
    pick = np.nonzero((cat.vmag > 6.0) & (cat.vmag < 9.0))[0][:30]
    star_v = np.r_[cat.vmag[pick], rng.uniform(10.0, 12.0, len(stars) - 30)]
    planet_v = I.body_magnitude(key, T_REAL, 0.0)
    xy = np.r_[[[jx, jy]], stars]
    flux = np.r_[_flux(planet_v + src_dmag), _flux(star_v)]
    if rival:  # a second bright source inside the 0.25 deg search radius
        xy = np.r_[xy, [[jx + 60, jy - 40]]]
        flux = np.r_[flux, 0.6 * flux[0]]
    det = Detections(xy[:, 0], xy[:, 1], flux, flux / 10, np.full(len(flux), 9.0), 5.0, 20.0)
    match_xy = stars[:30]
    sol = Solution(True, solver="astap", wcs=w, width=W, height=H, matched=30, rms_px=1.0, grade="B",
                   psf_px=3.0, det=det, match_xy=match_xy, match_resid=np.full(len(match_xy), 1.0),
                   match_hip=cat.hip[pick], reduce=1)
    return sol, (jx, jy)


def _jupiter(ident):
    return next(o for o in ident.objects if o.name == "Jupiter")


def test_clear_fit_places_the_planet_on_its_disc_and_moves_the_clock():
    sol, (jx, jy) = _frame()
    ident = I.identify(sol, T_REAL + CLOCK_OFF, 15.0, None, "exif")
    pf = ident.planet_fit
    assert pf is not None and pf.body == "Jupiter"
    assert pf.delta_min == pytest.approx(-600, abs=max(10, pf.uncertainty_min))
    assert pf.uncertainty_min < 120 and pf.outside and pf.clear and pf.applied
    j = _jupiter(ident)
    assert (j.x, j.y) == pytest.approx((jx, jy)) and j.placed == "photo"
    assert j.as_dict()["placed"] == "photo"
    # the moving bodies were recomputed at the fitted time: the prediction now sits on the disc
    assert ident.checks["Jupiter"]["pred_x"] == pytest.approx(jx, abs=3)
    assert ident.checks["Jupiter"]["pred_y"] == pytest.approx(jy, abs=3)


def test_ambiguous_fit_keeps_the_predicted_spot_and_only_warns():
    sol, (jx, jy) = _frame(rival=True)
    ident = I.identify(sol, T_REAL + CLOCK_OFF, 15.0, None, "exif")
    pf = ident.planet_fit
    assert pf is not None and pf.outside and not pf.clear and not pf.applied
    assert pf.delta_min == pytest.approx(-600, abs=max(10, pf.uncertainty_min))
    j = _jupiter(ident)
    assert j.placed is None and "placed" not in j.as_dict()
    ra, dec, _ = I.body_positions("jupiter barycenter", [T_REAL + CLOCK_OFF], None)
    px, py = I.project(sol, ra, dec)
    assert (j.x, j.y) == pytest.approx((float(px[0]), float(py[0])), abs=0.5)  # still at the clock's prediction
    assert np.hypot(j.x - jx, j.y - jy) > 5


def test_right_clock_gives_no_fit_outside_tolerance():
    sol, (jx, jy) = _frame()
    ident = I.identify(sol, T_REAL, 15.0, None, "exif")
    pf = ident.planet_fit
    assert pf is not None and not pf.outside and not pf.applied
    assert abs(pf.delta_min) <= max(15, pf.uncertainty_min)
    assert _jupiter(ident).placed is None


def test_confirmed_clock_is_never_overruled_only_warned():
    """Review: with a clock offset set (config), Facet's date or --time, a clear fit only warns."""
    sol, (jx, jy) = _frame()
    for source in ("config", "facet"):
        ident = I.identify(sol, T_REAL + CLOCK_OFF, 15.0, None, source)
        pf = ident.planet_fit
        assert pf.outside and pf.clear and not pf.applied
        assert _jupiter(ident).placed is None


def test_bright_unmatched_star_near_a_faint_planet_is_not_clear():
    """Review (a): a source far brighter than the planet (here a V ~0 source by faint Uranus) is not it."""
    sol, _ = _frame(key="uranus barycenter", src_dmag=-5.5)
    ident = I.identify(sol, T_REAL + CLOCK_OFF, 15.0, None, "exif")
    pf = ident.planet_fit
    assert pf is None or not (pf.clear or pf.applied)
    assert all(o.placed is None for o in ident.objects)


def test_source_much_fainter_than_the_planet_is_not_clear():
    """A moon-like source (8 mag fainter than Jupiter) at Jupiter's spot: brightness rules it out."""
    sol, _ = _frame(src_dmag=8.0)
    pf = I.identify(sol, T_REAL + CLOCK_OFF, 15.0, None, "exif").planet_fit
    assert pf is None or not (pf.clear or pf.applied)


def test_moon_next_to_the_planet_makes_the_fit_ambiguous(monkeypatch):
    """Review (b): the Moon within 0.25 deg of the planet: the bright source may be the Moon."""
    real = I.body_positions

    def with_moon(key, times, site):
        if key == "moon":
            ra, dec, alt = real(JUPITER, times, site)
            return ra, dec + 0.2, alt
        return real(key, times, site)

    monkeypatch.setattr(I, "body_positions", with_moon)
    sol, _ = _frame()
    ident = I.identify(sol, T_REAL + CLOCK_OFF, 15.0, None, "exif")
    pf = ident.planet_fit
    assert pf is None or not (pf.clear or pf.applied)
    assert _jupiter(ident).placed is None


def test_planet_fit_warning_words():
    assert planet_fit_warning("Jupiter", -580.7) == (
        "Jupiter sits where it was about 10 h earlier than the photo's clock says: the camera clock or its time "
        "zone is probably off; set the clock offset in step 2")
    assert "about 40 min later" in planet_fit_warning("Mars", 40)
    placed = planet_fit_warning("Jupiter", -580.7, applied=True)
    assert placed.startswith("Jupiter was placed on its disc in the photo: the camera clock or its time zone looks "
                             "about 10 h off")
    assert placed.endswith("set the clock offset in step 2 to make it exact")


# ---------------------------------------------------------------- EXIF zone
def test_exif_offset_sets_the_zone_unless_the_user_set_one():
    t = datetime(2019, 6, 23, 23, 30, 1)
    plus3 = timedelta(hours=3)
    assert true_time(t, timedelta(0), None, plus3).utcoffset() == plus3
    assert true_time(t, timedelta(0), "America/Los_Angeles", plus3).utcoffset() == plus3  # beats a site guess
    assert true_time(t, timedelta(0), "America/Los_Angeles", plus3, tz_set=True).utcoffset() == timedelta(hours=-7)


@pytest.mark.parametrize("tag, text, want", [(36881, "+03:00", timedelta(hours=3)),
                                             (36880, "-05:30", -timedelta(hours=5, minutes=30)),
                                             (36881, "bogus", None)])
def test_read_exif_offset_time(tmp_path, tag, text, want):
    ex = Image.Exif()
    ifd = ex.get_ifd(0x8769)
    ifd[36867] = "2019:06:23 23:30:01"
    ifd[tag] = text
    p = tmp_path / "t.jpg"
    Image.new("RGB", (64, 48)).save(p, exif=ex)
    assert read_exif(p).utc_offset == want
