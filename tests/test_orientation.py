"""EXIF Orientation (#11): results stay in stored pixels; a picture made for looking at is turned with its labels, and
the Moon's "up" is the upright photo's. Every check is against Pillow's own ``exif_transpose``."""
from __future__ import annotations

import copy
import json

import numpy as np
import pytest
from PIL import Image, ImageOps
from scipy import ndimage

from astro_id import export, overlay, pipeline
from astro_id import moon as M
from astro_id.core.annotations import layout_payload
from astro_id.core.identify import Obj
from astro_id.core.image import turn_point, turned_size, upright
from astro_id.core.render import turn_payload
from astro_id.facet import sync
from test_facet_golden import _validator
from test_moon import synth

ALL = range(1, 9)
W, H = 600, 400
STARS = [(130, 90), (420, 300)]


def tagged(path, im, o):
    ex = Image.Exif()
    ex[274] = o
    im.save(path, exif=ex)
    return path


def as_shown(p):
    with Image.open(p) as im:
        return ImageOps.exif_transpose(im)


def stored(im, o):
    """The stored pixels a viewer turns into ``im``."""
    return upright(im, {6: 8, 8: 6}.get(o, o))


@pytest.mark.parametrize("o", ALL)
def test_turn_point_is_pillows_turn(tmp_path, o):
    a = np.zeros((5, 9), dtype=np.uint8)
    a[1, 6] = 255
    shown = as_shown(tagged(tmp_path / "a.png", Image.fromarray(a), o))
    y, x = np.argwhere(np.asarray(shown))[0]
    assert turn_point(6, 1, 9, 5, o) == (x, y) and turned_size(9, 5, o) == shown.size


def _starfield():
    a = np.full((H, W, 3), 12, dtype=np.uint8)
    for x, y in STARS:
        a[y - 3:y + 4, x - 3:x + 4] = 255
    return Image.fromarray(a)


def _spot(shown, first):
    """Centre of a star in the shown picture, found in the pixels: ``first`` = the one marked red."""
    a = np.asarray(shown)
    ys, xs = np.nonzero((a[..., 0] > 200) & ((a[..., 1] < 50) == first))
    return float(xs.mean()), float(ys.mean())


def _pair(tmp_path, o):
    """(photo with the tag, the same photo already upright, the two stars in each)."""
    p = tagged(tmp_path / "tagged.png", _starfield(), o)
    up = tmp_path / "upright.png"
    as_shown(p).save(up)
    mark = np.asarray(_starfield()).copy()
    x, y = STARS[0]
    mark[y - 3:y + 4, x - 3:x + 4] = (255, 0, 0)
    shown = as_shown(tagged(tmp_path / "mark.png", Image.fromarray(mark), o))
    return p, up, STARS, [_spot(shown, True), _spot(shown, False)]


def _same(a, b):
    with Image.open(a) as x, Image.open(b) as y:
        assert x.size == y.size
        assert np.array_equal(np.asarray(x), np.asarray(y))


@pytest.mark.parametrize("o", ALL)
def test_draw_overlay_is_the_overlay_of_the_upright_photo(tmp_path, o):
    """Same picture, pixel for pixel: marks on the same stars, names reading upright."""
    p, up, here, there = _pair(tmp_path, o)

    def objects(pts):
        (ax, ay), (bx, by) = pts
        return [Obj("Vega", "star", 95, ax, ay, 12.0, mag=0.0), Obj("M 31", "galaxy", 90, bx, by, 20.0),
                Obj("Lyra", "constellation", 90, None, None, figure=[(ax, ay, bx, by)])]
    a = overlay.draw_overlay(p, tmp_path / "a.jpg", W, objects(here), ["legend"])
    b = overlay.draw_overlay(up, tmp_path / "b.jpg", as_shown(p).size[0], objects(there), ["legend"])
    _same(a, b)


