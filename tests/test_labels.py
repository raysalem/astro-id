"""Label placement: no label over another label or another object's marker, none past the image edge.

The example fixtures (tests/fixtures/labels, rebuilt by tools/make_label_fixtures.py) are the real inputs of the
5 sky and 4 Moon example runs, so the property is checked on what the README shows, without ASTAP."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from astro_id import annotations as A
from astro_id import export as E
from astro_id import labels as L
from astro_id import overlay as O

FIX = Path(__file__).parent / "fixtures" / "labels"
SKY = sorted(FIX.glob("sky-*.json"))
MOON = sorted(FIX.glob("moon-*.json"))


def _load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def _fonts(size):
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)), "RGBA")
    fs = max(14, size[0] // 120)
    font, small = O._font(fs), O._font(int(fs * 0.85))
    return d, fs, font, small


def _check(placed, size, discs, extra=()):
    """Every placed box inside the image, no two intersect, none over a foreign marker or a reserved box."""
    boxes = [(p.key, p.box) for p in placed if p.box is not None]
    W, H = size
    for k, b in boxes:
        assert 0 <= b[0] and 0 <= b[1] and b[2] <= W and b[3] <= H, (k, b, size)
        assert not any(L.overlap(b, e) for e in extra), (k, b)
        bad = [c for c in discs if c.key != k and L.hits_disc(b, c)]
        assert not bad, (k, b, bad[:1])
    for i, (ka, a) in enumerate(boxes):
        for kb, b in boxes[i + 1:]:
            assert not L.overlap(a, b), (ka, a, kb, b)


def _sky_layout(doc, scores=False):
    size = tuple(doc["size"])
    d, fs, font, small = _fonts(size)
    objs = [SimpleNamespace(**o) for o in doc["objects"]]
    s = size[0] / doc["width_full"]
    entries = doc["legend_lines"] + ["", "high >= 80", "likely 65-79", "candidate < 65"]
    lbox = O.legend_box(d, font, fs, size, entries)
    discs: list = []
    marks, labs = O.layout(objs, s, size, fs, L.pil_measure(d, font), L.pil_measure(d, small), scores, taken=[lbox],
                           obstacles=discs)
    return size, fs, objs, marks, labs, lbox, discs


@pytest.mark.parametrize("path", SKY, ids=lambda p: p.stem)
@pytest.mark.parametrize("scores", [False, True])
def test_sky_overlay_labels_never_overlap(path, scores):
    doc = _load(path)
    size, fs, objs, marks, labs, lbox, discs = _sky_layout(doc, scores)
    placed = [p for p, _, _ in labs]
    assert len(discs) == len(marks)        # every drawn marker is an obstacle, keyed by its own object
    _check(placed, size, discs, extra=[lbox])
    assert placed and sum(p.box is not None for p in placed) >= 0.8 * len(placed)


def test_sky_named_overlaps_are_gone():
    """The pairs reported on the README examples: each drawn, apart."""
    doc = _load(FIX / "sky-01-cassiopeia-perseus.json")
    _, _, objs, _, labs, _, _ = _sky_layout(doc)
    by = {objs[p.key].name: p for p, _, _ in labs}
    for a, b in (("Ursa Minor", "Little Dipper"), ("Cassiopeia", "W of Cassiopeia")):
        assert by[a].box and by[b].box and not L.overlap(by[a].box, by[b].box)
    pleiades = by["M45 Pleiades"]
    m = next(o for o in objs if o.name == "M45 Pleiades")
    assert pleiades.box[2] <= m.x * doc["size"][0] / doc["width_full"]       # text, then circle, at the right edge


def _render_layout(payload, size, view):
    d, fs, font, small = _fonts(size)
    items = E.visible_items(payload, E.settings(payload, view))
    s = size[0] / payload["image"]["width"]

    def text(it, upper=False):
        n = str(it.get("label"))
        return n.upper() if upper else n

    lbox = O.legend_box(d, font, fs, size, [payload.get("legend") or "x"])
    discs: list = []
    marks, labs = E.layout_items(items, s, size, fs, L.pil_measure(d, font), L.pil_measure(d, small), text,
                                 taken=[lbox], obstacles=discs)
    assert len(discs) == len(marks)
    return [p for p, _, _ in labs], discs, lbox, items


@pytest.mark.parametrize("path", SKY + MOON, ids=lambda p: p.stem)
def test_export_and_moon_render_labels_never_overlap(path):
    doc = _load(path)
    view = {"score": 0} if path.stem.startswith("moon") else None
    placed, discs, lbox, items = _render_layout(doc["payload"], tuple(doc["size"]), view)
    _check(placed, tuple(doc["size"]), discs, extra=[lbox])
    if items:
        assert sum(p.box is not None for p in placed) >= 0.6 * len(placed)


def test_moon_named_overlaps_are_gone():
    doc = _load(FIX / "moon-08-nasa-svs-waxing-gibbous.json")
    placed, _, _, items = _render_layout(doc["payload"], tuple(doc["size"]), {"score": 0})
    by = {items[p.key]["label"]: p for p in placed}
    for a, b in (("Mare Tranquillitatis", "Mare Crisium"), ("Apollo 12", "Apollo 14"), ("Plato", "Montes Teneriffe")):
        for k in (a, b):
            assert k in by
        if by[a].box and by[b].box:
            assert not L.overlap(by[a].box, by[b].box)
    assert by["Mare Tranquillitatis"].box and by["Mare Crisium"].box and by["Apollo 12"].box and by["Apollo 14"].box


def _facet_boxes(payload):
    fs, measure, _ = A.facet_metrics(payload)
    out = []
    for n, it in enumerate(payload["items"]):
        if it.get("label_hidden") or "label_at" not in it:
            continue
        w, _ = measure(it.get("label_text") or str(it.get("label")))
        x, y = it["label_at"]
        out.append((it["id"], (x - w / 2, y - fs, x + w / 2, y + 0.25 * fs)))
    return out


@pytest.mark.parametrize("path", SKY + MOON, ids=lambda p: p.stem)
def test_payload_label_at_never_overlap_at_facet_size(path):
    raw = _load(path)["payload"]
    assert not any(k in it for it in raw["items"] for k in ("label_hidden", "label_text"))   # captured pre-layout
    assert not any("label_at" in it for it in raw["items"] if it.get("shape") != "lines")
    p = A.layout_payload(copy.deepcopy(raw))
    W, H = p["image"]["width"], p["image"]["height"]
    boxes = _facet_boxes(p)
    assert boxes
    # markers as Facet draws them (circle: r; point: at least 0.4 % of the long edge), for items shown by default
    _, _, floor = A.facet_metrics(p)
    discs = []
    for it in E.visible_items(p, E.settings(p, None)):
        if it.get("shape") in ("point", "circle"):
            r = it["r"] if it["shape"] == "circle" else max(it.get("r") or 0, floor)
            discs.append(L.Disc(it["x"], it["y"], r, ring=r > 2 * A.facet_metrics(p)[0], key=it["id"]))
    for i, (ka, a) in enumerate(boxes):
        assert -0.2 <= a[0] and -0.2 <= a[1] and a[2] <= W + 0.2 and a[3] <= H + 0.2, (ka, a)
        inner = (a[0] + 0.1, a[1] + 0.1, a[2] - 0.1, a[3] - 0.1)
        hit = [c.key for c in discs if c.key != ka and L.hits_disc(inner, c)]
        assert not hit, (ka, a, hit[:3])
        for kb, b in boxes[i + 1:]:
            # rounding to 0.1 px may make two touching boxes share an edge
            sh = (b[0] + 0.1, b[1] + 0.1, b[2] - 0.1, b[3] - 0.1)
            assert not L.overlap(a, sh), (ka, a, kb, b)
    shown = {id(it) for it in E.visible_items(p, E.settings(p, None))}
    for it in p["items"]:
        if id(it) in shown or it.get("shape") == "lines":
            assert "label_at" in it or it.get("label_hidden") is True, it["id"]


@pytest.mark.parametrize("name", ["sky-04-orion-rising", "moon-08-nasa-svs-waxing-gibbous"])
def test_payload_first_layout_is_deterministic_and_stable(name):
    raw = _load(FIX / f"{name}.json")["payload"]
    a = A.layout_payload(copy.deepcopy(raw))          # the first layout, from the pre-layout capture
    b = A.layout_payload(copy.deepcopy(raw))
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert json.dumps(a, sort_keys=True) != json.dumps(raw, sort_keys=True)      # it did lay something out
    assert any("label_at" in it for it in a["items"] if it.get("shape") != "lines")
    again = A.layout_payload(copy.deepcopy(a))        # and laying out a laid-out payload changes nothing
    assert json.dumps(again, sort_keys=True) == json.dumps(a, sort_keys=True)


def _mixed_payload():
    """A lines item and a point in the same unknown group at the same score: the sort keys must compare."""
    return {"version": 1, "image": {"width": 1000, "height": 800}, "groups": [{"id": "misc", "default": True}],
            "score": {"min": 0, "max": 100, "default": 0}, "metrics": [],
            "items": [{"id": "fig", "label": "Fig", "group": "misc", "score": 90, "shape": "lines",
                       "segments": [[[100, 100], [300, 200]]], "label_at": [200, 150]},
                      {"id": "pt", "label": "Pt", "group": "misc", "score": 90, "shape": "point",
                       "x": 600, "y": 400, "r": 5}]}


def test_lines_and_point_with_equal_priority_do_not_crash_the_sort():
    p = A.layout_payload(_mixed_payload())
    assert all("label_at" in it for it in p["items"])
    d, fs, font, small = _fonts((1000, 800))
    marks, labs = E.layout_items(p["items"], 1.0, (1000, 800), fs, L.pil_measure(d, font),
                                 L.pil_measure(d, small), lambda it, upper=False: it["label"])
    assert len(labs) == 2 and all(pl.box for pl, _, _ in labs)


# ---------------------------------------------------------------- the routine itself

def _measure(text):
    return 10.0 * len(text), 16.0


SIZE = (400, 300)


@pytest.mark.parametrize("x,y", [(398, 150), (2, 150), (200, 2), (200, 298), (1, 1), (399, 1), (1, 299), (399, 299),
                                 (395, 10), (5, 290)])
def test_marker_at_each_edge_and_corner_goes_inward(x, y):
    p = L.place([L.Request("a", "Pleiades", x, y, 8)], SIZE, _measure, [L.Disc(x, y, 9, key="a")])[0]
    assert p.box is not None and not p.hidden
    assert L.inside(p.box, *SIZE)
    assert not L.hits_disc(p.box, L.Disc(x, y, 8))


def test_right_edge_is_text_then_circle():
    p = L.place([L.Request("a", "M45 Pleiades", 390, 150, 10)], SIZE, _measure)[0]
    assert p.box[2] <= 390 - 10


def test_first_choice_is_right_of_the_marker():
    p = L.place([L.Request("a", "Mars", 100, 100, 5)], SIZE, _measure)[0]
    assert p.box[0] > 105 and p.box[1] < 100 < p.box[3]


def test_crowd_hides_or_shortens_instead_of_overlapping():
    reqs = [L.Request(i, f"NGC {100 + i} Long Cluster Name", 200 + (i % 3), 150 + (i // 3), 3) for i in range(60)]
    discs = [L.Disc(r.x, r.y, 4, key=r.key) for r in reqs]
    out = L.place(reqs, SIZE, _measure, discs)
    assert L.no_overlaps(out)
    assert any(p.hidden for p in out) and any(p.short for p in out)
    assert all(p.text.startswith("NGC") for p in out)
    for p in out:
        assert (p.box is None) == p.hidden


def test_centred_label_slides_along_its_figure():
    taken = [(150, 140, 250, 160)]                 # something already at the centroid
    p = L.place([L.Request("c", "ORION", 200, 150, mode="centred", slide=[(100, 100), (300, 250)])],
                SIZE, _measure, boxes=taken)[0]
    assert p.box is not None and not L.overlap(p.box, taken[0])


def test_centred_label_near_edge_is_pulled_inside():
    p = L.place([L.Request("c", "CASSIOPEIA", 395, 2, mode="centred")], SIZE, _measure)[0]
    assert L.inside(p.box, *SIZE)


def test_short_forms():
    assert L.short_forms("M45 Pleiades") == ["M45"]
    assert L.short_forms("NGC 869 h Persei Cluster") == ["NGC 869"]
    assert L.short_forms("Mare Tranquillitatis") == ["M. Tranquillitatis"]
    assert L.short_forms("Tycho") == [] and L.short_forms("M34") == []


def test_place_is_deterministic():
    reqs = [L.Request(i, f"Star {i}", 50 + 37 * i % 300, 40 + 53 * i % 220, 4) for i in range(40)]
    a = L.place(copy.deepcopy(reqs), SIZE, _measure)
    b = L.place(copy.deepcopy(reqs), SIZE, _measure)
    assert [(p.key, p.box, p.text) for p in a] == [(p.key, p.box, p.text) for p in b]
    assert L.no_overlaps(a)


def test_owner_2026_12_06_faintest_star_cuts_stars_only():
    """Owner 2026-12-06: a menu to pick the faintest star (magnitude). The view's ``star_mag`` hides fainter stars and
    leaves planets and deep-sky objects alone; out-of-range values are clamped; labels saved before carry
    ``values.mag``, so the cut works on them too."""
    from astro_id.export import settings, visible_items
    from astro_id.facet.serve import sky_view

    items = [{"id": "vega", "group": "star", "values": {"mag": 0.03}},
             {"id": "alcor", "group": "star", "values": {"mag": 3.99}},
             {"id": "faint", "group": "star", "values": {"mag": 4.4}},
             {"id": "nomag", "group": "star"},
             {"id": "saturn", "group": "planet", "values": {"mag": 0.9}},
             {"id": "m33", "group": "catalog", "values": {"mag": 5.7}}]
    payload = {"groups": [{"id": g, "default": True} for g in ("star", "planet", "catalog")], "items": items}
    ids = lambda view: [it["id"] for it in visible_items(payload, settings(payload, view))]   # noqa: E731
    assert ids({}) == ["vega", "alcor", "faint", "nomag", "saturn", "m33"]
    assert ids({"star_mag": 4}) == ["vega", "alcor", "nomag", "saturn", "m33"]
    assert ids({"star_mag": 1}) == ["vega", "nomag", "saturn", "m33"]
    assert settings(payload, {"star_mag": 99})["star_mag"] == 6.5
    assert settings(payload, {"star_mag": True})["star_mag"] is None
    assert sky_view({"star_mag": 3, "groups": {"star": True}})["star_mag"] == 3
    assert "star_mag" not in sky_view({"star_mag": "3"})


# ---- label priority (owner 2026-12-15: "for groups give option on priority to change the order, example image 45:
# M45 or collection of stars!"; plan 2026-12-15-label-priority) ----

GROUPS5 = [{"id": g, "default": True} for g in ("constellation", "planet", "catalog", "asterism", "star")]


def _m45_like():
    """A synthetic Pleiades: a deep-sky circle, four member stars inside it, a bright star outside, a figure."""
    items = [{"id": "m45", "label": "M45", "group": "catalog", "shape": "circle", "x": 300, "y": 300, "r": 120,
              "score": 75}]
    for n, (dx, dy) in enumerate([(0, 0), (40, 30), (-50, -20), (20, -60)]):
        items.append({"id": f"s{n}", "label": f"Star{n}", "group": "star", "shape": "point", "x": 300 + dx,
                      "y": 300 + dy, "r": 10, "score": 75, "member_of": "m45", "values": {"mag": 3.0}})
    items.append({"id": "far", "label": "Farstar", "group": "star", "shape": "point", "x": 800, "y": 600, "r": 10,
                  "score": 75, "values": {"mag": 1.0}})
    items.append({"id": "tau", "label": "Taurus", "group": "constellation", "shape": "lines", "score": 90,
                  "segments": [[[600, 100], [900, 200]], [[900, 200], [950, 500]]]})
    return {"image": {"width": 1200, "height": 800}, "groups": GROUPS5, "items": items}


def _labels(payload, view):
    lay = E.screen_layout(payload, view, 1200)
    return sorted(l["text"] for l in lay["labels"]), len(lay["marks"])


def test_label_order_default_is_none_and_normalised():
    p = _m45_like()
    assert E.default_order(p) == ["planet", "constellation", "asterism", "catalog", "star"]
    assert E.settings(p, {})["order"] is None
    assert E.settings(p, {"order": E.default_order(p)})["order"] is None          # the default list = no order
    assert E.settings(p, {"order": "star"})["order"] is None                      # not a list
    # unknown ids dropped, repeats dropped, missing groups appended in the default order
    assert E.settings(p, {"order": ["star", "bogus", "star", 3]})["order"] == [
        "star", "planet", "constellation", "asterism", "catalog"]


def test_label_priority_m45_or_its_stars():
    """Deep-sky first: one M45 label, no member-star labels. Stars first: the member stars' labels, no M45 label
    (its circle still draws). With no order the result is today's (members hidden, M45 named)."""
    p = _m45_like()
    today, marks_today = _labels(p, {})
    assert today == ["Farstar", "M45", "TAURUS"] and marks_today == 2
    dso, marks = _labels(p, {"order": ["catalog", "star"]})
    assert dso == ["Farstar", "M45", "TAURUS"] and marks == 2
    stars, marks = _labels(p, {"order": ["star", "catalog"]})
    assert stars == ["Farstar", "Star0", "Star1", "Star2", "Star3", "TAURUS"]
    assert marks == 6                                      # M45's circle and the four members' markers all draw
    # show_members with deep-sky first: the members draw, but the disc rule keeps their names off
    shown, marks = _labels(p, {"order": ["catalog", "star"], "show_members": True})
    assert shown == ["Farstar", "M45", "TAURUS"] and marks == 6


