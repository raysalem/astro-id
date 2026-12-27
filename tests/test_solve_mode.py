"""solve_mode: full | fast | coarse_fine (plan 2026-12-15-coarse-fine): settings plumbing and the window detector."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from astro_id import config as cfgmod
from astro_id import pipeline, solve, stars
from astro_id.imageio import ExifInfo
from astro_id.solve import Solution
from conftest import read_cfg


def test_parse_solve_mode():
    assert cfgmod.parse_solve_mode(None) == "full"
    assert cfgmod.parse_solve_mode("FAST") == "fast" and cfgmod.parse_solve_mode("coarse-fine") == "coarse_fine"
    with pytest.raises(ValueError):
        cfgmod.parse_solve_mode("turbo")
    assert cfgmod.SOLVE_MODES == solve.SOLVE_MODES


def test_cli_rejects_bad_solve_mode(tmp_path):
    from astro_id import cli
    with pytest.raises(SystemExit) as e:
        cli.main(["solve", str(tmp_path), "--solve-mode", "turbo"])
    assert e.value.code == 2


def test_solve_mode_from_astro_id_json(tmp_path):
    assert cfgmod.resolve(tmp_path, None, None, None).solve_mode == "full"
    (tmp_path / "astro-id.json").write_text(json.dumps({"solve_mode": "coarse_fine"}))
    assert cfgmod.resolve(tmp_path, None, None, None).solve_mode == "coarse_fine"
    assert cfgmod.resolve(tmp_path, None, None, None, solve_mode_flag="fast").solve_mode == "fast"


def test_session_saves_and_passes_solve_mode(tmp_path):
    from astro_id.session import SessionOptions, _solve_args, save_folder_config
    opts = SessionOptions(solve_mode="coarse_fine")
    save_folder_config([str(tmp_path)], opts)
    assert read_cfg(tmp_path / "astro-id.json")["solve_mode"] == "coarse_fine"
    assert _solve_args(Path("x.jpg"), opts, None, None).solve_mode == "coarse_fine"
    assert _solve_args(Path("x.jpg"), SessionOptions(), None, None).solve_mode is None
    with pytest.raises(ValueError):
        SessionOptions(solve_mode="turbo").validate()


@pytest.mark.parametrize("mode", ["full", "fast", "coarse_fine"])
def test_process_passes_solve_mode(tmp_path, monkeypatch, mode):
    jpg = tmp_path / "a.jpg"
    jpg.write_bytes(b"j")
    seen = {}
    monkeypatch.setattr(pipeline, "read_exif", lambda p: ExifInfo(None, None, None, 6000, 4000, None))

    def fake(path, exif, use_fallback=True, epoch=2026.0, source=None, raw_crop=None, **kw):
        seen.update(kw)
        return Solution(False, error="x")
    monkeypatch.setattr(pipeline, "solve_image", fake)
    pipeline.process(jpg, None, None, None, None, False, False, solve_mode=mode, quality=False)
    assert seen.get("mode", "full") == mode


def _field(h=400, w=600, n=60, seed=1, sigma_psf=1.6):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    img = 100.0 + 0.02 * xx + rng.normal(0, 3.0, (h, w))
    xs, ys = rng.uniform(20, w - 20, n), rng.uniform(20, h - 20, n)
    for x, y, a in zip(xs, ys, rng.uniform(60, 2000, n)):
        img += a * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * sigma_psf ** 2))
    return img.astype(np.float32), xs, ys


@pytest.mark.parametrize("smooth", [1.0, 3.0])
def test_refine_matches_detect_inside_windows(smooth):
    img, xs, ys = _field()
    cell = 64
    full = stars.detect(img, 5.0, smooth, cell=cell)
    bg = stars.background_map(img, cell)

    def bg_at(yy, xx):
        return bg[yy, xx]

    def bg_box(a0, a1, b0, b1):
        return bg[a0:a1, b0:b1]

    noise_s = stars.smoothed_noise(img, bg_box, smooth)
    fine = stars.refine(img, bg_at, xs, ys, 6, smooth, noise_s)
    assert len(fine) >= 0.9 * len(full)
    d = np.hypot(full.x[:, None] - fine.x[None, :], full.y[:, None] - fine.y[None, :])
    j = d.argmin(axis=0)
    assert np.median(d[j, np.arange(len(fine))]) < 0.02          # the same centroids ...
    # ... flux and pixel count (a blob merged with a neighbour outside its window may differ)
    assert np.mean(np.isclose(fine.flux, full.flux[j], rtol=0.05)) >= 0.9
    assert np.mean(np.isclose(fine.npix, full.npix[j], rtol=0.1, atol=2)) >= 0.9
    assert len(set(j.tolist())) >= 0.95 * len(fine)               # each blob once (a faint one at the 3-sigma
    #                                                               window margin can split)


def test_refine_grows_a_window_for_a_large_blob():
    img, xs, ys = _field(n=1)
    yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]]
    img += (3000 * np.exp(-((xx - 300) ** 2 + (yy - 200) ** 2) / (2 * 12.0 ** 2))).astype(np.float32)
    bg = stars.background_map(img, 128)
    fine = stars.refine(img, lambda a, b: bg[a, b], [300.0], [200.0], 4, 1.0,
                        stars.smoothed_noise(img, lambda a0, a1, b0, b1: bg[a0:a1, b0:b1], 1.0))
    k = int(np.argmax(fine.flux))
    assert abs(fine.x[k] - 300) < 0.5 and abs(fine.y[k] - 200) < 0.5 and fine.npix[k] > 400


def test_bin_image_maps_like_load_gray():
    a = np.arange(6 * 8, dtype=np.float32).reshape(6, 8)
    b = solve.bin_image(a, 2)                 # even sides: the mean of 2 x 2 blocks
    assert b.shape == (3, 4) and b[1, 2] == pytest.approx(a[2:4, 4:6].mean())
    assert solve.bin_image(np.zeros((5, 7), np.float32), 2).shape == (2, 3)   # w // k x h // k, as load_gray


def test_coarse_fine_falls_back_on_small_images():
    att: list[str] = []
    ex = ExifInfo(None, None, None, 2400, 1600, None)
    assert solve.solve_coarse_fine(np.zeros((1600, 2400), np.float32), ex, 1, 2026.0, att) is None
    assert "full resolution" in att[-1]


def test_an_error_after_the_plate_solved_is_a_failed_frame(tmp_path, monkeypatch):
    """1.0.1: a MemoryError in identify (after the plate solved) left the frame "solved" with no objects, so Facet
    got plate-solved and no labels. A frame that did not finish is a failed one."""
    from types import SimpleNamespace

    from astro_id import glow, stack
    jpg = tmp_path / "a.jpg"
    jpg.write_bytes(b"j")
    monkeypatch.setattr(pipeline, "read_exif", lambda p: ExifInfo(None, None, None, 6000, 4000, None))
    sol = SimpleNamespace(solved=True, matched=900, attempts=[], det=None, center=(83.0, -5.0), solver="astap",
                          grade="A", rms_px=0.2, width=6000, psf_px=2.0, notes=[], fov_deg=lambda: (80.0, 60.0))
    monkeypatch.setattr(pipeline, "solve_image", lambda *a, **k: sol)
    monkeypatch.setattr(stack, "_center_scale_deg", lambda s: 0.01)
    monkeypatch.setattr(glow, "measure", lambda *a, **k: None)

    def out_of_memory(*a, **k):
        raise MemoryError("Unable to allocate 29.3 MiB")
    monkeypatch.setattr(pipeline, "_date_fit", out_of_memory)
    fr, _ = pipeline.process(jpg, None, None, None, None, False, False, quality=False)
    assert fr["solved"] is False and fr["objects"] == [] and fr["error"].startswith("MemoryError")
