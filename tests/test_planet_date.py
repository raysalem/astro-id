"""The planets give a photo with no time of its own its date (planetdate, plan 2026-12-15-planet-date).

Synthetic: a 1-degree field centred between Mars and Jupiter at their August 2024 conjunction, with their discs as
two big bright detections and small catalog-like stars around them, and no photo time. The search must find the
date from the two planets landing together; a single disc on a wide, coarse field must stay unnamed (many dates fit);
a time set for the photo that the sky agrees with is kept, one it contradicts is replaced; an EXIF time is never
searched; a frame with no disc-like source costs nothing.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
from astropy.wcs import WCS

from astro_id import data
from astro_id import identify as I
from astro_id import planetdate as P
from astro_id import steps as S
from astro_id.session import folder_clock
from astro_id.solve import Solution
from astro_id.stars import Detections

T_REAL = datetime(2024, 8, 14, 4, 0, tzinfo=timezone.utc)
NO_IMAGE = Path("no-such-photo.jpg")  # load fails: the blob centroids are used


def _minute(t: datetime) -> float:
    return (t - P.START).total_seconds() / 60


def _sky(key: str, t: datetime = T_REAL):
    ra, dec = P.positions(key, [_minute(t)])
    return float(ra[0]), float(dec[0])


def _frame(bodies=("mars", "jupiter barycenter"), width_deg: float = 1.0, rms: float = 1.0, centre=None,
           discs=None, n_stars: int = 40):
    """A W x H frame of ``width_deg`` centred between ``bodies`` (or on ``centre``), a disc-like detection on each
    body (or at the sky positions ``discs``), and ``n_stars`` small stars (the first 20 'matched')."""
    W, H = 1500, 1000
    sky = discs if discs is not None else [_sky(k) for k in bodies]
    ra0 = centre[0] if centre else float(np.mean([s[0] for s in sky]))
    dec0 = centre[1] if centre else float(np.mean([s[1] for s in sky]))
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [ra0, dec0]
    w.wcs.crpix = [(W + 1) / 2, (H + 1) / 2]
    s = width_deg / W
    w.wcs.cd = np.array([[-s, 0.0], [0.0, s]])
    w.pixel_shape = (W, H)
    xy = [tuple(float(v) for v in w.wcs_world2pix(r, d, 0)) for r, d in sky]
    rng = np.random.default_rng(1)
    stars = rng.uniform(40, [W - 40, H - 40], (n_stars * 3, 2))
    far = np.ones(len(stars), bool)
    for x, y in xy:
        far &= np.hypot(stars[:, 0] - x, stars[:, 1] - y) > 120
    stars = stars[far][:n_stars]
    pts = np.r_[np.array(xy).reshape(-1, 2), stars]
    flux = np.r_[np.full(len(xy), 5e6), rng.uniform(2e3, 2e4, len(stars))]
    npix = np.r_[np.full(len(xy), 4000.0), np.full(len(stars), 12.0)]
    det = Detections(pts[:, 0], pts[:, 1], flux, flux / 10, npix, 5.0, 20.0)
    cat = data.hipparcos()
    sol = Solution(True, solver="astap", wcs=w, width=W, height=H, matched=20, rms_px=rms, grade="B", psf_px=3.0,
                   det=det, match_xy=stars[:20], match_resid=np.full(20, rms), match_hip=cat.hip[:20], reduce=1)
    return sol, xy


def test_two_planets_with_no_time_give_the_date_and_are_placed_on_their_discs():
    sol, xy = _frame()
    fit = P.run(sol, NO_IMAGE, None, None, None, 15.0, has_exif_time=False)
    assert fit is not None and fit.accepted, fit and fit.reason
    assert fit.bodies == ["Mars", "Jupiter"]
    assert abs((fit.time - T_REAL).total_seconds()) <= 30 * 60
    assert fit.trigger == "no_time" and fit.uncertainty_min is not None
    assert "Mars and Jupiter" in fit.note() and "2024-08-14" in fit.note()
    assert fit.elapsed_s < 5.0
    # everything else on the photo uses that time; the two planets sit on their discs
    ident = I.identify(sol, fit.time, 15.0, None, "sky")
    P.place_bodies(ident, fit, sol, None)
    got = {o.name: o for o in ident.objects if o.kind == "planet"}
    for name, (x, y) in zip(("Mars", "Jupiter"), xy):
        assert got[name].placed == "photo"
        assert (got[name].x, got[name].y) == pytest.approx((x, y), abs=0.5)
        assert got[name].confidence >= 65
        # 0.12.16: the date fit lifts the clock hold (plate accuracy) and reports the fit error at the disc
        assert got[name].held is None and got[name].as_dict()["taggable"]
        assert got[name].position_err_px is not None
    assert ident.planet_fit is None
    st = S.date_step(fit)
    assert st["stage"] == "time" and "date found from Mars and Jupiter" in st["text"]


def test_a_single_disc_on_a_wide_coarse_field_is_ambiguous_and_names_nothing():
    # one disc where Jupiter was, on a 40-degree field with a 4 px fit error (tolerance ~0.3 deg): many planets
    # pass that close in 50 years, so no single date can be told apart
    sol, _ = _frame(bodies=("jupiter barycenter",), width_deg=40.0, rms=4.0)
    fit = P.run(sol, NO_IMAGE, None, None, None, 15.0, has_exif_time=False)
    assert fit is not None and not fit.accepted
    assert fit.reason.startswith("ambiguous"), fit.reason
    assert len(fit.landings) > 1
    assert "nothing placed" in S.date_step(fit)["text"]


def test_an_exif_time_is_never_searched():
    sol, _ = _frame()
    assert P.run(sol, NO_IMAGE, None, None, T_REAL, 15.0, has_exif_time=True) is None


def test_a_set_time_the_sky_agrees_with_is_kept_and_one_it_contradicts_is_replaced():
    sol, _ = _frame()
    assert P.run(sol, NO_IMAGE, None, None, T_REAL + timedelta(minutes=5), 15.0, has_exif_time=False) is None
    wrong = datetime(2026, 12, 15, 20, 0, tzinfo=timezone.utc)  # a folder's date meant for other photos
    fit = P.run(sol, NO_IMAGE, None, None, wrong, 15.0, has_exif_time=False)
    assert fit is not None and fit.accepted and fit.trigger == "set_time_contradicted"
    assert abs((fit.time - T_REAL).total_seconds()) <= 30 * 60


def test_an_overruled_set_time_is_kept_beside_the_planet_date():
    """#23: the Time tab says the set time was not used, so the fit keeps it (``set_time``); no set time, none."""
    from types import SimpleNamespace

    from astro_id import pipeline

    sol, _ = _frame()
    wrong = datetime(2026, 12, 15, 20, 0, tzinfo=timezone.utc)
    fit = P.run(sol, NO_IMAGE, None, None, wrong, 15.0, has_exif_time=False)
    assert fit.set_time == wrong and fit.as_dict()["set_time"] == "2026-12-15T20:00+00:00"
    assert P.run(sol, NO_IMAGE, None, None, None, 15.0, has_exif_time=False).as_dict()["set_time"] is None
    assert S.date_step(fit)["data"]["set_time"] == "2026-12-15T20:00+00:00", "the saved step carries it to the page"
    fc = SimpleNamespace(site=None, tolerance_min=15.0, time_source="facet")
    exif = SimpleNamespace(datetime_original=None)
    fr = pipeline.empty_frame(NO_IMAGE)
    pipeline._date_fit(NO_IMAGE, NO_IMAGE, None, sol, fc, exif, wrong, fr)
    assert fr["time_source"] == "sky" and fr["date_fit"]["set_time"] == "2026-12-15T20:00+00:00"
    # a file's last-change time is no time the user set: not kept as one
    fr2 = pipeline.empty_frame(NO_IMAGE)
    pipeline._date_fit(NO_IMAGE, NO_IMAGE, None, sol, SimpleNamespace(**vars(fc), clock_note="edit_time"), exif, wrong, fr2)
    assert fr2["date_fit"]["trigger"] == "set_time_contradicted" and fr2["date_fit"]["set_time"] is None