@pytest.mark.parametrize("o", ALL)
def test_export_is_the_export_of_the_upright_photo(tmp_path, o):
    p, up, here, there = _pair(tmp_path, o)

    def payload(pts, size):
        a, b = pts
        return {"version": 1, "title": "t", "legend": "legend", "image": {"width": size[0], "height": size[1]},
                "groups": [{"id": "star", "label": "Stars", "default": True},
                           {"id": "constellation", "label": "Constellations", "default": True}], "metrics": [],
                "items": [{"id": "vega", "label": "Vega", "group": "star", "score": 95, "x": a[0], "y": a[1],
                           "shape": "circle", "r": 12},
                          {"id": "lyra", "label": "Lyra", "group": "constellation", "score": 90, "shape": "lines",
                           "segments": [[list(a), list(b)]]}]}
    mine = payload(here, (W, H))
    ra = export.render(p, tmp_path / "a.jpg", mine, {"score": 0})
    ref = payload(there, as_shown(p).size)
    rb = export.render(up, tmp_path / "b.jpg", ref if o == 1 else layout_payload(ref), {"score": 0})
    assert ra["items"] == rb["items"] == 2
    assert mine == payload(here, (W, H))                       # the stored payload is not turned
    _same(tmp_path / "a.jpg", tmp_path / "b.jpg")


# ------------------------------------------------------------ Facet ---
# Facet shows a photo turned by its tag and draws the labels in the payload's own frame.

def _solved(o):
    a, b = STARS
    payload = layout_payload({
        "version": 1, "source": "astro-id", "title": "t", "legend": "legend", "image": {"width": W, "height": H},
        "groups": [{"id": "star", "label": "Stars", "default": True},
                   {"id": "constellation", "label": "Constellations", "default": True}], "metrics": [],
        "score": {"label": "s", "min": 0, "max": 100, "default": 0},
        "items": [{"id": "vega", "label": "Vega", "group": "star", "score": 95, "x": float(a[0]), "y": float(a[1]),
                   "shape": "point", "r": 10.0},
                  {"id": "lyra", "label": "Lyra", "group": "constellation", "score": 90, "shape": "lines",
                   "segments": [[[float(v) for v in a], [float(v) for v in b]]]}]})
    return {"solved": True, "annotations": payload, "orientation": o}


@pytest.mark.parametrize("o", [1, 3, 6, 8, 5, 2])
def test_the_facet_payload_is_in_the_frame_facet_shows(tmp_path, o):
    p, up, _, there = _pair(tmp_path, o)
    fr = _solved(o)
    before = copy.deepcopy(fr)
    sent = sync.annotation_payload(fr)
    assert fr == before and sync.annotation_payload(fr, local=True)["items"] == before["annotations"]["items"]
    if o == 1:
        assert json.dumps(sent) == json.dumps(before["annotations"])            # byte for byte as before
    else:
        assert sent["image"] == {**dict(zip(("width", "height"), as_shown(p).size)), "upright": True}
    star, line = sent["items"]
    assert (star["x"], star["y"]) == there[0]
    assert [tuple(v) for v in line["segments"][0]] == there
    w, h = as_shown(p).size
    for it in sent["items"]:                                                    # names inside the turned frame
        assert not it.get("label_hidden") and 0 <= it["label_at"][0] <= w and 0 <= it["label_at"][1] <= h
    assert abs(star["label_at"][1] - star["y"]) < 40 and abs(star["label_at"][0] - star["x"]) < 60
    # Export of what Facet holds: the picture is turned, the labels are not turned a second time
    export.render(p, tmp_path / "a.jpg", sent, {"score": 0})
    export.render(up, tmp_path / "b.jpg", sent, {"score": 0})
    _same(tmp_path / "a.jpg", tmp_path / "b.jpg")
    assert sync.payload_hash(sent) == sync.payload_hash(sync.annotation_payload(fr))


def test_a_turned_payload_turns_once_and_passes_facets_check():
    sent = sync.annotation_payload(_solved(6))
    assert turn_payload(sent, 6) is sent
    _validator().validate_payload(sent)


def test_every_frame_says_its_own_orientation(tmp_path):
    for o in (1, 6):
        fr = pipeline.empty_frame(tmp_path)
        assert fr["orientation"] == 1
        pipeline._frame_time(tagged(tmp_path / f"{o}.jpg", _starfield(), o), fr, *[None] * 6)
        assert fr["orientation"] == o


# ------------------------------------------------------------ Moon ---

