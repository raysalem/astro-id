"""A wrong plate is not accepted (#8): a photo with thousands of detections offers partners to stars anywhere in the sky,
so a fit must also be unlikely to be a chance match. Real detections of the example photos; no ASTAP needed."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from astropy.wcs import WCS

from astro_id.core import solve
from astro_id.core.stars import detect
from astro_id.imageio import load_gray

EXAMPLES = Path(__file__).parents[1] / "examples"
W, H, EPOCH = 2400, 1600, 2026.0
PLATES = {     # the solved centre (RA, Dec) and CD matrix, distortion left out
    "01-cassiopeia-perseus.jpg": ((59.4525, 67.0014), ((0.00617337, 0.04375061), (-0.04374279, 0.00617482))),
    "02-milky-way-cepheus.jpg": ((11.2639, 66.9803), ((0.03938892, 0.01932815), (-0.01932537, 0.03939476))),
    "05-dawn-jupiter-mars.jpg": ((151.5367, 8.616), ((-0.03786774, 0.02241988), (-0.02241511, -0.0378726))),
}


def plate(centre, cd) -> WCS:
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval, w.wcs.crpix, w.wcs.cd = list(centre), [(W + 1) / 2, (H + 1) / 2], np.array(cd)
    w.pixel_shape = (W, H)
    return w


@pytest.fixture(scope="module")
def stars():
    return {n: detect(load_gray(EXAMPLES / n, 1), sigma=5.0, smooth=1.0, cell=32) for n in PLATES}


def verify(det, wcs) -> solve.Solution:
    sol = solve.Solution(False, width=W, height=H, det=det)
    return solve._verify(sol, [("astap", wcs)], {1.0: det}, {1.0: 3.0}, EPOCH, sol.attempts, lambda default: default)


@pytest.mark.parametrize("name", PLATES)
def test_the_right_plate_is_accepted(stars, name):
    sol = verify(stars[name], plate(*PLATES[name]))
    assert sol.solved and sol.grade == "A", sol.attempts
    assert solve.chance_match(sol.wcs, sol.det, W, H, EPOCH, sol.rms_px) < 1e-50


def _random_plates(n: int, seed: int = 8):
    """Anywhere in the sky, any rotation, the photo's own scale: what a false ASTAP answer looks like."""
    rng = np.random.default_rng(seed)
    scale = 0.0442
    for _ in range(n):
        a = rng.uniform(0, 2 * np.pi)
        yield plate((rng.uniform(0, 360), np.degrees(np.arcsin(rng.uniform(-1, 1)))),
                    scale * np.array([[-np.cos(a), np.sin(a)], [np.sin(a), np.cos(a)]]))


def test_random_plates_are_rejected(stars, monkeypatch):
    chances, real = [], solve.chance_match
    monkeypatch.setattr(solve, "chance_match", lambda *a: chances.append(real(*a)) or chances[-1])
    for name in list(PLATES)[:2]:
        for w in _random_plates(6):
            sol = verify(stars[name], w)
            assert not sol.solved and sol.error == "solution did not verify against catalog", sol.attempts
    assert chances and min(chances) > 100 * solve.CHANCE_MAX    # some did find enough partners: only the test stopped them