def test_no_disc_like_source_skips_the_search():
    sol, _ = _frame()
    sol.det.npix[:] = 12.0  # every source star-like
    assert P.disc_sources(sol) == []
    assert P.run(sol, NO_IMAGE, None, None, None, 15.0, has_exif_time=False) is None


def test_a_bright_planet_in_the_frame_with_nothing_there_rejects_the_date():
    # discs on Mars and Jupiter, but the field is shifted so that a third body would have to be there: emulate by
    # asking with only Mars's disc while Jupiter (V -2) sits in the frame with no detection
    sol, xy = _frame()
    keep = np.ones(len(sol.det.x), bool)
    keep[1] = False  # drop Jupiter's disc
    d = sol.det
    sol.det = Detections(d.x[keep], d.y[keep], d.flux[keep], d.peak[keep], d.npix[keep], d.noise, d.background)
    fit = P.search_date(sol, [xy[0]], None, src_flux=[5e6])
    assert not fit.accepted
    assert "Jupiter would be in the frame with nothing there" in fit.reason, fit.reason


def test_folder_clock_leaves_out_frames_dated_by_their_planets():
    fr = {"solved": True, "file": "a.jpg", "time_source": "sky", "best_fit_delta_min": 3.0,
          "planet_fit": {"clear": True, "delta_min": 3.0, "uncertainty_min": 2.0, "body": "Mars"}}
    assert folder_clock([fr]) is None


