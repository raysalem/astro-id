"""B-E4: photos without a usable focal length, heavily processed frames and narrow fields did not solve.

Causes: without EXIF the engine made one ASTAP attempt at -fov 0 (ASTAP's blind mode searches only 0.3-10
deg fields, and it got the narrow database), and with EXIF it tried one field size only (a cropped copy or
EXIF without a crop factor makes the real field narrower). Processed Milky Way frames left ASTAP's own star
finder with 0 stars. Narrow fields that ASTAP solved were rejected because Hipparcos has too few stars there.
The tests below need no ASTAP; the end-to-end one is skipped when ASTAP and its W08 database are missing.
"""
from __future__ import annotations

import math

import numpy as np
import pytest
from astropy.wcs import WCS
from PIL import Image

from astro_id import data, solve
from astro_id.imageio import ExifInfo, read_exif
from astro_id.stars import Detections


# ---------------------------------------------------------------- database and ladder
def test_database_per_field_guess():
    both = {"w08", "d50"}
    assert solve.pick_database(0.0, both) == "d50"  # blind mode only searches 0.3-10 deg
    assert solve.pick_database(15.0, both) == "d50"
    assert solve.pick_database(21.0, both) == "w08"
    assert solve.pick_database(42.0, {"d50"}) is None  # no wide database: let ASTAP choose
    assert solve.pick_database(5.0, {"w08"}) is None


def test_ladder_without_exif_is_wide_first_and_reaches_telescope_fields():
    lad = solve.fov_ladder(None)
    assert lad == sorted(lad, reverse=True)
    assert lad[0] >= 60 and lad[-1] <= 1.0
    steps = [a / b for a, b in zip(lad, lad[1:])]
    assert max(steps) <= 1.45  # ASTAP accepts a guess within ~0.7-1.4x of the true height


@pytest.mark.parametrize("exif_fov, true_fov", [(25.0, 14.7), (4.8, 1.49), (2.9, 2.9)])
def test_ladder_with_exif_tries_it_first_then_narrower_fields(exif_fov, true_fov):
    lad = solve.fov_ladder(exif_fov)
    assert lad[0] == exif_fov
    assert all(exif_fov / 4 <= f <= exif_fov * 1.5 for f in lad)
    assert any(0.75 * true_fov <= f <= 1.35 * true_fov for f in lad)  # a guess ASTAP accepts


def _dets(xy, flux=None) -> Detections:
    xy = np.asarray(xy, float)
    n = len(xy)
    flux = np.full(n, 100.0) if flux is None else np.asarray(flux, float)
    return Detections(xy[:, 0], xy[:, 1], flux, flux, np.ones(n), 1.0, 0.0)


def test_star_list_image_maps_back_to_full_pixels():
    """Stars drawn into the star-list image land where ``to_full`` says, in full-resolution pixels."""
    rng = np.random.default_rng(1)
    work_w, work_h, R = 1500, 1000, 2.0
    xy = np.c_[rng.uniform(30, work_w - 30, 60), rng.uniform(30, work_h - 30, 60)]
    det = _dets(xy, rng.uniform(50, 500, 60))
    atts = list(solve.ladder_attempts(det, (work_h, work_w), None, int(work_w * R), int(work_h * R)))
    assert [a[2] for a in atts] == list(solve.FOV_LADDER)
    label, img, fov, to_full, _writer = atts[0]
    assert img.shape[0] == solve.STAR_LIST_HEIGHT
    from astro_id.stars import detect

    found = detect(img.astype(np.float32), sigma=5.0, smooth=1.0, cell=64)
    fx, fy = to_full(found.x, found.y)
    truth = det.scaled(R)
    d = np.hypot(fx[None] - truth.x[:, None], fy[None] - truth.y[:, None]).min(axis=1)
    assert d.max() < 1.5  # every drawn star is found where to_full maps it


def test_ladder_needs_enough_stars():
    det = _dets([[10.0 * i, 10.0] for i in range(solve.LADDER_MIN_STARS - 1)])
    assert list(solve.ladder_attempts(det, (1000, 1500), None, 1500, 1000)) == []


def _record_attempts(monkeypatch, scale, det):
    calls = []
    monkeypatch.setattr(solve, "find_astap", lambda: (solve.Path("astap"), None))
    monkeypatch.setattr(solve, "run_astap", lambda fp, fov, *a, **k: calls.append(fov) or None)
    log: list[str] = []
    gray = np.zeros((1000, 1500), np.float32)
    assert solve.solve_with_astap(gray, scale, 1500, 1000, log, det) is None
    return [line.split(" fov=")[0].removeprefix("astap ") for line in log], calls


