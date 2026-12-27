"""PhotoStack on made-up star fields: lining up, averaging, culling, trails, output."""
from __future__ import annotations

import io
import math
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.io import fits
from astropy.wcs import WCS
from PIL import Image
from scipy import ndimage as ndi

from astro_id import combine, imageio
from astro_id.combine import PhotoStack
from astro_id.core.solve import Solution

W, H = 1500, 1000
RNG = np.random.default_rng(8)
STARS = np.c_[RNG.uniform(-150, W + 150, 520), RNG.uniform(-150, H + 150, 520)]
FLUX = 60 * 10 ** RNG.uniform(0, 1.0, 520)


def moved(xy, dx=0.0, dy=0.0, turn=0.0, bend=0.0):
    """Drift, field rotation, and a cubic bend that grows to ``bend`` px at the edge, as a wide lens makes."""
    a, u = math.radians(turn), (xy - (W / 2, H / 2))
    u = u @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
    r2 = (u ** 2).sum(axis=1, keepdims=True) / (W / 2) ** 2
    return u + (W / 2, H / 2) + (dx, dy) + u / (W / 2) * r2 * bend


def picture(seed=0, sigma=1.4, sky=40.0, slope=0.0, noise=3.0, stars=STARS, flux=FLUX, trail=None, eight_bit=True, **move):
    img = np.zeros((H, W), np.float32)
    for (x, y), f in zip(moved(stars, **move), flux):
        n = int(5 * sigma) + 1
        x0, y0 = int(x) - n, int(y) - n
        if x0 < 0 or y0 < 0 or x0 + 2 * n >= W or y0 + 2 * n >= H:
            continue
        yy, xx = np.mgrid[y0:y0 + 2 * n, x0:x0 + 2 * n]
        img[y0:y0 + 2 * n, x0:x0 + 2 * n] += f * (1.4 / sigma) ** 2 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / 2 / sigma ** 2)
    if trail is not None:
        img[trail:trail + 3] += 90
    img += sky + slope * np.linspace(-1, 1, W) + np.random.default_rng(seed).normal(0, noise, (H, W))
    img = np.clip(img, 0, 255)
    return np.repeat((img.astype(np.uint8) if eight_bit else img)[..., None], 3, axis=2)


@pytest.fixture
def save(tmp_path):
    def save(name, **how):
        path = tmp_path / f"{name}.png"
        Image.fromarray(picture(**how)).save(path, compress_level=1)
        return path
    return save


def stacked(paths, **kw):
    s = PhotoStack(**kw)
    for n, p in enumerate(paths):
        s.add(n, p)
    return s


def test_drift_rotation_and_lens_bend_are_followed_and_noise_falls(save):
    s = stacked([save(n, seed=n, dx=9 * n, dy=-5 * n, turn=0.12 * n, bend=1.5 * n) for n in range(6)])
    assert [v.used for v in s.verdicts().values()] == [True] * 6
    one, all_ = combine._LINEAR[picture(seed=0)], s.linear()
    inner = np.s_[100:-100, 100:-100]
    assert combine._noise(all_[inner]) < 0.6 * combine._noise(one[inner])
    truth = combine._LINEAR[picture(noise=0.0)]
    bright = ndi.maximum_filter(truth[..., 0], 5)[inner] > 0.05     # the stars are where the reference has them
    assert np.corrcoef(all_[inner][bright][:, 0], truth[inner][bright][:, 0])[0, 1] > 0.97


def test_blurred_trailed_clouded_and_foreign_photos_are_left_out_with_a_reason(save, tmp_path):
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"not a photo")
    other = np.random.default_rng(99).uniform((0, 0), (W, H), STARS.shape)
    paths = [save(n, seed=n, dx=4 * n) for n in range(4)]
    paths += [save("blurred", sigma=5.0), broken, save("cloud", stars=STARS[:60], flux=FLUX[:60]), save("elsewhere", stars=other)]
    v = stacked(paths).verdicts()
    assert [v[n].used for n in range(8)] == [True] * 4 + [False] * 4
    assert "Out of focus" in v[4].reason and "could not be read" in v[5].reason
    assert "Too few stars" in v[6].reason and "lined up" in v[7].reason


def test_a_choice_wins_over_the_rules_and_can_be_taken_back(save):
    s = stacked([save(n, seed=n) for n in range(3)] + [save("blurred", sigma=3.0)])
    assert not s.verdicts()[3].used
    before = s.linear()
    s.choose(3, True)
    assert s.verdicts()[3].used and s.used == 4 and "by choice" in s.verdicts()[3].reason
    s.choose(3, None)
    s.choose(0, False)
    s.choose(0, None)
    assert s.used == 3
    np.testing.assert_allclose(s.linear(), before, atol=2e-5)


def test_finish_removes_a_trail_and_leaves_the_stars(save):
    s = stacked([save(n, seed=n, dx=3 * n, trail=400 if n == 2 else None) for n in range(6)])
    rows, rest = np.s_[399:404, 50:-50], np.s_[300:380, 50:-50]
    assert s.linear()[rows].mean() > 1.3 * np.median(s.linear()[rest])
    peak = s.linear().max()
    s.finish()
    assert np.median(s.linear()[rows]) < 1.05 * np.median(s.linear()[rest])
    assert s.linear().max() > 0.95 * peak


def test_sky_level_and_slope_follow_the_reference(save):
    s = stacked([save(0), save(1, seed=1, sky=70, slope=12), save(2, seed=2, sky=55, slope=-10)])
    assert s.used == 3
    ref = combine._cells(combine._LINEAR[picture()])
    assert np.abs(combine._cells(s.linear()) - ref).max() < 0.15 * ref.mean()


def test_the_reference_is_the_first_sharp_photo_and_earlier_ones_join(save, monkeypatch):
    s, sharp = PhotoStack(), combine._sharp
    monkeypatch.setattr(combine, "_sharp", lambda p: p.path.stem != "early" and sharp(p))      # usable, not a reference
    s.add(0, save("early", dx=-7))
    assert s.reference is None and s.picture() is None and s.linear() is None and not s.verdicts()[0].used
    s.add(1, save(1))
    assert s.reference == 1 and s.used == 2