def test_refine_cores_lands_on_the_saturated_disc_not_the_glare():
    # a saturated disc at (300, 200) with a bright spike and glare to one side pulls the blob centroid 40 px off
    sol, _ = _frame()
    img = np.full((400, 600), 10.0, np.float32)
    yy, xx = np.mgrid[0:400, 0:600]
    img += 120.0 * np.exp(-np.hypot(xx - 340, yy - 200) / 60.0)  # one-sided glare
    img[198:203, 300:520] = np.maximum(img[198:203, 300:520], 200.0)  # a diffraction spike to the right
    img[np.hypot(xx - 300, yy - 200) <= 15] = 255.0  # the disc
    d = sol.det
    sol.det = Detections(np.r_[340.0, d.x[2:]], np.r_[200.0, d.y[2:]], np.r_[5e6, d.flux[2:]],
                         np.r_[5e5, d.peak[2:]], np.r_[150.0 ** 2 * np.pi, d.npix[2:]], d.noise, d.background)
    (x, y, ring), = P.refine_cores(img, 1.0, sol, [0])
    assert (x, y) == pytest.approx((300, 200), abs=1.0)
    assert ring == pytest.approx(15 + sol.psf_px, abs=2.0)
    # at half size (how the pipeline loads the photo) the core maps back to full-resolution pixels
    half = img.reshape(200, 2, 300, 2).mean(axis=(1, 3))
    (x2, y2, _), = P.refine_cores(half, 2.0, sol, [0])
    assert (x2, y2) == pytest.approx((300, 200), abs=2.0)