def test_no_exif_tries_the_ladder_before_the_blind_attempt(monkeypatch):
    rng = np.random.default_rng(2)
    det = _dets(np.c_[rng.uniform(10, 1490, 100), rng.uniform(10, 990, 100)])
    labels, fovs = _record_attempts(monkeypatch, None, det)
    assert labels[-1] == "center-auto" and fovs[-1] == 0.0
    assert labels[:-1] == [f"stars/fov{f:g}" for f in solve.FOV_LADDER]


def test_exif_frames_keep_their_first_attempts_then_ladder(monkeypatch):
    rng = np.random.default_rng(3)
    det = _dets(np.c_[rng.uniform(10, 1490, 100), rng.uniform(10, 990, 100)])
    scale = solve.pixel_scale_deg(ExifInfo(None, 135.0, 135.0, 1500, 1000, 1.0), 1500, 1000)
    labels, fovs = _record_attempts(monkeypatch, scale, det)
    first = [lab for lab in labels if not lab.startswith("stars/")]
    assert first and first[0] == "full" and labels[:len(first)] == first  # prepared attempts unchanged, first
    assert len(labels) > len(first) + 1
    assert fovs[len(first)] == pytest.approx(fovs[0])  # then the ladder, the EXIF guess first
    assert 0.0 not in fovs  # no minute-long blind attempt on frames with a focal length


