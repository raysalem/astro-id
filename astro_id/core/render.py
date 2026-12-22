"""Lay out and draw the sky labels a view shows, from an annotations payload (no re-solve): on a picture
(:func:`render_image`) or as plain JSON for a page (:func:`screen_layout`). :mod:`.view` decides what shows.
"""
from __future__ import annotations

from PIL import Image, ImageDraw

from . import labels as L
from .annotations import FACET_LABEL_SCALE, layout_payload, legend_no_grade
from .image import turn_point, turned_size
from .overlay import ASTERISM_LINE, COLORS, LINE, _font, _label, legend_box, ring_obstacle
from .view import GROUP_FIRST, _num, _rank, disc_losers, lines_anchor, settings, visible_items

LIKELY, HIGH = 65, 80


def _tier(score) -> str:
    return "high" if (score or 0) >= HIGH else "likely" if (score or 0) >= LIKELY else "candidate"


def item_marker_r(it: dict, floor: float) -> float:
    return max(float(it.get("r") or 0), floor)


def layout_items(items: list[dict], s: float, size, fs: float, measure_big, measure_small, text,
                 marker_floor: float | None = None, taken: list | None = None, obstacles: list | None = None,
                 order: list[str] | None = None):
    """Marks and placed labels for payload items drawn at scale ``s`` (see :func:`.overlay.layout`).
    ``text(item, upper)`` gives the label text. ``order``: the user's label priority (:func:`label_order`; None =
    the default ranks); with it, labels place in that group order and the disc rule (:func:`disc_losers`) hides
    the losers' labels (markers stay). Returns (marks [(x, y, r, colour)], [(Placement, font, colour)])."""
    floor = fs * 0.6 if marker_floor is None else marker_floor
    marks, reqs, lost = [], [], []
    obstacles = [] if obstacles is None else obstacles
    losers = disc_losers(items, order) if order else set()
    for n, it in enumerate(items):
        col = COLORS["candidate" if it.get("held") else _tier(it.get("score"))]
        sc = -(it.get("score") or 0)
        first = _rank(order, it.get("group")) if order else GROUP_FIRST.get(it.get("group"), 3)
        if it.get("shape") == "lines":
            at, pts = lines_anchor(it)
            if at is None:
                continue
            req = L.Request(n, text(it, upper=it.get("group") == "constellation"), at[0] * s, at[1] * s,
                            mode="centred", slide=[(x * s, y * s) for x, y in pts])
            reqs.append(((first, sc, 0.0, str(it.get("label"))), req, "big", col))   # same key shape as points
            continue
        if not (_num(it.get("x")) and _num(it.get("y"))):
            continue
        x, y = it["x"] * s, it["y"] * s
        r = max((it.get("r") or 0) * s, floor)
        marks.append((x, y, r, col))
        obstacles.append(ring_obstacle(x, y, r, fs, key=n))
        if n in losers:
            lost.append((L.Placement(n, text(it), None, hidden=True), "small", col))
            continue
        reqs.append(((first, sc, -r, str(it.get("label"))), L.Request(n, text(it), x, y, r), "small", col))
    reqs.sort(key=lambda t: t[0])
    measures = {"big": measure_big, "small": measure_small}
    placed, out = list(taken or []), []
    for _, req, fk, col in reqs:
        p = L.place([req], size, measures[fk], obstacles, boxes=placed, fs=fs)[0]
        if p.box is not None:
            placed.append(p.box)
        out.append((p, fk, col))
    return marks, out + lost


SCREEN_FS = 13          # the viewer's label size in CSS pixels (the panel's body text is 13 px)
SCREEN_MAX_W = 4000


def screen_layout(payload: dict, view: dict | None, width: int, *, lines: bool = True, scores: bool = False,
                  fs: int = SCREEN_FS) -> dict:
    """What the standalone viewer draws over a photo shown ``width`` CSS pixels wide, from the stored payload.

    The same filter (:func:`settings`, :func:`visible_items`) and the same collision pass (:func:`layout_items`,
    :mod:`.labels`) as :func:`render_image`, at screen scale and screen font size, so labels never overlap at the
    size they are seen and the viewer places names as Export does. Plain JSON: ``w``/``h`` (the drawing size),
    ``lines`` (``[{kind, segs: [[x1, y1, x2, y2], ...]}]``, empty when ``lines`` is off), ``marks``
    (``[{x, y, r, tier}]``), ``labels`` (``[{text, x, y, w, h, size, tier}]``, ``x``/``y`` = the box's top left) and
    ``shown`` (how many items pass the filter)."""
    img = payload.get("image") if isinstance(payload.get("image"), dict) else {}
    pw, ph = float(img.get("width") or 0), float(img.get("height") or 0)
    width = int(min(max(int(width or 0), 50), SCREEN_MAX_W))
    if pw <= 0 or ph <= 0:
        return {"w": width, "h": 0, "lines": [], "marks": [], "labels": [], "shown": 0}
    s = width / pw
    size = (width, ph * s)
    big, small = _font(fs), _font(max(9, int(round(fs * 0.92))))
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    st = settings(payload, view)
    items = visible_items(payload, st)
    tier_of = {v: k for k, v in COLORS.items()}

    def text(it, upper=False) -> str:
        name = str(it.get("label") or it.get("id") or "")
        name = name.upper() if upper else name
        return f"{name} {int(it['score'])}" if scores and _num(it.get("score")) else name

    out_lines = []
    if lines:
        for it in items:
            if it.get("shape") != "lines":
                continue
            segs = [[round(x1 * s, 1), round(y1 * s, 1), round(x2 * s, 1), round(y2 * s, 1)]
                    for (x1, y1), (x2, y2) in it.get("segments") or []]
            if segs:
                out_lines.append({"kind": "asterism" if it.get("group") == "asterism" else "constellation", "segs": segs})
    marks, labs = layout_items(items, s, size, fs, L.pil_measure(d, big, shadow=2), L.pil_measure(d, small, shadow=2),
                               text, marker_floor=4.0, order=st["order"])
    out_marks = [{"x": round(x, 1), "y": round(y, 1), "r": round(r, 1), "tier": tier_of.get(col, "candidate")}
                 for x, y, r, col in marks]
    out_labels = []
    for p, font_key, col in labs:
        if p.box is None:
            continue
        x0, y0, x1, y1 = p.box
        out_labels.append({"text": p.text, "x": round(x0, 1), "y": round(y0, 1), "w": round(x1 - x0, 1),
                           "h": round(y1 - y0, 1), "size": fs if font_key == "big" else small.size,
                           "tier": tier_of.get(col, "candidate")})
    return {"w": width, "h": round(size[1], 1), "lines": out_lines, "marks": out_marks, "labels": out_labels,
            "shown": len(items)}


