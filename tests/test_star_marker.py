"""A named star on its own bright blob is drawn on the blob (B-G7, plan docs/archive/plans/2026-12-15-star-blob-marker.md).
Synthetic only."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from astro_id import identify as I
from astro_id.annotations import build_annotations


def _sol(err=1.3, psf=7.4, width=4288):
    return SimpleNamespace(local_error=lambda x, y: err, psf_px=psf, width=width, height=3216)


NONE = np.zeros((0, 3))


def test_own_blob_snaps_to_a_clipped_disc_beside_the_projection():
    # Aldebaran on gold frame 06: projection 19 px off a 68 px disc, no catalogue star of note on it
    sol = _sol()
    hit = I._own_blob(sol, 3608.4, 2332.6, 0.87, np.array([900.0, 3617.1]), np.array([900.0, 2315.8]),
                      np.array([30.0, 68.3]), NONE)
    assert hit == 1


def test_own_blob_takes_the_nearest_blob_not_the_largest():
    sol = _sol()
    hit = I._own_blob(sol, 100, 100, 1.0, np.array([104.0, 160.0]), np.array([100.0, 100.0]),
                      np.array([20.0, 80.0]), NONE)
    assert hit == 0


def test_no_blob_in_reach_keeps_the_point():
    assert I._own_blob(_sol(), 100, 100, 1.0, np.array([200.0]), np.array([100.0]), np.array([20.0]), NONE) is None
    assert I._own_blob(_sol(), 100, 100, 1.0, np.array([]), np.array([]), np.array([]), NONE) is None


def test_off_centre_glow_is_not_the_stars_disc():
    # Antares on gold 07: its glow merges with the nebula, centroid 29 px off a 35 px blob (reach 11 px)
    sol = _sol(err=3.7, psf=3.2, width=4331)
    assert I._own_blob(sol, 100, 100, 1.06, np.array([129.0]), np.array([100.0]), np.array([34.9]), NONE) is None
    # a trailed star on a faint halo patch (gold 04, PSF 25 px): 36 px off a 61 px blob, inside the 50 px reach
    sol = _sol(err=1.0, psf=25.2, width=4320)
    assert I._own_blob(sol, 100, 100, 3.84, np.array([135.9]), np.array([100.0]), np.array([61.3]), NONE) is None


def test_shared_blob_pair_or_cluster_core_keeps_the_point():
    sol = _sol()
    bx, by, br = np.array([105.0]), np.array([100.0]), np.array([50.0])
    # another catalogue star within the blob and less than 1 mag fainter: a pair or a cluster core
    assert I._own_blob(sol, 100, 100, 3.87, bx, by, br, np.array([[120.0, 100.0, 4.3]])) is None
    # a much fainter companion does not take the blob away
    assert I._own_blob(sol, 100, 100, 3.62, bx, by, br, np.array([[115.0, 100.0, 5.0]])) is not None
    # a planet or the Moon on the blob (magnitude -inf) always does
    assert I._own_blob(sol, 100, 100, 0.9, bx, by, br, np.array([[110.0, 100.0, -np.inf]])) is None


def test_a_blob_wider_than_a_star_disc_is_not_its_own():
    sol = _sol(width=1000)   # cap 4 % = 40 px
    assert I._own_blob(sol, 100, 100, 0.5, np.array([102.0]), np.array([100.0]), np.array([45.0]), NONE) is None
    assert I._own_blob(sol, 100, 100, 0.5, np.array([102.0]), np.array([100.0]), np.array([35.0]), NONE) is not None


def test_ring_radius_encloses_the_disc_within_bounds():
    assert I._star_ring(_sol(), 50.0) == pytest.approx(75.0)
    assert I._star_ring(_sol(width=1000), 39.0) == pytest.approx(40.0)  # at most 4 % of the width


def test_visible_disc_follows_the_bright_core_not_the_halo():
    # a clipped disc: radius 50 at the peak level, plus a faint halo that makes the 5-sigma blob much wider
    peak, bg = 255.0, 40.0
    flux = np.pi * 50.0 ** 2 * (peak - bg)
    det = SimpleNamespace(x=np.array([10.0, 20.0]), y=np.array([10.0, 20.0]), flux=np.array([flux, 1000.0]),
                          peak=np.array([peak, 50.0]), npix=np.array([np.pi * 68.0 ** 2, 300.0]), background=bg, scale=2.0,
                          order_by_peak=lambda: np.array([0, 1]))
    sol = SimpleNamespace(det=det, reduce=2)  # reduce 2: peak order
    d = I.bright_discs(sol)
    assert d[0] == pytest.approx(2 * 50.0)       # work-image pixels times the detections' scale
    assert I.bright_radii(sol)[0] == pytest.approx(68.0)


def test_payload_draws_the_star_on_its_disc():
    o = I.Obj("Aldebaran", "star", 92, 3617.1, 2315.8, radius_px=75.7, mag=0.87, level=I.TP.LEVEL_STAR)
    plain = I.Obj("Ain", "star", 92, 3000.0, 2000.0, mag=3.53, level=I.TP.LEVEL_STAR)
    sol = SimpleNamespace()
    pl = build_annotations([o, plain], sol, 4288, 3216, "legend")
    by = {it["label"]: it for it in pl["items"]}
    assert by["Aldebaran"]["shape"] == "point"
    assert (by["Aldebaran"]["x"], by["Aldebaran"]["y"], by["Aldebaran"]["r"]) == (3617.1, 2315.8, 75.7)
    assert by["Ain"]["r"] == 10.0   # a star with no disc of its own keeps today's marker


def test_detections_scale_follows_scaled():
    from astro_id.stars import Detections
    z = np.zeros(1)
    d = Detections(z, z, z + 1, z + 1, z + 1, 1.0, 0.0)
    assert d.scale == 1.0
    assert d.scaled(2).scale == 2.0
    assert d.scaled(2).scaled(2).scale == 4.0


def _discs_case(monkeypatch, others_cat=None, body=False):
    """One named star (HIP 1, V 0.9) 19 px off a 68 px blob (visible disc 50 px), run through _star_discs."""
    cat_rows = [(1, 0.9, 3608.4, 2332.6)] + (others_cat or [])
    cat = SimpleNamespace(hip=np.array([r[0] for r in cat_rows]), vmag=np.array([r[1] for r in cat_rows], float))
    pos = {i: (r[2], r[3]) for i, r in enumerate(cat_rows)}
    monkeypatch.setattr(I, "project", lambda sol, ra, dec: (np.array([pos[int(i)][0] for i in ra]),
                                                            np.array([pos[int(i)][1] for i in ra])))
    monkeypatch.setattr(I, "in_frame", lambda sol, x, y, pad=0.0: np.ones(len(x), bool))
    monkeypatch.setattr(I, "bright_discs", lambda sol, n=150: np.array([50.0]))
    cra = cdec = np.arange(len(cat_rows), dtype=float)   # the stub projection looks rows up by index
    star = I.Obj("Aldebaran", "star", 100, 3608.4, 2332.6, mag=0.9, level=I.TP.LEVEL_STAR, hips=(1,))
    objs = [star]
    if body:
        objs.append(I.Obj("Mars", "planet", 70, 3620.0, 2320.0, level=I.TP.LEVEL_BODY))
    I._star_discs(_sol(), objs, {id(star): 1}, cra, cdec, cat, np.array([3617.1]), np.array([2315.8]),
                  np.array([68.3]))
    return star


def test_star_discs_snaps_rings_and_leaves_the_visibility(monkeypatch):
    """0.12.16 (owner on gold 06: "how is Aldebaran confidence 92"): placement only; the grade-B lift for a star of a
    confirmed figure went with the grade factor, so its confidence is its visibility, unchanged here."""
    s = _discs_case(monkeypatch)
    assert (s.x, s.y) == (3617.1, 2315.8)
    assert s.radius_px == pytest.approx(75.0)
    assert s.confidence == 100


def test_star_discs_own_star_never_blocks_but_a_companion_or_a_body_does(monkeypatch):
    s = _discs_case(monkeypatch)          # its own HIP sits on the blob: excluded
    assert s.radius_px > 0
    s = _discs_case(monkeypatch, others_cat=[(2, 1.5, 3630.0, 2310.0)])
    assert (s.x, s.y, s.radius_px) == (3608.4, 2332.6, 0.0)
    s = _discs_case(monkeypatch, body=True)
    assert (s.x, s.y, s.radius_px) == (3608.4, 2332.6, 0.0)