def test_three_photos_with_the_same_wide_stars_are_enough_for_a_live_stack(save):
    paths = [save(n, seed=n, sigma=5.0, flux=FLUX * 6, stars=STARS[:200], dx=3 * n) for n in range(3)]
    s = stacked(paths[:2])
    assert s.reference is None
    s.add(2, paths[2])
    assert s.used == 3


def test_a_sparse_field_is_not_taken_for_cloud(save):
    few = np.c_[np.random.default_rng(4).uniform(60, W - 60, 45), np.random.default_rng(5).uniform(60, H - 60, 45)]
    s = stacked([save(n, seed=n, stars=few, flux=np.full(45, 150.0), dx=2 * n) for n in range(4)])
    assert s.used == 4, s.verdicts()


def lit_tree(seed):
    """150 bright points in the left third that are somewhere else in every photo: leaves in a lamp's light and wind."""
    rng = np.random.default_rng(1000 + seed)
    return np.r_[STARS, np.c_[rng.uniform(20, W / 3 - 20, 150), rng.uniform(20, H - 20, 150)]], np.r_[FLUX, np.full(150, 700.0)]


def test_a_lit_tree_with_most_of_the_brightest_points_does_not_refuse_the_sky(save):
    def photo(n, **how):
        stars, flux = lit_tree(n)
        return save(n, seed=n, stars=stars, flux=flux, turn=0.1 * n, dx=4 * n, **how)
    assert [v.used for v in stacked([photo(n) for n in range(4)]).verdicts().values()] == [True] * 4


def test_a_lit_tree_does_not_bring_in_another_sky(save):
    (stars, flux), (leaves, _) = lit_tree(0), lit_tree(1)
    other = np.r_[np.random.default_rng(99).uniform((0, 0), (W, H), STARS.shape), leaves[len(STARS):]]
    v = stacked([save(0, stars=stars, flux=flux), save(1, seed=1, stars=other, flux=flux, dx=6)]).verdicts()
    assert not v[1].used and "lined up" in v[1].reason


def test_lamps_that_stand_still_are_not_taken_for_the_stars(save):
    """110 lamps in the lower third, and the sky moves 25 px a photo."""
    rng = np.random.default_rng(6)
    lamps = np.c_[rng.uniform(20, W - 20, 110), rng.uniform(H * 0.68, H - 20, 110)]
    sky = STARS[STARS[:, 1] < H * 0.66]
    paths = []
    for n in range(5):
        both = np.r_[sky + (25.0 * n, 0), lamps]
        paths.append(save(n, seed=n, stars=both, flux=np.r_[FLUX[:len(sky)], np.full(110, 200.0)]))
    s = stacked(paths)
    for n in range(1, 5):
        if s.verdicts()[n].used:
            shift = s._at(s._photos[n].coef, np.array([[W / 2, H / 3]])) - (W / 2, H / 3)
            np.testing.assert_allclose(shift, [[25.0 * n, 0]], atol=1.0)
    assert s.used >= 4


def test_no_crumbs_where_only_removed_photos_were(save):
    s = stacked([save(n, seed=n, dx=40 * n, noise=2 + n) for n in range(6)])
    assert s.used == 6
    for n in (0, 1, 2):
        s.choose(n, False)
    s.finish()
    light = s.linear()
    assert light.min() > -0.05 and light.max() < 1.05
    assert not light[:, :100].any() or np.median(light[:, :100]) < 0.1


def test_no_solve_where_it_cannot_help(save):
    asked = []

    def solve(path, cancel):
        asked.append(path.stem)
        return plate() if path.stem == "0" else None
    cloud = save("cloud", stars=STARS[:12], flux=FLUX[:12])
    stacked([save(0), save(1, seed=1), cloud], solve=solve)
    assert asked == ["0"]                                 # the rules leave the cloud out already
    asked.clear()
    other = np.random.default_rng(99).uniform((0, 0), (W, H), STARS.shape)
    stacked([save("unsolved"), save("elsewhere", stars=other)], solve=solve)
    assert asked == ["unsolved"]                          # nothing to compare a second solution with


def test_one_error_costs_one_photo_only(save, monkeypatch, tmp_path):
    s, line_up = stacked([save(n, seed=n) for n in range(3)]), PhotoStack._line_up
    monkeypatch.setattr(PhotoStack, "_line_up", lambda *a: 1 / 0)
    s.add(3, save(3, seed=3))
    monkeypatch.setattr(PhotoStack, "_line_up", line_up)
    s.add(4, save(4, seed=4))
    assert not s.verdicts()[3].used and not s.verdicts()[3].usable and s.used == 4
    assert len(s.save(tmp_path, "x")) == 2


def test_a_photo_that_cannot_be_used_says_so(save):
    other = np.random.default_rng(99).uniform((0, 0), (W, H), STARS.shape)
    s = stacked([save(0), save("elsewhere", stars=other)])
    assert s.verdicts()[1].usable                         # not tried with a solver yet
    s.choose(1, True)
    assert not s.verdicts()[1].used and not s.verdicts()[1].usable


def test_a_reference_that_was_not_solved_in_time_is_asked_for_again(save):
    answers = [None, plate()]
    s = stacked([save(0), save(1, seed=1)], solve=lambda *a: answers.pop(0))
    assert s.reference_solution is None
    s.finish()
    assert s.reference_solution is not None


def test_the_last_pass_keeps_clean_photos_whole(save):
    s = stacked([save(n, seed=n) for n in range(4)])
    s.finish()
    assert s._clean[1].sum() > 0.985 * s._weight.sum()


def test_without_a_sound_photo_finish_still_makes_a_picture(save):
    s = stacked([save(n, seed=n, stars=STARS[:140], flux=FLUX[:140] * 3, sigma=2.2 + n / 5) for n in range(2)])
    s.finish()
    assert s.reference is not None and s.picture()


def plate(dx=0.0, dy=0.0):
    w = WCS(naxis=2)
    w.wcs.ctype, w.wcs.crval, w.wcs.crpix = ["RA---TAN", "DEC--TAN"], [57, 24], [W / 2 + 1 + dx, H / 2 + 1 + dy]
    w.wcs.cd = np.array([[-0.01, 0], [0, 0.01]])
    return Solution(solved=True, wcs=w, width=W, height=H)