def test_pipeline_uses_the_found_date_as_the_photos_time_with_a_plain_note():
    from types import SimpleNamespace

    from astro_id import pipeline

    sol, xy = _frame()
    fr = pipeline.empty_frame(NO_IMAGE)
    fr["warnings"] = [pipeline.WARN_NO_EXIF_TIME]
    fc = SimpleNamespace(site=None, tolerance_min=15.0, time_source="config")
    exif = SimpleNamespace(datetime_original=None)
    fit = pipeline._date_fit(NO_IMAGE, NO_IMAGE, None, sol, fc, exif, None, fr)
    assert fit is not None and fit.accepted
    assert fr["time_source"] == "sky" and fr["true_time"].startswith("2024-08-14")
    assert pipeline.WARN_NO_EXIF_TIME not in fr["warnings"]
    assert any(w.startswith("date found from Mars and Jupiter: 2024-08-14") for w in fr["warnings"])
    assert fr["date_fit"]["accepted"] and fr["date_fit"]["bodies"] == ["Mars", "Jupiter"]
    # an EXIF time: nothing searched, the frame untouched
    fr2 = pipeline.empty_frame(NO_IMAGE)
    exif2 = SimpleNamespace(datetime_original=datetime(2024, 8, 13, 21, 0))
    assert pipeline._date_fit(NO_IMAGE, NO_IMAGE, None, sol, fc, exif2, T_REAL, fr2) is None
    assert fr2["date_fit"] is None and fr2["time_source"] == "exif"


def test_steps_carry_one_time_step_with_the_date_instead_of_no_exif_time():
    from types import SimpleNamespace

    sol, _ = _frame()
    fit = P.run(sol, NO_IMAGE, None, None, None, 15.0, has_exif_time=False)
    ident = I.identify(sol, fit.time, 15.0, None, "sky")
    P.place_bodies(ident, fit, sol, None)
    fc = SimpleNamespace(site=None, tolerance_min=15.0, time_source="exif", time_override=None, offset=None,
                         timezone=None, timezone_set=False)
    exif = SimpleNamespace(datetime_original=None, focal_mm=None, focal35_mm=None, utc_offset=None)
    out = S.build(sol, exif, fc, fit.time, ident, 65, date_fit=fit)
    times = [s for s in out if s["stage"] == "time" or "No photo time" in s["text"]]
    assert len(times) == 1 and "date found from Mars and Jupiter" in times[0]["text"]
    rejected = P.DateFit(False, "ambiguous: 3 possible dates for one planet", sources=1)
    out2 = S.build(sol, exif, fc, None, ident, 65, date_fit=rejected)
    assert any("No photo time" in s["text"] and s["stage"] == "time" for s in out2)
    assert any("ambiguous" in s["text"] and s["stage"] == "time" for s in out2)


def test_two_dates_for_the_same_pair_of_discs_is_ambiguous(monkeypatch):
    sol, xy = _frame()
    real = P._pairs

    def twice(landings):  # the same pair landing again a year later
        out = real(landings)
        return out + [(s, m + 365 * 1440, ls, (a + 365 * 1440, b + 365 * 1440)) for s, m, ls, (a, b) in out]

    monkeypatch.setattr(P, "_pairs", twice)
    fit = P.search_date(sol, xy, None)
    assert not fit.accepted and "more than one date" in fit.reason


def test_a_single_landing_is_judged_on_its_brightness(monkeypatch):
    sol, xy = _frame()
    lone = P.Landing("Jupiter", "jupiter barycenter", 0, np.array([0]), np.array([0.0]), 6.0)
    import astro_id.identify as ident_mod

    monkeypatch.setattr(ident_mod, "_zero_point", lambda s: 20.0)
    monkeypatch.setattr(ident_mod, "body_magnitude", lambda key, t, fb: -2.0)
    ok_flux = 10 ** (-0.4 * (-2.0 + 2.0 - 20.0))  # V 0: 2 mag fainter than the planet (a clipped disc)
    assert P._brightness_mismatch(sol, lone, 0, [ok_flux]) is None
    dim = 10 ** (-0.4 * (6.0 - 20.0))  # V 6: 8 mag fainter
    assert "not as bright as Jupiter" in P._brightness_mismatch(sol, lone, 0, [dim])
    assert "cannot be checked" in P._brightness_mismatch(sol, lone, 0, None)