def _moon(phi, w=350, h=250, cx=140, cy=105, r=60.0):
    """The Moon as seen, its pole at ``phi`` deg counter-clockwise from up."""
    pole, east = M.axes(phi, False)

    def alb(u, v):
        x, y = u, -v
        e, n = x * east[0] + y * east[1], x * pole[0] + y * pole[1]
        ok = e * e + n * n < 1
        return np.where(ok, 0.45 + 0.55 * M.albedo_model(np.where(ok, e, 0), np.where(ok, n, 0)), 1)
    return Image.fromarray(synth(w=w, h=h, cx=cx, cy=cy, r=r, albedo=alb).astype(np.uint8))


@pytest.mark.parametrize("o", ALL)
@pytest.mark.parametrize("phi", [30.0, 200.0])
def test_stored_pole_is_where_the_disc_itself_says(o, phi):
    """The pole read from the stored pixels alone (the albedo fit) against ``stored_pole``."""
    rgb = np.asarray(stored(_moon(phi), o), dtype=float)
    d = M.find_disc(rgb)
    want, mirrored = M.stored_pole(phi, False, o)
    f = M.fit_orientation(rgb, d, M.disc_state(rgb, d), mirror_states=(False, True))
    assert f[1] == mirrored == (o in (2, 4, 5, 7))
    assert abs((f[0] - want + 180) % 360 - 180) <= 4


@pytest.mark.parametrize("o", ALL)
@pytest.mark.parametrize("how", ["north", "time", "fit"])
def test_moon_names_land_on_the_same_features(tmp_path, monkeypatch, o, how):
    eph = M.Ephem(0.0, 0.0, 0.0, -30.0, 40.0, 0.0, 0.0)            # north 30 deg counter-clockwise of up
    monkeypatch.setattr(M, "physical_ephemeris", lambda t, site=None: eph)
    im = _moon(30.0)
    im.save(tmp_path / "up.png")
    p = tagged(tmp_path / "o.png", stored(im, o), o)
    kw = {"north": {"north_angle": 30.0}, "time": {"t": object()}, "fit": {}}[how]
    a, b = M.analyse(tmp_path / "up.png", **kw), M.analyse(p, **kw)
    at = {f["name"]: (f["x"], f["y"]) for f in a.features}
    assert len(at) > 5 and {f["name"] for f in b.features} == set(at)
    for f in b.features:
        assert turn_point(f["x"], f["y"], b.width, b.height, o) == pytest.approx(at[f["name"]], abs=4)


@pytest.mark.parametrize("o", ALL)
@pytest.mark.parametrize("size", ["full", "crop"])
def test_the_limb_is_drawn_on_the_disc(tmp_path, o, size):
    im = _moon(0.0) if size == "full" else _moon(0.0, w=800, h=600, cx=120, cy=400, r=40.0)
    p = tagged(tmp_path / "o.png", stored(im, o), o)
    res = M.analyse(p, north_angle=0.0)
    res.annotations["items"], res.annotations["legend"] = [], ""     # only the picture and the limb
    M.render(p, tmp_path / "out.jpg", res)
    with Image.open(tmp_path / "out.jpg") as out:
        a = np.asarray(out.convert("RGB")).astype(int)
    assert (a.shape[1] > a.shape[0]) == (size == "full")             # shown upright
    blue = (a[..., 2] - a[..., 0] > 70) & (a[..., 2] > 180)
    parts, _ = ndimage.label((a.min(axis=2) > 60) & ~blue)
    lit = parts == np.argmax(np.bincount(parts.ravel())[1:]) + 1     # the disc, not the legend's words
    by, bx = np.nonzero(blue)
    ly, lx = np.nonzero(lit)
    limb = ((bx.min() + bx.max()) / 2, (by.min() + by.max()) / 2, (bx.max() - bx.min()) / 2)
    disc = ((lx.min() + lx.max()) / 2, (ly.min() + ly.max()) / 2, (lx.max() - lx.min()) / 2)
    assert limb == pytest.approx(disc, abs=0.08 * disc[2])
    # ... and where a viewer sees the Moon, as a share of the picture (the crop is x 0-270, y 250-550)
    share = (limb[0] / a.shape[1], limb[1] / a.shape[0])
    assert share == pytest.approx((140 / 350, 105 / 250) if size == "full" else (120 / 270, 0.5), abs=0.02)