def test_a_big_jump_is_lined_up_by_the_plates_and_only_then_solved(save):
    asked = []

    def solve(path, cancel):
        asked.append(path.stem)
        return plate(520, 90) if path.stem == "far" else plate()
    paths = [save("first"), save("near", seed=1, dx=6), save("far", seed=2, dx=520, dy=90)]
    s = stacked(paths, solve=solve)
    assert asked == ["first", "far"] and s.verdicts()[2].used
    assert s.reference_solution is s.solution(0) and s.solution(1) is None


def test_saved_files_keep_the_sky_coordinates_and_replace_nothing(save, tmp_path):
    s = stacked([save(0), save(1, seed=1, dx=5)], solve=lambda *a: plate())
    first, again = s.save(tmp_path / "out", "M45"), s.save(tmp_path / "out", "M45")
    assert [p.name for p in first + again] == ["M45.jpg", "M45.fits", "M45-1.jpg", "M45-1.fits"]
    head, data = fits.getheader(first[1]), fits.getdata(first[1])
    assert data.shape == (3, H, W) and data.dtype.kind == "f" and head["NCOMBINE"] == 2
    np.testing.assert_allclose(WCS(head, naxis=2).all_pix2world([[10, 20]], 0), plate().wcs.all_pix2world([[10, 20]], 0))
    assert Image.open(first[0]).size == (W, H)
    assert Image.open(io.BytesIO(s.picture())).size == (W // 2, H // 2)


def test_a_smaller_picture_has_the_same_sky():
    from astropy.wcs import Sip

    sol = plate().wcs
    a, b = np.zeros((4, 4)), np.zeros((4, 4))
    a[2, 0], b[0, 3] = 2e-6, 3e-9
    sol.sip = Sip(a, b, None, None, sol.wcs.crpix)
    sol.wcs.ctype = ["RA---TAN-SIP", "DEC--TAN-SIP"]
    half = WCS(combine._header(sol, 2))
    full = np.array([[3.0, 9.0], [1401.0, 803.0]])
    np.testing.assert_allclose(half.all_pix2world((full + 0.5) / 2 - 0.5, 0), sol.all_pix2world(full, 0), atol=1e-9)


def test_cancel_stops_early_and_what_is_there_can_be_saved(save, tmp_path):
    s, stop = stacked([save(n, seed=n) for n in range(4)]), Event()
    stop.set()
    s.add(4, save(4), stop)
    s.finish(stop)
    assert s.used == 4 and len(s.save(tmp_path, "part")) == 2


def test_another_picture_size_is_left_out(save, tmp_path):
    small = tmp_path / "small.png"
    Image.fromarray(picture()[:800]).save(small)
    assert "Another picture size" in stacked([save(0), small]).verdicts()[1].reason


def test_command_line(save, tmp_path, capsys):
    paths = [str(save(n, seed=n, dx=3 * n)) for n in range(2)]
    assert combine.main([*paths, "--out", str(tmp_path / "o"), "--name", "x", "--no-solve"]) == 0
    assert (tmp_path / "o" / "x.jpg").exists() and "2 of 2 photos used" in capsys.readouterr().out
    assert combine.main([str(tmp_path / "missing.jpg"), "--out", str(tmp_path), "--no-solve"]) == 1


def test_a_slow_choice_can_be_stopped(save):
    stop = Event()
    other = np.random.default_rng(99).uniform((0, 0), (W, H), STARS.shape)
    s = stacked([save(0), save(1, seed=1), save("elsewhere", stars=other)])
    s._solve = lambda path, cancel: stop.set()
    s.choose(2, True, stop)
    assert s.used == 2 and s.verdicts()[2].usable         # not proven useless, only stopped


def test_an_interrupted_last_pass_can_be_done_again(save, monkeypatch):
    s = stacked([save(n, seed=n, sigma=5.0 + n * 0.9, flux=FLUX * 6, stars=STARS[:200], dx=3 * n) for n in range(3)])
    assert s.reference is None
    stop, read = Event(), s._read

    def read_and_stop(p):
        stop.set()
        return read(p)
    monkeypatch.setattr(s, "_read", read_and_stop)
    s.finish(stop)
    monkeypatch.setattr(s, "_read", read)
    s.finish()
    assert not any("Waiting" in v.reason for v in s.verdicts().values()) and all(p.coef is not None for p in s._photos.values())


@pytest.mark.parametrize("lamps", [0, 160])
def test_a_strip_of_sky_over_dark_or_lit_ground(save, lamps):
    rng = np.random.default_rng(7)
    sky = np.c_[rng.uniform(-150, W + 150, 260), rng.uniform(15, H * 0.32, 260)]
    ground = np.c_[rng.uniform(20, W - 20, lamps), rng.uniform(H * 0.5, H - 20, lamps)]
    flux = np.r_[FLUX[:260], np.full(lamps, 200.0)]
    s = stacked([save(n, seed=n, stars=np.r_[sky + (7.0 * n, 0), ground], flux=flux) for n in range(6)])
    for n in range(1, 6):
        if s.verdicts()[n].used:
            shift = s._at(s._photos[n].coef, np.array([[W / 2, H / 6]])) - (W / 2, H / 6)
            np.testing.assert_allclose(shift, [[7.0 * n, 0]], atol=1.0)
    assert s.used >= 5, s.verdicts()


def test_one_bad_early_photo_does_not_hold_back_a_telescope(save):
    soft = dict(flux=FLUX * 6, stars=STARS[:200])
    s = stacked([save("worse", sigma=9.0, **soft)] + [save(n, seed=n, sigma=5.0, dx=2 * n, **soft) for n in range(3)])
    assert s.used == 3 and not s.verdicts()[0].used


def test_stars_without_a_width_still_make_a_stack_in_the_end(save):
    s = stacked([save(n, seed=n, dx=2 * n) for n in range(2)])
    s = PhotoStack()
    quality = s._quality
    s._quality = lambda *a: {**quality(*a), "fwhm_px": None, "elongation": None}
    for n in range(2):
        s.add(n, save(f"s{n}", seed=n, dx=2 * n))
    assert s.used == 0
    s.finish()
    assert s.used == 2
    empty = stacked([save("empty", stars=STARS[:3], flux=FLUX[:3])])
    empty.finish()
    assert "Waiting" not in empty.verdicts()[0].reason


def test_a_solver_that_ran_out_of_time_is_asked_twice_and_not_more(save):
    asked = []

    def solve(path, cancel):
        asked.append(path.stem)
        return plate() if path.stem == "first" else None
    other = np.random.default_rng(99).uniform((0, 0), (W, H), STARS.shape)
    s = stacked([save("first"), save("elsewhere", stars=other)], solve=solve)
    assert s.verdicts()[1].usable
    s.choose(1, True)
    assert not s.verdicts()[1].usable
    s.choose(1, True)
    assert asked == ["first", "elsewhere", "elsewhere"]


def test_faint_stars_that_go_evenly_do_not_refuse_a_photo_that_hardly_moved(save):
    """In real photos 39-43 % of the reference's faint stars are not found again, however well lined up."""
    faint = np.argsort(-FLUX)[150:]
    keep = np.ones(len(STARS), bool)
    keep[np.random.default_rng(11).choice(faint, int(0.65 * len(faint)), replace=False)] = False
    paths = [save(0)] + [save(n, seed=n, stars=STARS[keep], flux=FLUX[keep], dx=0.5 * n) for n in range(1, 4)]
    s = stacked(paths)
    ref, p = s._photos[0], s._photos[1]
    gone = np.isinf(combine.cKDTree(p.xy).query(ref.xy, distance_upper_bound=combine.STILL)[0])
    assert gone.mean() > 0.42                                  # more than the old limit of 0.4 of all
    assert s.used == 4, s.verdicts()
    for n in range(1, 4):
        shift = s._at(s._photos[n].coef, np.array([[W / 2, H / 2]])) - (W / 2, H / 2)
        np.testing.assert_allclose(shift, [[0.5 * n, 0]], atol=0.3)


def test_lamps_matched_while_the_sky_is_lost_are_refused(save):
    """The lamps fill the lower two thirds and stand still; the sky above is another one: whole ninths where every star
    has gone. Matching on the lamps would be a wrong line-up."""
    rng = np.random.default_rng(12)
    lamps = np.c_[rng.uniform(20, W - 20, 240), rng.uniform(H * 0.36, H - 20, 240)]
    sky = np.c_[rng.uniform(0, W, 200), rng.uniform(15, H * 0.3, 200)]
    other = np.c_[rng.uniform(0, W, 200), rng.uniform(15, H * 0.3, 200)]
    flux = np.r_[np.full(240, 200.0), FLUX[:200]]
    s = stacked([save(0, stars=np.r_[lamps, sky], flux=flux), save(1, seed=1, stars=np.r_[lamps, other], flux=flux)])
    assert not s.verdicts()[1].used, s.verdicts()


def test_false_detections_on_dark_ground_do_not_refuse_a_strip_of_sky(save):
    """Sky in the top third only; the ground shows faint specks of noise, other ones in every photo."""
    rng = np.random.default_rng(7)
    sky = np.c_[rng.uniform(-150, W + 150, 260), rng.uniform(15, H * 0.32, 260)]
    paths = []
    for n in range(6):
        g = np.random.default_rng(100 + n)       # 12 in each ninth of the ground: about a seventh of a sky ninth
        specks = np.concatenate([np.c_[g.uniform(c * W / 3 + 20, (c + 1) * W / 3 - 20, 12),
                                       g.uniform(r * H / 3 + 20, (r + 1) * H / 3 - 20, 12)] for c in range(3) for r in (1, 2)])
        paths.append(save(n, seed=n, stars=np.r_[sky + (7.0 * n, 0), specks], flux=np.r_[FLUX[:260], np.full(72, 80.0)]))
    s = stacked(paths)
    assert s.used == 6, s.verdicts()


@pytest.mark.parametrize("counts, filled", [
    ([60, 65, 70, 15, 15, 15, 15, 15, 15], 3),     # a strip of sky; specks on the ground do not count
    ([60, 65, 70, 30, 30, 30, 0, 0, 0], 6),        # thinner sky lower down still counts
    ([8, 8, 8, 4, 4, 4, 0, 0, 0], 3),              # a sparse field: under 5 points is not a part with stars
    ([8, 8, 8, 5, 5, 0, 0, 0, 0], 5),
])
def test_which_ninths_have_stars(counts, filled):
    assert len(combine._filled(np.repeat(np.arange(9), counts))) == filled


# ---- RAW ------------------------------------------------------------------------------------------------------------

EDGE_X, EDGE_Y = 32, 20      # decoded pixels around the camera's JPEG frame


def linear16(srgb):
    v = np.asarray(srgb, float) / 255
    return np.round(65535 * np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)).astype(np.uint16)