# ---------------------------------------------------------------- messages
def _star_field(w: int, h: int, n: int, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = rng.normal(30, 2, (h, w))
    yy, xx = np.mgrid[-3:4, -3:4]
    for x, y, a in zip(rng.uniform(5, w - 5, n), rng.uniform(5, h - 5, n), rng.uniform(40, 200, n)):
        x0, y0 = int(x), int(y)
        img[y0 - 3:y0 + 4, x0 - 3:x0 + 4] += a * np.exp(-((xx + x0 - x) ** 2 + (yy + y0 - y) ** 2) / 2.0)
    return img.clip(0, 255).astype(np.uint8)


def test_small_photo_with_many_stars_is_not_told_to_use_a_larger_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(solve, "solve_with_astap", lambda *a: None)
    p = tmp_path / "many.jpg"
    Image.fromarray(_star_field(1800, 1200, 900)).save(p, quality=95)
    sol = solve.solve_image(p, read_exif(p), use_fallback=False)
    assert not sol.solved
    assert sol.error.startswith("no plate solution") and "larger copy" not in sol.error


# ---------------------------------------------------------------- narrow fields
NARROW_CENTER = (148.9, 69.2)  # a 1.5 deg telephoto field: a handful of Hipparcos stars


def _narrow_wcs(w: int, h: int, fov_h: float = 1.5) -> WCS:
    wcs = WCS(naxis=2)
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    wcs.wcs.crval = list(NARROW_CENTER)
    wcs.wcs.crpix = [(w + 1) / 2, (h + 1) / 2]
    s = fov_h / h
    wcs.wcs.cd = np.array([[-s, 0.0], [0.0, s]])
    wcs.pixel_shape = (w, h)
    return wcs


def _narrow_frame(path, w=1600, h=1600, shift=(0.0, 0.0)):
    """Hipparcos stars to V 11 (shifted by ``shift`` px) plus 500 field stars."""
    truth = _narrow_wcs(w, h)
    cat = data.hipparcos()
    ra, dec = cat.at_epoch(2026.0)
    sel = cat.vmag <= 11
    x, y = truth.wcs_world2pix(ra[sel], dec[sel], 0)
    ok = (x > 6) & (y > 6) & (x < w - 7) & (y < h - 7)
    img = _star_field(w, h, 500, seed=5).astype(float)
    yy, xx = np.mgrid[-3:4, -3:4]
    for sx, sy in zip(x[ok] + shift[0], y[ok] + shift[1]):
        x0, y0 = int(round(sx)), int(round(sy))
        img[y0 - 3:y0 + 4, x0 - 3:x0 + 4] += 220 * np.exp(-((xx + x0 - sx) ** 2 + (yy + y0 - sy) ** 2) / 2.0)
    Image.fromarray(img.clip(0, 255).astype(np.uint8)).save(path, quality=95)
    return truth, int(ok.sum())


def test_narrow_field_solution_is_accepted_at_grade_c(tmp_path, monkeypatch):
    p = tmp_path / "narrow.jpg"
    truth, n_hip = _narrow_frame(p)
    assert 3 <= n_hip < solve.NARROW_MAX_CAT
    monkeypatch.setattr(solve, "solve_with_astap", lambda *a: _narrow_wcs(1600, 1600))
    sol = solve.solve_image(p, read_exif(p), use_fallback=False, epoch=2026.0)
    assert sol.solved, (sol.error, sol.attempts)
    assert sol.grade == "C" and sol.matched >= 3
    assert any(a.startswith("narrow field:") for a in sol.attempts)


def test_narrow_field_solution_off_the_stars_is_rejected(tmp_path, monkeypatch):
    p = tmp_path / "narrow-off.jpg"
    _narrow_frame(p, shift=(60.0, -45.0))  # the claimed solution misses every catalog star
    monkeypatch.setattr(solve, "solve_with_astap", lambda *a: _narrow_wcs(1600, 1600))
    sol = solve.solve_image(p, read_exif(p), use_fallback=False, epoch=2026.0)
    assert not sol.solved
    assert sol.error == "solution did not verify against catalog"


def test_wide_field_is_never_taken_by_the_narrow_check():
    wide = _narrow_wcs(1600, 1600, fov_h=20.0)
    assert solve.narrow_field_check(wide, _dets([[1.0, 1.0]]), 1600, 1600, 2026.0, 3.0, []) is None


# ---------------------------------------------------------------- end to end with ASTAP (skipped without it)
def _astap_w08() -> bool:
    exe, db = solve.find_astap()
    return exe is not None and "w08" in solve.available_databases(db)


@pytest.mark.skipif(not _astap_w08(), reason="ASTAP with the W08 database is not installed")
def test_wide_frame_without_exif_solves_with_astap(tmp_path):
    """A ~25 deg frame with no focal length in EXIF (as web copies are): the old single blind attempt
    could not solve it (blind mode stops at 10 deg); the ladder does."""
    W, H = 2400, 1600
    s = 25.0 / H
    wcs = WCS(naxis=2)
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    wcs.wcs.crval = [60.0, 22.0]
    wcs.wcs.crpix = [(W + 1) / 2, (H + 1) / 2]
    a = math.radians(10.0)
    wcs.wcs.cd = np.array([[-math.cos(a), math.sin(a)], [math.sin(a), math.cos(a)]]) * s
    cat = data.hipparcos()
    ra, dec = cat.at_epoch(2026.0)
    sel = cat.vmag < 8.5
    x, y = wcs.wcs_world2pix(ra[sel], dec[sel], 0)
    m = cat.vmag[sel]
    ok = np.isfinite(x) & (x > 4) & (y > 4) & (x < W - 5) & (y < H - 5)
    img = np.random.default_rng(4).normal(25, 2.0, (H, W))
    yy, xx = np.mgrid[-3:4, -3:4]
    for sx, sy, mag in zip(x[ok], y[ok], m[ok]):
        x0, y0 = int(round(sx)), int(round(sy))
        img[y0 - 3:y0 + 4, x0 - 3:x0 + 4] += min(220.0, 60 * 10 ** (-0.4 * (mag - 7.0))) * np.exp(
            -((xx + x0 - sx) ** 2 + (yy + y0 - sy) ** 2) / (2 * 0.9 ** 2))
    p = tmp_path / "noexif.jpg"
    Image.fromarray(img.clip(0, 255).astype(np.uint8)).save(p, quality=92)
    ex = read_exif(p)
    assert not ex.focal_mm and not ex.focal35_mm
    sol = solve.solve_image(p, ex, use_fallback=False, epoch=2026.0)
    assert sol.solved, sol.attempts
    c = wcs.pixel_to_world((W - 1) / 2, (H - 1) / 2)
    ra0, dec0 = sol.center
    assert math.hypot((ra0 - c.ra.deg) * math.cos(math.radians(dec0)), dec0 - c.dec.deg) < 0.2
    assert not any(a.startswith("astap center-auto") for a in sol.attempts)  # solved before the blind try


def _fake_catalog(monkeypatch, n: int):
    """``n`` catalog stars in view (at fixed spots), whatever the magnitude limit."""
    xy = np.array([[400.0, 400.0], [1200.0, 500.0], [800.0, 1100.0], [300.0, 1300.0], [1300.0, 1300.0]])[:n]
    monkeypatch.setattr(solve, "_catalog_in_view",
                        lambda w, width, height, mag_max, epoch, pad=0.0: (np.arange(n), xy[:, 0], xy[:, 1]))
    return xy


@pytest.mark.parametrize("n11", [0, 1, 2])
def test_narrow_field_with_fewer_than_three_catalog_stars_is_never_accepted(monkeypatch, n11):
    """Review F1: with 0-2 Hipparcos stars to V 11 in view there is nothing to check, so ASTAP's word is not
    enough, even when every one of them sits on a detection."""
    xy = _fake_catalog(monkeypatch, n11)
    det = _dets(np.r_[xy, [[50.0, 50.0]] * 60] if n11 else [[50.0, 50.0]] * 60)
    log: list[str] = []
    assert solve.narrow_field_check(_narrow_wcs(1600, 1600), det, 1600, 1600, 2026.0, 3.0, log) is None
    assert "need 3 to check" in log[-1]


def test_narrow_field_with_three_matched_catalog_stars_is_accepted(monkeypatch):
    xy = _fake_catalog(monkeypatch, 3)
    det = _dets(np.r_[xy + 1.0, np.random.default_rng(6).uniform(0, 1600, (60, 2))])
    res = solve.narrow_field_check(_narrow_wcs(1600, 1600), det, 1600, 1600, 2026.0, 3.0, [])
    assert res is not None and len(res[0]) == 3


def test_narrow_field_check_bounds_the_joint_chance_of_a_false_accept(monkeypatch):
    """Review F2: when the match circles are so large that random detections would fill them, three matches
    prove nothing (binomial tail over the catalog stars above NARROW_MAX_FALSE)."""
    xy = _fake_catalog(monkeypatch, 3)
    det = _dets(np.r_[xy, np.random.default_rng(7).uniform(0, 1600, (60, 2))])
    log: list[str] = []
    assert solve.narrow_field_check(_narrow_wcs(1600, 1600), det, 1600, 1600, 2026.0, 150.0, log) is None
    assert "false-accept" in log[-1]


def _astap_d50() -> bool:
    exe, db = solve.find_astap()
    return exe is not None and "d50" in solve.available_databases(db)


@pytest.mark.skipif(not _astap_d50(), reason="ASTAP with the D50 database is not installed")
def test_no_exif_frame_the_blind_attempt_solved_keeps_its_grade_and_matches(tmp_path, monkeypatch):
    """Review F3: frames without EXIF now try the ladder before the blind attempt. A frame the blind attempt
    alone solves (field under 10 deg) must end with the same grade and matched count either way."""
    W, H = 2400, 1600
    s = 8.0 / H
    wcs = WCS(naxis=2)
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    wcs.wcs.crval = [83.8, -2.0]
    wcs.wcs.crpix = [(W + 1) / 2, (H + 1) / 2]
    wcs.wcs.cd = np.array([[-s, 0.0], [0.0, s]])
    cat = data.hipparcos()
    ra, dec = cat.at_epoch(2026.0)
    sel = cat.vmag < 11
    x, y = wcs.wcs_world2pix(ra[sel], dec[sel], 0)
    m = cat.vmag[sel]
    ok = np.isfinite(x) & (x > 4) & (y > 4) & (x < W - 5) & (y < H - 5)
    img = np.random.default_rng(8).normal(25, 2.0, (H, W))
    yy, xx = np.mgrid[-3:4, -3:4]
    for sx, sy, mag in zip(x[ok], y[ok], m[ok]):
        x0, y0 = int(round(sx)), int(round(sy))
        img[y0 - 3:y0 + 4, x0 - 3:x0 + 4] += min(220.0, 40 * 10 ** (-0.4 * (mag - 9.0))) * np.exp(
            -((xx + x0 - sx) ** 2 + (yy + y0 - sy) ** 2) / (2 * 1.0 ** 2))
    p = tmp_path / "noexif-narrow.jpg"
    Image.fromarray(img.clip(0, 255).astype(np.uint8)).save(p, quality=92)
    ex = read_exif(p)
    new = solve.solve_image(p, ex, use_fallback=False, epoch=2026.0)
    monkeypatch.setattr(solve, "ladder_attempts", lambda *a, **k: iter(()))  # the base commit: blind only
    base = solve.solve_image(p, ex, use_fallback=False, epoch=2026.0)
    assert base.solved, base.attempts
    assert new.solved, new.attempts
    assert (new.grade, new.matched) == (base.grade, base.matched)
