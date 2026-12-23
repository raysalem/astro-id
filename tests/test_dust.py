"""astro_id.dust on drawn photos: spots fixed to the sensor are found, what belongs to one view is not."""
import json

import numpy as np
import pytest
from PIL import Image

from astro_id import dust

W, H = 1200, 800
SPOTS = [(300, 200), (850, 300), (640, 560)]


def view(seed: int, spots=SPOTS, depth=0.05, leaves=6, size=(W, H), clear=False, noise=0, tree=False) -> Image.Image:
    """Sky with a slope and noise, stars, a few leaves; every seed looks elsewhere."""
    rng = np.random.default_rng(seed)
    w, h = size
    y, x = np.mgrid[0:h, 0:w]
    light = 70 + 30 * np.sin(x / w * rng.uniform(1, 3) + rng.uniform(0, 6)) + 25 * np.cos(y / h * rng.uniform(1, 3) + rng.uniform(0, 6))
    if clear:          # what every direction shares: dark corners of the lens, a brighter horizon
        light = 110 * (1 - 0.4 * (np.hypot(x - w / 2, y - h / 2) / (w / 2)) ** 2) * (1 + 0.2 * y / h)
    for sx, sy in spots:
        light *= 1 - depth * np.clip((18 - np.hypot(x - sx, y - sy)) / 5, 0, 1)
    for lx, ly in rng.uniform((0, 0), (w, h), (leaves, 2)):
        light[np.hypot(x - lx, (y - ly) * 1.6) < 15] *= 0.8
    if tree:           # at the same place for every seed: the camera stands still
        for lx, ly in np.random.default_rng(99).uniform((0, 0), (w / 2, h), (60, 2)):
            light *= 1 - 0.3 * np.clip((18 - np.hypot(x - lx, y - ly)) / 5, 0, 1)
    light += np.random.default_rng((seed, noise)).normal(0, 4, light.shape)
    for px, py in rng.integers((2, 2), (w - 2, h - 2), (300, 2)):
        light[py:py + 2, px:px + 2] = 250
    return Image.fromarray(np.uint8(np.clip(light, 0, 255))).convert("RGB")


def run(photos):
    check = dust.DustCheck()
    assert [check.add(p) for p in photos] == [""] * len(photos)
    return check.report()


@pytest.fixture(scope="module")
def dusty():
    return run([view(n) for n in range(5)])


def test_spots_fixed_to_the_sensor_are_found_and_leaves_are_not(dusty):
    assert dusty.enough and dusty.views == 5
    at = sorted((round(s.x * W), round(s.y * H)) for s in dusty.spots)
    assert len(at) == 3 and all(np.hypot(a - c, b - d) < 5 for (a, b), (c, d) in zip(at, sorted(SPOTS)))
    assert all(0.04 < s.depth < 0.12 and s.seen >= 4      # 5 % in the file is about 11 % of the light
               and 0.01 < s.width < 0.05 for s in dusty.spots)
    assert "3 dark spots stay at the same place in 5 views" in dusty.text


@pytest.mark.parametrize("first", [10, 20, 30])
def test_a_clean_sensor_gives_no_spots(first):
    report = run([view(n, spots=[]) for n in range(first, first + 4)])
    assert report.enough and report.spots == () and "no spots found in 4 views" in report.text