def test_label_priority_members_follow_rank_only_with_an_order():
    p = _m45_like()
    ids = lambda view: [it["id"] for it in E.visible_items(p, E.settings(p, view))]   # noqa: E731
    assert ids({}) == ["m45", "far", "tau"]
    assert ids({"order": ["catalog", "star"]}) == ["m45", "far", "tau"]
    assert ids({"order": ["star", "catalog"]}) == ["m45", "s0", "s1", "s2", "s3", "far", "tau"]


def test_disc_rule_is_pairwise_and_skips_lines_and_equal_ranks():
    items = [{"group": "catalog", "shape": "circle", "x": 0, "y": 0, "r": 50},
             {"group": "star", "shape": "point", "x": 10, "y": 0, "r": 10},
             {"group": "star", "shape": "point", "x": 60, "y": 0, "r": 10},           # outside the circle
             {"group": "catalog", "shape": "circle", "x": 20, "y": 20, "r": 15},     # same rank as the big circle
             {"group": "constellation", "shape": "lines", "x": 0, "y": 0}]
    assert E.disc_losers(items, ["catalog", "star"]) == {1}
    assert E.disc_losers(items, ["star", "catalog"]) == {0}
    assert E.disc_losers(items, ["constellation", "catalog", "star"]) == {1}     # lines never suppress


def test_label_priority_orders_placement():
    """Two labels with room for one: the group ranked first keeps its name (today: planets before stars)."""
    items = [{"id": "a", "label": "Plan", "group": "planet", "shape": "point", "x": 100, "y": 50, "r": 2, "score": 50},
             {"id": "b", "label": "Star", "group": "star", "shape": "point", "x": 104, "y": 50, "r": 2, "score": 90}]
    big = lambda t: (120, 45)   # noqa: E731

    def kept(order):
        _m, labs = E.layout_items(items, 1.0, (260, 110), 12, big, big, lambda it, upper=False: it["label"],
                                  marker_floor=2, order=order)
        return [p.text for p, _f, _c in labs if p.box is not None]
    assert kept(None) == ["Plan"]
    assert kept(["star", "planet", "constellation", "asterism", "catalog"]) == ["Star"]


def test_sky_view_keeps_the_order():
    from astro_id.facet.serve import sky_view

    assert sky_view({"order": ["star", "catalog", "star", 3, ""]})["order"] == ["star", "catalog"]
    assert "order" not in sky_view({"order": "star"})
