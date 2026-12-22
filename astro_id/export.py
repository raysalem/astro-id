"""Export: burn the sky labels a panel view shows into a JPG copy, from the stored annotations payload.

No re-solve: everything comes from the payload (ANNOTATIONS.md v1) a solve already produced, filtered exactly as
Facet's photo layer filters it for the same ``annotation_view`` (``settingsFromView`` + ``filterAnnotationItems``
in Facet's ``features/photo-detail/annotations.ts``): group toggles, ``score >= slider`` (None = no score filter),
each metric within its slider by the metric's direction, and members hidden while their group item shows unless
``show_members`` (or, astro-id only, a label ``order`` ranks the member's group above the
parent's). ``visible`` is ignored: exporting is the request to draw.
"""
from __future__ import annotations

from pathlib import Path

from PIL import ImageDraw

from .imageio import load_rgb_preview
from . import labels as L
from .annotations import legend_no_grade
from .overlay import ASTERISM_LINE, COLORS, LINE, _font, _label, legend_box, ring_obstacle

LIKELY, HIGH = 65, 80


STAR_MAG_MAX = 6.5   # the faintest star a view may ask for (annotations.STAR_MAG_LIMIT)


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def settings(payload: dict, view: dict | None) -> dict:
    """The payload's defaults with the view laid over them, key by key (out-of-range values clamped)."""
    view = view if isinstance(view, dict) else {}
    groups = {g["id"]: g.get("default") is not False for g in payload.get("groups") or [] if isinstance(g, dict)}
    for gid in groups:
        if isinstance((view.get("groups") or {}).get(gid), bool):
            groups[gid] = view["groups"][gid]
    sc = payload.get("score") if isinstance(payload.get("score"), dict) else None
    score = None
    if sc:
        score = sc.get("default") if _num(sc.get("default")) else sc.get("min", 0)
        if "score" in view and view["score"] is None:
            score = None
        elif _num(view.get("score")):
            score = min(sc.get("max", 100), max(sc.get("min", 0), view["score"]))
    metrics = {}
    for m in payload.get("metrics") or []:
        if not isinstance(m, dict) or "key" not in m:
            continue
        v = (view.get("metrics") or {}).get(m["key"])
        metrics[m["key"]] = (min(m.get("max", v), max(m.get("min", v), v)) if _num(v)
                             else m.get("default") if _num(m.get("default")) else m.get("max"))
    # owner 2026-12-06: "Faintest star" (stars only; planets and deep-sky objects keep the metrics above)
    star_mag = float(min(STAR_MAG_MAX, max(-2.0, view["star_mag"]))) if _num(view.get("star_mag")) else None
    return {"groups": groups, "score": score, "metrics": metrics, "star_mag": star_mag,
            "show_scores": view.get("show_scores") is True, "show_members": view.get("show_members") is True,
            "order": label_order(payload, view.get("order"))}


def default_order(payload: dict) -> list[str]:
    """The payload's group ids in today's label order: planet, constellation, asterism, then the rest as listed."""
    ids = [g["id"] for g in payload.get("groups") or [] if isinstance(g, dict) and isinstance(g.get("id"), str)]
    first = [g for g in sorted(GROUP_FIRST, key=GROUP_FIRST.get) if g in ids]
    return first + [g for g in ids if g not in first]


def label_order(payload: dict, order) -> list[str] | None:
    """The user's label priority (owner 2026-12-15, "M45 or collection of stars"): the view's ``order`` (known
    group ids, first wins), then any group it leaves out in the default order. None when that equals the default:
    None keeps today's placement exactly (no member or disc rule), so a view that never set an order is unchanged."""
    if not isinstance(order, list):
        return None
    base = default_order(payload)
    got: list[str] = []
    for g in order:
        if isinstance(g, str) and g in base and g not in got:
            got.append(g)
    got += [g for g in base if g not in got]
    return None if got == base else got


def _rank(order: list[str], group) -> int:
    return order.index(group) if group in order else len(order)