def is_upright(payload: dict) -> bool:
    """The payload's pixels are those of the upright photo already (``image.upright``, set by :func:`turn_payload`)."""
    return bool((payload.get("image") or {}).get("upright"))


def turn_payload(payload: dict, orientation: int) -> dict:
    """``payload`` for the picture turned upright (EXIF ``orientation``), marked ``image.upright``, its labels placed
    anew; the original is not changed. A payload that is marked already, or needs no turn, comes back as it is."""
    if orientation == 1 or is_upright(payload):
        return payload
    w, h = payload["image"]["width"], payload["image"]["height"]
    up = 0.375 * FACET_LABEL_SCALE * max(w, h)     # label_at is a baseline; the middle of the word is what turns

    def turn(p):
        return [round(v, 1) for v in turn_point(p[0], p[1], w, h, orientation)]

    items = []
    for it in payload.get("items") or []:
        it = dict(it)
        if _num(it.get("x")) and _num(it.get("y")):
            it["x"], it["y"] = turn((it["x"], it["y"]))
        if it.get("label_at"):
            x, y = turn((it["label_at"][0], it["label_at"][1] - up))
            it["label_at"] = [x, round(y + up, 1)]
        if it.get("segments"):
            it["segments"] = [[turn(a), turn(b)] for a, b in it["segments"]]
        items.append(it)
    nw, nh = turned_size(w, h, orientation)
    return layout_payload({**payload, "image": {**payload["image"], "width": nw, "height": nh, "upright": True},
                           "items": items})


def render_image(im: Image.Image, payload: dict, view: dict | None = None, *, lines: bool = True,
                 scores: bool = False, legend: bool = True) -> int:
    """Draw what ``view`` shows of ``payload`` on the RGB image ``im``; returns the number of items shown.

    ``lines``: constellation / asterism stick figures; ``scores``: the confidence after each name; ``legend``: an
    info box with the payload's legend line (date, time, solver, stars; the solve grade is left out)."""
    pw = (payload.get("image") or {}).get("width") or im.size[0]
    s = im.size[0] / float(pw)
    d = ImageDraw.Draw(im, "RGBA")
    fs = max(14, im.size[0] // 120)
    font, small = _font(fs), _font(int(fs * 0.85))
    lw = max(2, im.size[0] // 1200)
    st = settings(payload, view)
    items = visible_items(payload, st)

    def text(it, upper=False) -> str:
        name = str(it.get("label") or it.get("id") or "")
        name = name.upper() if upper else name
        return f"{name} {int(it['score'])}" if scores and _num(it.get("score")) else name

    figures = [it for it in items if it.get("shape") == "lines"]
    for it in figures:                       # stick figures under everything
        col = ASTERISM_LINE if it.get("group") == "asterism" else LINE
        if lines:
            for (x1, y1), (x2, y2) in it.get("segments") or []:
                d.line([(x1 * s, y1 * s), (x2 * s, y2 * s)], fill=col + (180,), width=lw)

    entries = []
    if legend:
        line = legend_no_grade(payload.get("legend"))   # owner 2026-12-17: no solve grade on the copies
        entries = [line] if line else []
        if scores:
            entries += ["high >= 80", "likely 65-79", "candidate < 65"]
    lbox = legend_box(d, font, fs, im.size, entries)
    marks, labs = layout_items(items, s, im.size, fs, L.pil_measure(d, font), L.pil_measure(d, small), text,
                               taken=[lbox] if lbox else None, order=st["order"])
    for x, y, r, col in marks:
        d.ellipse([x - r, y - r, x + r, y + r], outline=col + (230,), width=lw)
    for p, font_key, col in labs:
        if p.box is not None:
            _label(d, (p.box[0], p.box[1]), p.text, font if font_key == "big" else small, col, im.size)

    if lbox:
        pad, lh = fs // 2, int(fs * 1.25)
        d.rectangle(list(lbox), fill=(0, 0, 0, 170))
        for i, t in enumerate(entries):
            c = COLORS.get(t.split(" ", 1)[0], (230, 230, 230))
            d.text((2 * pad, lbox[1] + pad + i * lh), t, fill=c, font=font)
    return len(items)
