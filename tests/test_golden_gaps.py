"""Engine fixes for the golden-harness gaps (plan docs/plans/2026-12-15-golden-gaps.md, B-G2 to B-G6). Synthetic only."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from astro_id import confidence as C
from astro_id import glow
from astro_id import identify as I


def _sky(w=600, h=400, seed=1):
    """A noisy sky with stars (grey 8-bit), as float RGB."""
    rng = np.random.default_rng(seed)
    a = 30 + rng.normal(0, 3, (h, w))
    yy, xx = np.mgrid[0:h, 0:w]
    for _ in range(300):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        a += 120 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 1.2 ** 2))
    return a, xx, yy


def _save(tmp_path, a, red_boost=None):
    rgb = np.stack([a, a, a], axis=2)
    if red_boost is not None:
        rgb[..., 0] += red_boost
    p = tmp_path / "sky.png"
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).save(p)
    return p


def test_glow_finds_a_nebula_and_not_empty_sky(tmp_path):
    a, xx, yy = _sky()
    a = a + 25 * np.exp(-((xx - 200) ** 2 + (yy - 200) ** 2) / (2 * 25 ** 2))   # a 50 px wide glow
    g = glow.measure(_save(tmp_path, a), 600, 2.5)
    assert g is not None and g.red is not None
    assert g.excess(200, 200, 40) > I.GLOW_Z
    assert g.excess(450, 120, 40) < 2           # empty sky
    assert g.excess(5, 5, 400) is None or g.excess(5, 5, 400) < 2


def test_glow_search_finds_a_bright_part_beside_the_catalogue_centre(tmp_path):
    a, xx, yy = _sky()
    a = a + 25 * np.exp(-((xx - 230) ** 2 + (yy - 220) ** 2) / (2 * 10 ** 2))    # bright part 36 px off centre
    g = glow.measure(_save(tmp_path, a), 600, 2.5)
    at = g.peak(200, 200, 40, 45)
    assert at is not None and abs(at[0] - 230) <= 4 and abs(at[1] - 220) <= 4
    assert g.excess(200, 200, 40, at=at) > g.excess(200, 200, 40)


def test_glow_red_excess_for_emission(tmp_path):
    a, xx, yy = _sky()
    red = 20 * np.exp(-((xx - 300) ** 2 + (yy - 200) ** 2) / (2 * 30 ** 2))     # faint in grey, plain in colour
    g = glow.measure(_save(tmp_path, a, red_boost=red), 600, 2.5)
    assert g.excess(300, 200, 40, red=True) > I.GLOW_Z


def _dso(typ, kind, vmag, bmag=None):
    return SimpleNamespace(typ=typ, kind=kind, vmag=vmag, bmag=bmag)


def test_glow_seen_gates_kind_size_and_catalogue_brightness(tmp_path):
    a, xx, yy = _sky()
    a = a + 40 * np.exp(-((xx - 200) ** 2 + (yy - 200) ** 2) / (2 * 25 ** 2))
    sol = SimpleNamespace(glow=glow.measure(_save(tmp_path, a), 600, 2.5))
    seen = lambda o, r=40.0: I._glow_seen(sol, o, 200, 200, r, 1.0, 2.5)
    assert seen(_dso("HII", "nebula", 4.0))
    assert seen(_dso("G", "galaxy", 3.4))
    assert seen(_dso("Cl+N", "cluster", 4.0))                 # M42
    assert seen(_dso("OCl", "cluster", 1.2))                  # Pleiades
    assert not seen(_dso("OCl", "cluster", 5.3))              # a plain cluster is judged by its stars
    assert not seen(_dso("Neb", "nebula", 8.5))               # faint in V and B
    assert seen(_dso("Neb", "nebula", 8.5, bmag=6.3))         # M20: B 6.3
    assert not seen(_dso("HII", "nebula", 4.0), r=5.0)        # not resolved (under 3 PSF)
    assert not I._glow_seen(SimpleNamespace(glow=None), _dso("HII", "nebula", 4.0), 200, 200, 40, 1.0, 2.5)


def test_constellation_judged_on_its_stars_in_the_frame():
    # Taurus on a grade-C Hyades-Pleiades frame: 12 figure stars, 8 in the frame, 7 seen
    assert C.constellation_confidence(0.75, 7, 12) < 50                  # old rule: share of all
    assert C.constellation_confidence(0.75, 7, 12, 8) >= 65
    # half a figure in the frame stays under 65 even with every star seen
    assert C.constellation_confidence(1.0, 5, 10, 5) < 65
    # fewer than 3 in the frame: the old rule
    assert C.constellation_confidence(1.0, 2, 10, 2) == C.constellation_confidence(1.0, 2, 10)
    assert C.constellation_confidence(1.0, 0, 0, 0) == 0


def _star_sol():
    return SimpleNamespace(psf_px=3.0, local_error=lambda x, y: 1.0)


def test_star_seen_reaches_a_clipped_blob():
    bx, by = np.array([129.0]), np.array([100.0])       # blob centroid 29 px off the star
    assert not I._star_seen(_star_sol(), 1, set(), 100, 100, bx, by)
    assert I._star_seen(_star_sol(), 1, set(), 100, 100, bx, by, np.array([30.0]))
    assert I._star_blob(_star_sol(), 100, 100, bx, by, np.array([30.0])) == pytest.approx(30.0)
    assert I._star_blob(_star_sol(), 100, 100, bx, by, np.array([5.0])) is None


def test_planet_source_must_be_close_and_not_a_star(monkeypatch):
    monkeypatch.setattr(I, "solve_catalog_in_view", lambda sol, m: (np.array([0]), np.array([500.0]), np.array([500.0])))
    sol = SimpleNamespace(local_error=lambda x, y: 1.0, match_xy=np.array([[300.0, 300.0]]))
    assert I._on_planet_source(sol, 100, 100, 102, 100, 3.0)          # 2 px off, no star there
    assert not I._on_planet_source(sol, 100, 100, 140, 100, 3.0)      # 40 px off: not within the fit error
    assert not I._on_planet_source(sol, 300, 300, 301, 300, 3.0)      # on a matched star
    assert not I._on_planet_source(sol, 500, 500, 501, 500, 3.0)      # on a catalog star