def test_a_spot_in_the_middle_of_the_sensor_is_found_and_hides_no_other():
    report = run([view(n, spots=SPOTS + [(W // 2, H // 2)]) for n in range(4)])
    assert len(report.spots) == 4
    assert min(np.hypot(s.x * W - W / 2, s.y * H - H / 2) for s in report.spots) < 5


def test_clear_sky_in_several_directions_is_several_views():
    report = run([view(n, clear=True, leaves=0) for n in range(4)])
    assert report.views == 4 and len(report.spots) == 3


def test_several_photos_of_each_view_are_used_together():
    report = run([view(n, noise=k) for n in range(3) for k in range(3)])
    assert (report.views, report.photos, len(report.spots)) == (3, 9, 3)


def test_one_view_with_drifting_stars_is_one_view():
    photo = view(1, clear=True, leaves=0)
    assert run([photo.transform(photo.size, Image.Transform.AFFINE, (1, 0, k, 0, 1, k // 2)) for k in (0, 20, 40)]).views == 1


def test_a_fixed_camera_with_a_tree_is_one_view_however_far_the_stars_went():
    report = run([view(n, spots=[], leaves=0, clear=True, tree=True) for n in range(4)])
    assert (report.views, report.spots) == (1, ())


def test_a_series_with_small_steps_is_one_view():
    photo = view(1, clear=True, leaves=0)
    steps = [photo.transform(photo.size, Image.Transform.AFFINE, (1, 0, k, 0, 1, 0)) for k in (0, 60, 120, 180)]
    assert run(steps).views == 1


def test_photos_of_one_view_do_not_count_as_many():
    report = run([view(1), view(1), view(1), view(2)])
    assert (report.views, report.photos, report.enough, report.spots) == (2, 4, False, ())
    assert "3 are needed" in report.text


def test_a_photo_of_another_shape_is_left_out():
    check = dust.DustCheck()
    assert check.add(Image.new("RGB", (H, W))) != "" and check.add(view(1)) == ""        # a photo left out sets no shape
    assert "shape" in check.add(view(2, size=(H, W)))


@pytest.mark.parametrize("size", [(1, 1), (40, 30), (200, 40)])
def test_a_tiny_photo_is_left_out(size):
    assert dust.DustCheck().add(Image.new("RGB", size, (90, 90, 90))) == "it is too small"


@pytest.mark.parametrize("grey", [0, 100, 255])
def test_black_blank_and_burnt_out_photos_are_left_out(grey):
    check = dust.DustCheck()
    assert check.add(Image.new("RGB", (W, H), (grey,) * 3)) == "no smooth sky in it"
    assert (check.report().views, check.report().photos, check.report().enough) == (0, 0, False)


def test_a_busy_picture_raises_the_limit(monkeypatch):
    check = dust.DustCheck()
    for n in range(60, 63):
        check.add(view(n, spots=[], leaves=120))
    assert check.report().enough and check.report().spots == ()
    monkeypatch.setattr(dust, "MARGIN", 0)
    assert check.report().spots                    # leaves that fall together by chance pass the fixed limit


def test_a_place_dark_in_two_of_four_views_is_not_dust():
    report = run([view(n, spots=SPOTS + [(150, 650)] * (n < 42), leaves=0) for n in range(40, 44)])
    assert len(report.spots) == 3 and all(s.x > 0.2 for s in report.spots)


def test_the_command_reads_a_folder(tmp_path, capsys):
    for n in range(4):
        view(n).save(tmp_path / f"{n}.jpg", quality=95)
    (tmp_path / "0-broken.jpg").write_bytes(b"no photo")
    out = tmp_path / "out" / "map.jpg"
    out.parent.mkdir()
    assert dust.main([str(tmp_path), "--json", "--map", str(out)]) == 0
    text = capsys.readouterr().out
    assert "left out: 0-broken.jpg" in text and out.exists()
    assert len(json.loads(text[text.index("{"):text.rindex("}") + 1])["spots"]) == 3
    before = (tmp_path / "1.jpg").read_bytes()
    with pytest.raises(SystemExit):
        dust.main([str(tmp_path), "--map", str(tmp_path / "1.jpg")])
    assert (tmp_path / "1.jpg").read_bytes() == before


def trees(seed: int, spots=(), leaves=400, top=0.5) -> Image.Image:
    """A view with trees in the lower half: solid below a wavy line, loose leaves above it; every seed elsewhere."""
    light = np.asarray(view(seed, spots=list(spots), leaves=0).convert("L"), np.float64)
    rng = np.random.default_rng(1000 + seed)
    y, x = np.mgrid[0:H, 0:W]
    light = light * np.where(y > H * (top + 0.25 + 0.08 * np.sin(x / W * rng.uniform(3, 8) + rng.uniform(0, 6))), 0.25, 1)
    for _ in range(leaves):
        lx, ly, r, d = rng.uniform(0, W), rng.uniform(H * top, H), rng.uniform(6, 22), rng.uniform(0.1, 0.5)
        part = np.s_[int(max(0, ly - r - 1)):int(min(H, ly + r + 2)), int(max(0, lx - r - 1)):int(min(W, lx + r + 2))]
        light[part] *= 1 - d * np.clip((r - np.hypot(x[part] - lx, y[part] - ly)) / 5, 0, 1)
    return Image.fromarray(np.uint8(np.clip(light, 0, 255))).convert("RGB")


def corners(photo: Image.Image) -> Image.Image:
    """Hard dark corners, as through a telescope adapter: the same in every photo."""
    light = np.asarray(photo.convert("L")).copy()
    y, x = np.mgrid[0:H, 0:W]
    light[np.hypot(x - W / 2, y - H / 2) > 0.55 * W] = 6
    return Image.fromarray(light).convert("RGB")


def roof(photo: Image.Image) -> Image.Image:
    """The same dark roof along the bottom of every photo."""
    light = np.asarray(photo.convert("L")).copy()
    light[int(0.85 * H):] = 10
    return Image.fromarray(light).convert("RGB")


def run_new(photos):
    check = dust.DustCheck()
    assert [check.add(p, new_view=True) for p in photos] == [""] * len(photos)
    return check.report()


@pytest.mark.parametrize("first", [0, 100, 200])
def test_trees_in_the_lower_half_are_not_claimed_as_dust(first):
    report = run_new([trees(first + n) for n in range(5)])
    assert report.enough and report.views == 5 and report.spots == ()
    if report.unsure:
        assert all(s.y > 0.45 for s in report.unsure) and "uncertain" in report.text


def test_dust_in_open_sky_above_trees_is_found():
    report = run_new([trees(n, spots=SPOTS) for n in range(5)])
    at = sorted((round(s.x * W), round(s.y * H)) for s in report.spots)
    assert [(a, b) for a, b in at if b < H / 2] and all(min(np.hypot(a - c, b - d) for c, d in SPOTS) < 10 for a, b in at)
    assert "dust on the sensor" in report.text


def test_hard_dark_corners_do_not_make_every_direction_one_view():
    report = run([corners(view(n)) for n in range(4)])
    assert report.views == 4 and len(report.spots) == 3


def test_the_caller_can_say_that_a_view_is_new():
    photos = [roof(view(n)) for n in range(4)]
    assert run(photos).views == 1                  # the roof is at the same place: it looks like one view
    report = run_new(photos)
    assert report.views == 4 and len(report.spots) == 2           # the spot just above the roof is not claimed
    assert len(report.unsure) == 1 and np.hypot(report.unsure[0].x * W - 640, report.unsure[0].y * H - 560) < 5
    assert "uncertain" in report.text


def test_the_caller_can_say_that_a_photo_shows_the_last_view():
    check = dust.DustCheck()
    for n in range(3):
        assert check.add(view(n), new_view=True) == "" and check.add(view(n, noise=1), new_view=False) == ""
    assert (check.report().views, check.report().photos) == (3, 6)


def test_dust_in_the_top_left_corner_of_open_sky_is_claimed():
    report = run([view(n, spots=[(80, 80)], leaves=0) for n in range(4)])
    assert len(report.spots) == 1 and np.hypot(report.spots[0].x * W - 80, report.spots[0].y * H - 80) < 5
    assert report.unsure == () and "uncertain" not in report.text
