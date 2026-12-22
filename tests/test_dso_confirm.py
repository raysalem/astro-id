"""B-G9: a deep-sky object the photo confirms, and why ("pair", "shape", "seen").

Since 0.12.16 (owner 2026-12-18: confidence = how visible the object is in this photo, never multiplied by the plate's
grade) the reason is evidence only: a seen object is at visibility 100 x margin on any grade.

Owner on a 1.5 deg telephoto frame of M81 and M82 (grade C: few catalog stars in a narrow field, fit rms 0.77 px):
"hard to imagine m81 and m82 are not 100% confident". Pure rule (``confidence.dso_*``), the glow footprint
(``glow.Glow.footprint``) and the engine (``identify._dso_confirm``) on the synthetic narrow frame of
test_narrow_dso with a star-free glow image drawn on it.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from astro_id import confidence as C
from astro_id import identify as I
from astro_id import solve
from astro_id.glow import Glow

from test_narrow_dso import H, T_PHOTO, W, _dso, _frame

F = 8.0  # full-size px per glow pixel


# ---------------------------------------------------------------- pure rule


def test_footprint_must_be_centred_sized_plain_and_whole():
    assert C.dso_footprint_ok(5.0, 30.0, 300.0, 310.0, 50.0, False)
    assert not C.dso_footprint_ok(31.0, 30.0, 300.0, 310.0, 50.0, False)  # off the seen reach
    assert not C.dso_footprint_ok(5.0, 30.0, 0.5 * 310, 310.0, 50.0, False)  # too small: a star's glow
    assert not C.dso_footprint_ok(5.0, 30.0, 1.5 * 310, 310.0, 50.0, False)  # too big: a cloud
    assert not C.dso_footprint_ok(5.0, 30.0, 300.0, 310.0, 9.0, False)  # faint: not plainly seen
    assert not C.dso_footprint_ok(5.0, 30.0, 300.0, 310.0, 50.0, True)  # runs off its window


def test_shape_matches_ratio_and_axis_with_the_angle_wrapping_at_180():
    assert C.dso_shape_ok(300.0, 160.0, 22.0, 0.52, 23.6)
    assert C.dso_shape_ok(150.0, 70.0, 178.0, 0.46, 3.0)  # 5 deg apart across 0/180
    assert not C.dso_shape_ok(300.0, 160.0, 60.0, 0.52, 23.6)  # wrong orientation
    assert not C.dso_shape_ok(300.0, 290.0, 22.0, 0.52, 23.6)  # round where a cigar is catalogued
    assert not C.dso_shape_ok(300.0, 160.0, 22.0, 0.52, None)  # no catalogue angle
    assert not C.dso_shape_ok(300.0, 160.0, 22.0, None, 23.6)  # no catalogue minor axis
    assert C.dso_shape_ok(300.0, 270.0, 99.0, 0.9, None)  # round object: round is enough
    assert not C.dso_shape_ok(300.0, 150.0, 99.0, 0.9, None)


def test_pair_matches_separation_and_position_angle_together():
    pred = (-1056.0, 39.0)
    assert C.dso_pair_ok((-1053.0, 35.0), pred, 6.0)
    assert not C.dso_pair_ok((-1000.0, 39.0), pred, 6.0)  # 5 % short
    ang = math.radians(3.0)  # same length, turned 3 deg: 55 px off
    rot = (pred[0] * math.cos(ang) - pred[1] * math.sin(ang), pred[0] * math.sin(ang) + pred[1] * math.cos(ang))
    assert not C.dso_pair_ok(rot, pred, 6.0)
    assert not C.dso_pair_ok((40.0, 0.0), (40.0, 0.0), 6.0)  # under 10 PSF apart: one patch twice


def test_confirmed_reasons():
    assert C.dso_confirmed(False, True, True) is None  # no footprint: nothing
    assert C.dso_confirmed(True, False, False) == "seen"
    assert C.dso_confirmed(True, True, False) == "pair"
    assert C.dso_confirmed(True, False, True) == "shape"


# ---------------------------------------------------------------- footprint


def _ellipse(lum, x, y, a, b, ang_deg, level=120.0):
    yy, xx = np.mgrid[0:lum.shape[0], 0:lum.shape[1]]
    xb, yb = (x + 0.5) / F - 0.5, (y + 0.5) / F - 0.5
    t = math.radians(ang_deg)
    u = (xx - xb) * math.cos(t) + (yy - yb) * math.sin(t)
    v = -(xx - xb) * math.sin(t) + (yy - yb) * math.cos(t)
    lum[(u / (a / F)) ** 2 + (v / (b / F)) ** 2 <= 1.0] += level


def _sky(seed=1):
    rng = np.random.default_rng(seed)
    return (20.0 + rng.normal(0, 2.0, (int(H / F), int(W / F)))).astype(np.float32)


def test_footprint_measures_size_ratio_and_axis():
    lum = _sky()
    _ellipse(lum, 1300, 1300, 300, 150, 30)
    fp = Glow(lum, None, F).footprint(1300, 1300, 310, C.DSO_FOOT_Z)
    assert fp is not None and not fp.clipped
    assert abs(fp.x - 1300) < 10 and abs(fp.y - 1300) < 10
    assert 0.9 < fp.a / 300 < 1.1 and abs(fp.b / fp.a - 0.5) < 0.06
    assert abs(fp.angle_deg - 30) < 3 and fp.peak_z > 30


def test_footprint_of_a_patch_bigger_than_the_object_is_clipped():
    lum = _sky()
    _ellipse(lum, 1300, 1300, 1.48 * 310, 1.3 * 310, 0)  # a patch wider than the object, up to its annulus
    fp = Glow(lum, None, F).footprint(1300, 1300, 310, C.DSO_FOOT_Z)
    assert fp is not None and fp.clipped


def test_no_glow_no_footprint():
    assert Glow(_sky(), None, F).footprint(1300, 1300, 310, C.DSO_FOOT_Z) is None


# ---------------------------------------------------------------- engine


def _place(sol, name):
    o = _dso(name)
    x, y = (float(v) for v in sol.wcs.wcs_world2pix(o.ra, o.dec, 0))
    r = (o.size_arcmin / 60 / 2) / (1.5 / H)
    return o, x, y, r


def _glow_frame(draw=("M81", "M82"), rotate=0.0, shift=(0.0, 0.0), round_=(), galaxies=True, rms=1.0):
    """The B-E5 synthetic frame (grade C, 7 matched stars, blobs on M81 and M82) plus a star-free image with each
    galaxy in ``draw`` drawn at its catalogue size, ratio and position angle (``rotate`` turns M81, ``shift``
    moves M82, ``round_`` draws those round)."""
    sol, _ = _frame(galaxies=galaxies)
    sol.lim_mag = solve.limiting_mag_from_zero_point(sol.det, sol.match_xy, sol.match_hip)
    sol.rms_px = rms
    lum = _sky()
    for name in draw:
        o, x, y, r = _place(sol, name)
        ang = I._catalog_angle(sol, o) + (rotate if name == "M81" else 0.0)
        b = r if name in round_ else r * o.minor_arcmin / o.size_arcmin
        if name == "M82":
            x, y = x + shift[0], y + shift[1]
        _ellipse(lum, x, y, r, b, ang)
    sol.glow = Glow(lum, None, F)
    return sol


def _obj(ident, name):
    return next(o for o in ident.objects if o.name.startswith(name))


def _run(sol):
    return I.identify(sol, T_PHOTO, 15.0, None, "exif")


def test_m81_and_m82_plainly_seen_reach_about_100_on_a_grade_c_frame():
    ident = _run(_glow_frame())
    for n in ("M81", "M82"):
        o = _obj(ident, n)
        assert o.confidence >= 95 and o.confirmed == "pair", (n, o.confidence, o.confirmed)
        assert o.as_dict()["confirmed"] == "pair"


def test_a_big_object_of_the_catalogue_shape_alone_is_confirmed_by_shape():
    ident = _run(_glow_frame(draw=("M81",)))
    m81, m82 = _obj(ident, "M81"), _obj(ident, "M82")
    assert m81.confirmed == "shape" and m81.confidence >= 95
    # its blob is detected, its glow is not drawn: no confirmation reason, but detected, so plainly visible (0.12.16)
    assert m82.confirmed is None and m82.confidence == 100


def test_a_big_object_of_the_wrong_shape_or_orientation_is_only_seen():
    for kw in ({"rotate": 60.0}, {"round_": ("M81",)}):
        o = _obj(_run(_glow_frame(draw=("M81",), **kw)), "M81")
        assert o.confirmed == "seen" and o.confidence == 100, (kw, o.confidence)


def test_a_small_single_object_is_seen(monkeypatch):
    monkeypatch.setattr(C, "DSO_BIG_SHARE", 0.9)  # neither galaxy counts as big
    o = _obj(_run(_glow_frame(draw=("M82",))), "M82")
    assert o.confirmed == "seen" and o.confidence == 100


def test_a_pair_needs_the_catalogue_offset(monkeypatch):
    monkeypatch.setattr(C, "DSO_BIG_SHARE", 0.9)
    ok = _run(_glow_frame())
    assert _obj(ok, "M81").confirmed == "pair" and _obj(ok, "M82").confirmed == "pair"
    off = _run(_glow_frame(shift=(25.0, 0.0)))  # M82's glow 25 px off: inside its seen reach, outside the pair's
    assert _obj(off, "M81").confirmed == "seen" and _obj(off, "M82").confirmed == "seen"


def test_nothing_is_lifted_that_is_not_seen():
    ident = _run(_glow_frame(galaxies=False))  # glow drawn, but no detection: _dso_seen false, too faint for glow
    for n in ("M81", "M82"):
        o = _obj(ident, n)
        assert o.confirmed is None and o.confidence < 65


@pytest.mark.parametrize("change", ["rms", "noglow"])
def test_a_frame_that_fails_the_sanity_check_confirms_nothing(change):
    sol = _glow_frame(rms=20.0 if change == "rms" else 1.0)
    if change == "noglow":
        sol.glow = None
    ident = _run(sol)
    for n in ("M81", "M82"):
        o = _obj(ident, n)
        assert o.confirmed is None


def test_the_decision_trail_says_why():
    from astro_id import steps

    s = steps.confirm_step(_run(_glow_frame()))
    assert s is not None and s["stage"] == "correct" and "catalogue offset" in s["text"]
    assert set(s["data"]["confirmed"].values()) == {"pair"}


def test_catalogue_position_angle_maps_north_and_east_into_the_image():
    """The frame's WCS puts north at +y and east at -x: PA 0 is an axis at 90 deg, PA 90 one at 0 deg."""
    from types import SimpleNamespace

    sol, _ = _frame()
    o = _dso("M81")
    for pa, want in ((0.0, 90.0), (90.0, 0.0), (45.0, 135.0)):
        got = I._catalog_angle(sol, SimpleNamespace(ra=o.ra, dec=o.dec, pa_deg=pa))
        d = abs(got - want) % 180.0
        assert min(d, 180.0 - d) < 1.0, (pa, got)
    assert I._catalog_angle(sol, SimpleNamespace(ra=o.ra, dec=o.dec, pa_deg=None)) is None
