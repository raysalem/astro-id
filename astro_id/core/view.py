"""What a view shows of an annotations payload (ANNOTATIONS.md v1), filtered exactly as Facet's photo layer filters it
for the same ``annotation_view`` (``settingsFromView`` + ``filterAnnotationItems`` in Facet's
``features/photo-detail/annotations.ts``): group toggles, ``score >= slider`` (None = no score filter),
each metric within its slider by the metric's direction, and members hidden while their group item shows unless
``show_members`` (or, astro-id only, a label ``order`` ranks the member's group above the
parent's). ``visible`` is ignored: drawing is the request to draw.
"""
from __future__ import annotations

STAR_MAG_MAX = 6.5   # the faintest star a view may ask for (annotations.STAR_MAG_LIMIT)


GROUP_FIRST = {"planet": 0, "constellation": 1, "asterism": 2}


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