class FakeRaw:
    """rawpy as LibRaw behaves: the decoded area is larger than the JPEG frame, half size is the mean of 2 x 2. The file
    holds the camera's colours; ``to_srgb`` makes sRGB of them."""
    to_srgb = np.eye(3)

    def __init__(self, path):
        with open(path, "rb") as f:
            self.rgb = np.load(f)
        h, w = self.rgb.shape[:2]
        self.sizes = SimpleNamespace(iwidth=w, iheight=h, crop_width=w - 2 * EDGE_X, crop_height=h - 2 * EDGE_Y, flip=6)
        self.raw_image_visible, self.white_level = self.rgb[..., 1], 65535
        self.other = SimpleNamespace(focal_length=20.0)
        self.color_matrix = np.zeros((3, 4))              # as for a Sony: the file has none, LibRaw's table has it
        self.rgb_xyz_matrix = np.r_[2.0 * np.linalg.inv(self.to_srgb) @ np.linalg.inv(imageio._XYZ_OF_SRGB), np.zeros((1, 3))]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def postprocess(self, half_size, output_color=None, **kw):
        assert kw == dict(use_camera_wb=True, no_auto_bright=True, output_bps=16, gamma=(1, 1), user_flip=0,
                          adjust_maximum_thr=0.0)
        h, w = self.rgb.shape[:2]
        rgb = self.rgb.reshape(h // 2, 2, w // 2, 2, 3).mean(axis=(1, 3)).astype(np.uint16) if half_size else self.rgb
        if output_color is None and not np.array_equal(self.to_srgb, np.eye(3)):
            rgb = np.clip(np.round(rgb @ self.to_srgb.T), 0, 65535).astype(np.uint16)
        return rgb


@pytest.fixture
def raw(tmp_path, monkeypatch):
    import rawpy

    monkeypatch.setattr(rawpy, "imread", FakeRaw)

    def raw(name, light=None, **how):
        light = linear16(picture(eight_bit=False, **how)) if light is None else light
        area = np.random.default_rng(1).integers(0, 9000, (light.shape[0] + 2 * EDGE_Y, light.shape[1] + 2 * EDGE_X, 3), np.uint16)
        area[EDGE_Y:-EDGE_Y, EDGE_X:-EDGE_X] = light
        path = tmp_path / f"{name}.arw"
        with open(path, "wb") as f:
            np.save(f, area)
        return path
    return raw


def test_raw_photos_line_up_and_the_file_says_it_is_raw(raw, save, tmp_path):
    s = stacked([raw(n, seed=n, dx=9 * n, dy=-5 * n, turn=0.12 * n) for n in range(5)])
    assert s.used == 5, s.verdicts()
    s.finish()
    inner = np.s_[100:-100, 100:-100]
    truth = linear16(picture(noise=0.0, eight_bit=False))[inner] / 65535
    bright = ndi.maximum_filter(truth[..., 0], 5) > 0.05
    assert np.corrcoef(s.linear()[inner][bright][:, 0], truth[bright][:, 0])[0, 1] > 0.97
    comment = str(fits.getheader(s.save(tmp_path / "o", "raw")[1])["COMMENT"])
    assert "RAW" in comment and "JPEG" not in comment
    assert "JPEG" in str(fits.getheader(stacked([save(0)]).save(tmp_path / "o", "jpeg")[1])["COMMENT"])


@pytest.mark.parametrize("edge", [4800, 800, 500])        # as it is, halved, a third (which half size cannot give)
def test_raw_has_the_pixels_of_its_jpeg_twin(raw, tmp_path, monkeypatch, edge):
    monkeypatch.setattr(combine, "MAX_EDGE", edge)
    rows = 996                                            # divides by 2 and 3: a JPEG is else squeezed by under a pixel
    Image.fromarray(picture()[:rows]).save(tmp_path / "x.png")
    a, b = combine._Photo(raw("x", linear16(picture(eight_bit=False)[:rows]))), combine._Photo(tmp_path / "x.png")
    (rgb, gray, reduce), (rgb8, gray8, reduce8) = PhotoStack()._read(a), PhotoStack()._read(b)
    assert a.size == b.size == (W, rows) and reduce == reduce8 and rgb.shape == rgb8.shape and rgb.dtype == np.uint16
    (xy, _), (xy8, _) = PhotoStack._stars(gray), PhotoStack._stars(gray8)
    d, i = combine.cKDTree(xy8).query(xy[:100], distance_upper_bound=1.0)
    assert np.isfinite(d).mean() > 0.9
    assert np.abs(np.median(xy[:100][np.isfinite(d)] - xy8[i[np.isfinite(d)]], axis=0)).max() < 0.05


def test_raw_light_is_proportional_and_keeps_steps_that_eight_bits_lose(raw):
    rng = np.random.default_rng(3)
    base = linear16(picture(noise=0.0, eight_bit=False)).astype(float)
    step = np.zeros_like(base)
    step[400:600, 600:900] = 65535 * 0.0007               # sky 40 -> 41 in 8 bits is 0.0009
    assert np.diff(combine._LINEAR[40:42])[0] > 0.0007
    s = stacked([raw(n, np.clip(base + step + rng.normal(0, 60, base.shape), 0, 65535).astype(np.uint16)) for n in range(4)])
    assert s.used == 4, s.verdicts()
    np.testing.assert_allclose(s.linear()[400:600, 600:900].mean() - base[400:600, 600:900].mean() / 65535, 0.0007, atol=5e-5)
    ramp = np.linspace(0, 65535, 1000).astype(np.uint16)
    np.testing.assert_allclose(combine._light(ramp), ramp / 65535, atol=1e-6)


def test_gray_of_raw_is_the_usual_scale():
    v = np.arange(256)
    np.testing.assert_allclose(combine._ENCODED[linear16(v)], v, atol=0.05)
    np.testing.assert_array_equal(combine._light(v.astype(np.uint8)), combine._LINEAR)


def test_a_photo_that_is_not_raw_is_read_as_before(save):
    rgb, gray, reduce = PhotoStack()._read(combine._Photo(save("x")))
    assert rgb.dtype == np.uint8 and reduce == 1
    np.testing.assert_array_equal(rgb, picture())
    np.testing.assert_array_equal(gray, np.asarray(Image.fromarray(picture()).convert("L"), np.float32))


def test_raw_and_jpeg_are_not_mixed(raw, save):
    for paths in ([raw(0), save(1, seed=1), raw(2, seed=2)], [save(3), raw(4, seed=1), save(5, seed=2)]):
        v = stacked(paths).verdicts()
        assert [v[n].used for n in range(3)] == [True, False, True] and not v[1].usable and "RAW" in v[1].reason


def test_a_damaged_or_half_written_raw_is_left_out(raw, tmp_path):
    broken = tmp_path / "broken.arw"
    broken.write_bytes(b"not a photo")
    light = linear16(picture(eight_bit=False))
    half = raw("half", light)
    with open(half, "rb") as f:
        area = np.load(f)
    area[700:] = area[699]                                # LibRaw repeats the last row it got
    with open(half, "wb") as f:
        np.save(f, area)
    with pytest.raises(ValueError, match="end of the file"):
        combine.load_linear(half)
    v = stacked([raw(0), broken, half]).verdicts()
    assert [v[n].used for n in range(3)] == [True, False, False]
    assert all("could not be read" in v[n].reason and not v[n].usable for n in (1, 2))


@pytest.mark.parametrize("level", [1.0, 0.96])          # a sensor can fill up below what LibRaw calls white
def test_a_raw_that_is_white_at_the_bottom_is_whole(raw, monkeypatch, level):
    path = raw(0)
    with open(path, "rb") as f:
        area = np.load(f)
    area[-60:] = int(65535 * level)
    with open(path, "wb") as f:
        np.save(f, area)
    rgb, size, _ = combine.load_linear(path)
    assert size == (W, H) and rgb[-1].min() == int(65535 * level)


def test_a_solution_of_another_picture_size_is_not_used(raw):
    small = plate()
    small.width, small.height = W // 2, H // 2
    assert stacked([raw(0)], solve=lambda *a: small).reference_solution is None
    assert stacked([raw(0)], solve=lambda *a: plate()).reference_solution is not None


def test_command_line_takes_each_photo_once(raw, tmp_path, monkeypatch, capsys):
    from astro_id import core

    asked = []
    monkeypatch.setattr(core, "plate_solve", lambda image, **kw: asked.append(image) or Solution(False))
    folder = tmp_path / "in"
    folder.mkdir()
    for n in range(2):
        raw(n, seed=n, dx=3 * n).replace(folder / f"{n}.arw")
        Image.fromarray(picture(seed=n, dx=3 * n)).save(folder / f"{n}.jpg", quality=95)

    def run(*more):
        asked.clear()
        assert combine.main([str(folder), "--out", str(tmp_path / "o"), *more]) == 0
        return capsys.readouterr().out
    out = run()
    assert "2 of 2 photos used" in out and "2 RAW files not used" in out and "0.jpg" in out and "0.arw" not in out
    out = run("--raw")
    assert "2 of 2 photos used" in out and "1.arw" in out and "2 of 2  1.jpg" not in out
    assert {p.name.lower() for p in asked} == {"0.jpg"}                 # solved from the twin
    for n in range(2):
        (folder / f"{n}.jpg").unlink()
    assert "2 of 2 photos used" in run() and asked[0].shape == (H, W)     # RAW files only: solved from the RAW itself


@pytest.mark.parametrize("twin", ["cut off", "all pixels"])
def test_a_raw_whose_jpeg_does_not_serve_is_solved_itself(raw, tmp_path, monkeypatch, twin):
    from astro_id import core

    asked = []

    def plate_solve(image, **kw):
        if not isinstance(image, np.ndarray):
            Image.open(image).load()                      # as the real one: raises for a file that is cut off
        asked.append(image)
        return Solution(False)
    monkeypatch.setattr(core, "plate_solve", plate_solve)
    photo, jpeg = raw("x"), tmp_path / "x.jpg"
    size = (W, H) if twin == "cut off" else (W + 2 * EDGE_X, H + 2 * EDGE_Y)      # the second is not the stack's frame
    Image.fromarray(picture()).resize(size).save(jpeg, quality=95)
    if twin == "cut off":
        jpeg.write_bytes(jpeg.read_bytes()[:60000])
    assert combine.main([str(photo), "--raw", "--out", str(tmp_path / "o")]) == 0
    assert asked and all(isinstance(a, np.ndarray) and a.shape == (H, W) for a in asked)


# ---- too little memory ------------------------------------------------------------------------------------------------

def failing(monkeypatch, name, when, error=MemoryError):
    """PhotoStack.``name`` raises while ``when(*args)`` is true; the switch turns it off."""
    real, switch = getattr(PhotoStack, name), {"on": True}

    def wrapped(self, *args):
        if switch["on"] and when(*args):
            raise error()
        return real(self, *args)
    monkeypatch.setattr(PhotoStack, name, wrapped)
    return switch


@pytest.mark.parametrize("again", ["finish", "choose"])
@pytest.mark.parametrize("name", ["_read", "_warp"])
def test_a_photo_that_memory_was_missing_for_is_tried_again(save, monkeypatch, caplog, name, again):
    paths = [save(n, seed=n, dx=5 * n) for n in range(3)]
    want = stacked(paths).linear()
    switch = failing(monkeypatch, name, lambda p, *a: p.path == paths[1])
    s = stacked(paths)
    v = s.verdicts()
    assert [v[n].used for n in range(3)] == [True, False, True]
    assert "memory" in v[1].reason and v[1].usable and "MemoryError" in caplog.text
    s.choose(1, True)
    assert "memory" in s.verdicts()[1].reason and s.verdicts()[1].usable        # still missing
    s.choose(1, None)
    switch["on"] = False
    s.finish() if again == "finish" else s.choose(1, True)
    assert s.used == 3 and s.verdicts()[1].used
    np.testing.assert_allclose(s.linear(), want, atol=2e-5)


def test_the_first_photo_can_be_the_one_that_memory_was_missing_for(save, monkeypatch):
    paths = [save(0)]
    switch = failing(monkeypatch, "_read", lambda p: True)
    s = stacked(paths)
    s.finish()
    assert not s.used and s.verdicts()[0].usable
    switch["on"] = False
    s.finish()
    assert s.used == 1


@pytest.mark.parametrize("error", [MemoryError, OSError])
def test_a_solver_that_fails_costs_no_photo(save, error):
    def solve(path, cancel):
        raise error()
    s = stacked([save(n, seed=n, dx=5 * n) for n in range(3)], solve=solve)
    s.finish()
    assert s.used == 3 and s.reference_solution is None


def test_a_photo_is_in_the_sum_whole_or_not_at_all(save, monkeypatch):
    s = stacked([save(n, seed=n, dx=5 * n) for n in range(3)])
    before = [a.copy() for a in (s._sum, s._square, s._weight)]
    real, short = PhotoStack._parts, {"on": True}

    def parts(self, work):
        def some(rows):
            if short["on"] and rows.start and ("_update" in work.__qualname__ or "_share" in work.__qualname__):
                raise MemoryError
            work(rows)
        real(self, some)
    monkeypatch.setattr(PhotoStack, "_parts", parts)
    s.add(3, save(3, seed=3, dx=15))
    assert "memory" in s.verdicts()[3].reason and s.verdicts()[3].usable and s.used == 3
    s.choose(1, False)                                    # taking out is all or nothing too, and it says so
    assert s.verdicts()[1].used and "memory" in s.verdicts()[1].reason
    for a, b in zip(before, (s._sum, s._square, s._weight)):
        np.testing.assert_array_equal(a, b)
    short["on"] = False
    s.choose(1, False)
    assert not s.verdicts()[1].used and s.used == 2
    s.choose(3, None)
    assert s.used == 3


def test_without_memory_for_the_last_pass_the_plain_mean_stays(save, monkeypatch):
    s = stacked([save(n, seed=n) for n in range(5)])
    before = s.linear()
    switch = failing(monkeypatch, "_pixels", lambda *a: True)
    s.finish()
    assert "memory" in s.note
    np.testing.assert_array_equal(s.linear(), before)
    switch["on"] = False
    s.finish()
    assert s.note == "" and s._clean is not None


def test_a_photo_added_by_a_second_finish_is_in_the_picture_even_when_the_last_pass_fails(save, monkeypatch):
    paths = [save(n, seed=n) for n in range(6)]
    reading = failing(monkeypatch, "_read", lambda p: p.path == paths[5])
    s = stacked(paths)
    s.finish()
    assert s.used == 5 and s._clean is not None
    reading["on"] = False
    failing(monkeypatch, "_clip", lambda *a: True)
    s.finish()
    assert s.used == 6 and "memory" in s.note
    np.testing.assert_array_equal(s.linear(), stacked(paths).linear())


def test_a_last_pass_that_fails_later_keeps_the_picture_that_was_cleaned(save, monkeypatch):
    s = stacked([save(n, seed=n) for n in range(5)])
    s.finish()
    clean = s.linear()
    failing(monkeypatch, "_clip", lambda *a: True)
    s.finish()
    assert s.note == ""
    np.testing.assert_array_equal(s.linear(), clean)


# ---- the look of the picture -------------------------------------------------------------------------------------------

SONY = np.array([[1.54, -0.36, -0.18], [-0.13, 1.55, -0.42], [0.0, -0.40, 1.40]])       # camera colours -> sRGB
RED, BLUE = np.array([0.25, 0.25, 0.30, 0.16, 9]), np.array([-0.25, -0.25, 0.04, 0.0, 9])     # as measured on a real lens


def coloured(seed, dx=0.0, turn=0.0):
    """A photo whose red and blue lie beside green, by the sensor's layout and by the lens."""
    flat = moved(STARS, dx=dx, turn=turn)
    planes = [picture(seed=seed + 100 * c, noise=1.0, eight_bit=False, stars=flat + (0 if k is None else combine._shift_at(k, flat, W, H)))
              [..., 0] for c, k in enumerate((RED, None, BLUE))]
    return linear16(np.stack(planes, axis=2))


def beside_green(light):
    """(red, blue): how far the stars lie from green, median px."""
    xy, _ = PhotoStack._stars(combine._ENCODED[(np.clip(light, 0, 1) * 65535).astype(np.uint16)].mean(axis=2))
    at = np.round(xy).astype(int)
    at = at[((at > 40) & (at < (W - 40, H - 40))).all(axis=1)]
    at = at[combine.cKDTree(at).query(at, k=2)[0][:, 1] > 14][:200]
    dy, dx = np.mgrid[-5:6, -5:6]
    cut = light[at[:, 1, None, None] + dy, at[:, 0, None, None] + dx]
    cut = cut - np.median(cut, axis=(1, 2), keepdims=True)
    x, y = ((cut * d[..., None]).sum(axis=(1, 2)) / cut.sum(axis=(1, 2)) for d in (dx, dy))
    return [float(np.median(np.hypot(x[:, c] - x[:, 1], y[:, c] - y[:, 1]))) for c in (0, 2)]


def test_red_and_blue_are_put_back_on_green(raw, monkeypatch):
    monkeypatch.setattr(FakeRaw, "to_srgb", SONY)
    paths = [raw(n, coloured(n, dx=3.3 * n, turn=0.1 * n)) for n in range(4)]
    assert min(beside_green(imageio.load_linear(paths[0])[0] / 65535)) > 0.4          # what LibRaw's sRGB shows
    s = stacked(paths)
    assert s.used == 4
    for k, truth in zip(s._photos[1].colour, (RED, BLUE)):
        np.testing.assert_allclose(k[:2], truth[:2], atol=0.05)
        corner = np.array([[W * 0.95, H * 0.95]])
        np.testing.assert_allclose(combine._shift_at(k, corner, W, H), combine._shift_at(truth, corner, W, H), atol=0.12)
    assert max(beside_green(s.linear())) < 0.12


def test_camera_colours_become_the_srgb_of_libraw(raw, monkeypatch):
    monkeypatch.setattr(FakeRaw, "to_srgb", SONY)
    path = raw(0)
    rgb, size, reduce, matrix = imageio.load_camera(path)
    want, *rest = imageio.load_linear(path)
    assert rest == [size, reduce]
    np.testing.assert_allclose(np.clip(rgb @ matrix.T, 0, 65535), want, atol=1.5)


def test_a_camera_without_a_matrix_is_read_as_srgb(raw, monkeypatch):
    path, init = raw(0), FakeRaw.__init__

    def unknown(self, p):
        init(self, p)
        self.rgb_xyz_matrix = np.zeros((4, 3))
    monkeypatch.setattr(FakeRaw, "__init__", unknown)
    rgb, *_, matrix = imageio.load_camera(path)
    assert matrix is None
    np.testing.assert_array_equal(rgb, imageio.load_linear(path)[0])


def test_colours_that_lie_right_are_not_touched_and_few_stars_say_nothing(save):
    s = PhotoStack()
    s.add(0, save(0))
    assert not s._photos[0].colour.any()
    np.testing.assert_array_equal(s.linear(), combine._LINEAR[picture()])
    assert combine._colour_shift(picture(), STARS[:5] % (W, H), 2.0) is None


def test_lining_up_does_not_blur_the_stars(save):
    truth = combine._LINEAR[picture(noise=0.0)][..., 0]
    s = stacked([save(0, noise=0.5)] + [save(n, seed=n, noise=0.5, dx=n + 0.5, dy=0.5) for n in (1, 2, 3)])
    s.choose(0, False)
    light = s.linear()[..., 0]
    peaks = (truth == ndi.maximum_filter(truth, 9)) & (truth > 0.15) & (truth < 0.6)
    peaks[:20], peaks[-20:], peaks[:, :20], peaks[:, -20:] = False, False, False, False
    assert peaks.sum() > 20 and np.median(light[peaks] / truth[peaks]) > 0.95          # 0.85 when read linearly


def night(house=True, noise=4e-4, extra=0.0):
    """Linear light: a coloured, uneven sky with stars, and a lit house and a tree in front of it."""
    rng = np.random.default_rng(5)
    v, u = np.mgrid[-1:1:H * 1j, -1:1:W * 1j]
    sky = 0.03 * np.exp(-0.8 * u + 0.2 * v - 0.4 * (u * u + v * v))
    light = np.stack([sky * np.exp(k * u) * f for k, f in ((-0.3, 0.8), (0.0, 1.0), (0.3, 1.5))], axis=2)
    stars = combine._LINEAR[picture(sky=0.0, noise=0.0, stars=STARS[:300], flux=FLUX[:300])]
    light = light + stars * (1.0, 0.8, 0.6) + np.asarray(extra)
    light += rng.normal(0, noise, light.shape)
    front = np.zeros((H, W), bool)
    if house:
        front[:300, :500] = front[650:, 700:1200] = True
        light[:300, :500] = (0.6, 0.3, 0.1)
        light[:300, :500] *= rng.uniform(0.6, 1.0, (300, 500, 1))
        light[650:, 700:1200] = rng.uniform(0, 1, (350, 500, 1)) * (0.2, 0.05, 0.01)
    return light.astype(np.float32), front


@pytest.mark.parametrize("house", [False, True])
def test_the_sky_of_the_picture_is_an_even_neutral_gray(house):
    light, front = night(house)
    before, shown = light.copy(), combine.stretch(light)
    np.testing.assert_array_equal(light, before)                       # the measurements stay as they are
    front = ndi.binary_dilation(front, iterations=30)
    seen = [np.median(shown[y:y + 100, x:x + 100], axis=(0, 1)) for y in range(0, H, 100) for x in range(0, W, 100)
            if not front[y:y + 100, x:x + 100].any()]
    assert len(seen) > 60
    assert np.ptp(seen, axis=1).max() <= 2                             # no colour
    assert np.ptp(np.mean(seen, axis=1)) <= 10 and 25 <= np.min(seen) and np.max(seen) <= 45
    assert (shown[~front] == 0).mean() < 1e-3                          # not cut off at black


def test_noise_has_no_colour_and_stars_keep_theirs():
    light, front = night(False)
    shown = combine.stretch(light).astype(float)
    dark = ndi.maximum_filter(combine._LINEAR[picture(sky=0.0, noise=0.0, stars=STARS[:300], flux=FLUX[:300])][..., 0], 25) < 1e-4
    chroma = np.ptp(shown, axis=2)[dark]
    assert np.percentile(chroma, 99) <= 6
    star = combine._LINEAR[picture(sky=0.0, noise=0.0, stars=STARS[:300], flux=FLUX[:300])][..., 0]
    mid = (star > 0.03) & (star < 0.15)
    red, green, blue = np.median(shown[mid], axis=0)
    assert red > green + 5 > blue + 10


def test_a_star_seen_by_green_pixels_only_is_not_green_but_a_comet_is():
    v, u = np.mgrid[:H, :W]
    light, _ = night(False)
    light += (0.1 * np.exp(-((u - 300) ** 2 + (v - 700) ** 2) / 2 / 0.7 ** 2))[..., None].astype(np.float32) * np.float32([0.1, 1, 0.1])
    light += (0.02 * np.exp(-((u - 900) ** 2 + (v - 500) ** 2) / 2 / 20.0 ** 2))[..., None].astype(np.float32) * np.float32([0.3, 1, 0.3])
    shown = combine.stretch(light).astype(int)
    star, comet = shown[700, 300], shown[500, 915]
    assert star.min() > 120 and star[1] <= star[[0, 2]].mean() + 4
    assert comet[1] > comet[[0, 2]].max() + 40


def test_no_dark_ring_around_a_bright_star(raw):
    v, u = np.mgrid[:H, :W]
    light = linear16(picture(noise=0.0, eight_bit=False)) / 65535
    light[480:521, 730:771] = light[480, 730]
    light += 0.8 * ((abs(u - 750) <= 1) & (abs(v - 500) <= 1))[..., None]                    # as sharp as pixels allow
    s = stacked([raw(n, (np.clip(ndi.shift(light, (0, n, 0), order=0), 0, 1) * 65535).astype(np.uint16)) for n in range(2)])
    s._photos[1].coef = s._photos[1].coef + np.eye(len(s._photos[1].coef), 2) * 0.5          # read between the pixels
    warped, _ = s._warp(s._photos[1], s._read(s._photos[1])[0])
    around = warped[490:511, 740:761, 1]
    assert around.max() > 0.7 and around.min() > 0.9 * light[480, 730, 1]


def test_star_cores_and_faint_light_are_both_in_the_picture():
    v, u = np.mgrid[:H, :W]
    faint = 0.0016 * np.exp(-((u - 1000) ** 2 + (v - 500) ** 2) / 2 / 60.0 ** 2)              # 4 x the noise of a pixel
    light, _ = night(False, extra=faint[..., None] * (1.0, 0.7, 0.8))
    for x, top in ((300, 0.2), (400, 0.4), (500, 0.8)):                                    # three cores of other brightness
        light += top * np.exp(-((u - x) ** 2 + (v - 700) ** 2) / 2 / 3.0 ** 2)[..., None].astype(np.float32)
    gray = combine.stretch(light).mean(axis=2)
    cores = [gray[700, x] for x in (300, 400, 500)]
    assert cores[0] + 5 < cores[1] and cores[1] + 5 < cores[2]
    around = np.median(gray[450:550, 950:1050]) - np.median(gray[150:250, 950:1050])
    assert around >= 8


def test_a_band_as_wide_as_the_milky_way_stays():
    v, u = np.mgrid[-1:1:H * 1j, -1:1:W * 1j]
    band = 0.004 * np.exp(-((u + v * 0.5) / 0.15) ** 2 / 2)
    glows, _ = combine._sky_glow(night(False, extra=band[..., None])[0], np.zeros((H, W), bool))
    without, _ = combine._sky_glow(night(False)[0], np.zeros((H, W), bool))
    taken = glows[1](slice(0, H)) - without[1](slice(0, H))
    middle = band > 0.0038
    assert taken[middle].mean() < 0.4 * band[middle].mean()


def test_the_file_with_linear_light_keeps_the_glow_and_says_so(save, tmp_path):
    s = stacked([save(n, seed=n, slope=15) for n in range(2)])
    path = s.save(tmp_path, "x")[1]
    data = fits.getdata(path)[1]
    np.testing.assert_allclose(data, s.linear()[..., 1])
    assert np.median(data[:, -200:]) > 1.5 * np.median(data[:, :200])
    assert "glow" in str(fits.getheader(path)["COMMENT"])