def visible_items(payload: dict, s: dict) -> list[dict]:
    """The items Facet would draw for these settings."""
    mdefs = [m for m in payload.get("metrics") or [] if isinstance(m, dict)]
    out = []
    for it in payload.get("items") or []:
        if s["groups"].get(it.get("group")) is False:
            continue
        if s["score"] is not None and _num(it.get("score")) and it["score"] < s["score"]:
            continue
        if (s.get("star_mag") is not None and it.get("group") == "star"
                and _num((it.get("values") or {}).get("mag")) and it["values"]["mag"] > s["star_mag"]):
            continue
        ok = True
        for m in mdefs:
            v, lim = (it.get("values") or {}).get(m["key"]), s["metrics"].get(m["key"])
            if _num(v) and _num(lim) and (v < lim if m.get("direction") == "min" else v > lim):
                ok = False
                break
        if ok:
            out.append(it)
    if s["show_members"]:
        return out
    shown = {it.get("id"): it.get("group") for it in out}
    order = s.get("order")
    # a member hides while its group item shows, unless the user ranked the member's group above the parent's
    return [it for it in out if not it.get("member_of") or it["member_of"] not in shown
            or (order and _rank(order, it.get("group")) < _rank(order, shown[it["member_of"]]))]


def _tier(score) -> str:
    return "high" if (score or 0) >= HIGH else "likely" if (score or 0) >= LIKELY else "candidate"


GROUP_FIRST = {"planet": 0, "constellation": 1, "asterism": 2}


def item_marker_r(it: dict, floor: float) -> float:
    return max(float(it.get("r") or 0), floor)


def lines_anchor(it: dict):
    """(anchor, other points along the figure) for a ``lines`` item, in payload pixels."""
    segs = it.get("segments") or []
    at = it.get("label_at")
    if not at:
        if not segs:
            return None, []
        (x1, y1), (x2, y2) = segs[0]
        at = [(x1 + x2) / 2, (y1 + y2) / 2]
    pts = sorted({(float(p[0]), float(p[1])) for sg in segs for p in sg})
    return (float(at[0]), float(at[1])), pts


def disc_losers(items: list[dict], order: list[str]) -> set[int]:
    """Indexes of items whose label the disc rule hides: for each catalog circle and each other point or circle
    whose centre lies inside it, the one whose group ranks lower in ``order`` loses its label (M45 or its stars).
    Pairwise, so the result does not depend on placement order; lines items take no part; same-rank pairs keep
    both."""
    pts = [(n, float(it["x"]), float(it["y"]), _rank(order, it.get("group"))) for n, it in enumerate(items)
           if it.get("shape") != "lines" and _num(it.get("x")) and _num(it.get("y"))]
    out: set[int] = set()
    for a, ax, ay, ar in pts:
        it = items[a]
        if it.get("shape") != "circle" or not _num(it.get("r")) or it["r"] <= 0:
            continue
        for b, bx, by, br in pts:
            if b != a and br != ar and (bx - ax) ** 2 + (by - ay) ** 2 <= float(it["r"]) ** 2:
                out.add(a if ar > br else b)
    return out


def layout_items(items: list[dict], s: float, size, fs: float, measure_big, measure_small, text,
                 marker_floor: float | None = None, taken: list | None = None, obstacles: list | None = None,
                 order: list[str] | None = None):
    """Marks and placed labels for payload items drawn at scale ``s`` (see :func:`astro_id.overlay.layout`).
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
    :mod:`astro_id.labels`) as :func:`render`, at screen scale and screen font size, so labels never overlap at the
    size they are seen and the viewer places names as Export does. Plain JSON: ``w``/``h`` (the drawing size),
    ``lines`` (``[{kind, segs: [[x1, y1, x2, y2], ...]}]``, empty when ``lines`` is off), ``marks``
    (``[{x, y, r, tier}]``), ``labels`` (``[{text, x, y, w, h, size, tier}]``, ``x``/``y`` = the box's top left) and
    ``shown`` (how many items pass the filter)."""
    from PIL import Image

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


def render(src: Path, out: Path, payload: dict, view: dict | None = None, *, lines: bool = True,
           scores: bool = False, legend: bool = True, width: int = 3000) -> dict:
    """Draw what ``view`` shows of ``payload`` on a copy of ``src``; returns {"out", "items"}.

    ``lines``: constellation / asterism stick figures; ``scores``: the confidence after each name; ``legend``: an
    info box with the payload's legend line (date, time, solver, stars; the solve grade is left out)."""
    im = load_rgb_preview(Path(src), width)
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
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=90)
    return {"out": str(out).replace("\\", "/"), "items": len(items)}
