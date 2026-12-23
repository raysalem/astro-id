"""Dust on the camera sensor: soft dark round spots that stay at the same place in photos of different sky.

:class:`DustCheck` takes photos one at a time, for example the photos of a telescope alignment::

    check = DustCheck()
    for path in files:
        check.add(path)
    report = check.report()          # report.spots, report.text

A photo is reduced to about 1200 px and its stars are cut off. A place counts as dark when it is darker than the sky
across it in **every** direction (the mean of two opposite sides, so a slope cancels out): an edge of a tree or a band
of an 8-bit JPEG is not. It is dust when most views show it and all views together show it clearly: at least ``MIN_MARK``, and
more than chance gives in these very photos. Chance is measured by moving each view by a different amount, so that nothing
fixed to the sensor lines up any more.
Photos of the same view count as one, because a cloud or a leaf also stays where
it is while the camera does not move: two photos show one view when their stars are at nearly the same places, or when a
tree or a roof is. With few stars, or with many hot pixels, different views can be taken for one: then more photos are asked for.

What it cannot tell: dust on the sensor from dirt close to it at the back of the lens (the same spots with another lens
mean the sensor), and dirt on the front of the lens, which shows as haze and not as spots. A spot is about 2.7 mm / f-number
wide, so a small aperture shows smaller and darker spots, and faint ones may show only there.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

from .core.image import eight_bit, open_image

EDGE = 1200                          # px, long edge of the reduced photo
RADII = (5, 8, 12, 17, 24)           # px of a spot in the reduced photo: about f/9 to f/1.9 on full frame
MIN_VIEWS = 3
SHARE = 0.6                          # of the views that can show the place
SHOWS = 1.6                          # a view shows the place dark from this many times the local scatter
LEAST = 0.001                        # scatter that is always assumed: 0.1 % of the brightness
MOST = 4.0                           # one view counts for no more than this: a leaf is not dust however dark it is
MIN_MARK, MARGIN = 5.2, 1.15         # all views together: at least this, and this much above what chance gives
KEEP = 5                             # photos of one view that are used
STARS, MATCHES = 150, 10             # stars compared to tell views apart; this many, and a fifth of them, must agree
MOVED = 0.08                         # of the width: views whose stars moved less than this are one view
SOLID, SOLID_AREA = 0.1, 0.01         # a tree or a roof: this much off its surroundings, on this share of the photo
SAME_LOOK = 0.985                    # likeness of the brightness from which two photos without stars are one view
SMALLEST = 200                       # px of the short edge, reduced
DARKEST, BRIGHTEST = 0.002, 0.7      # linear light: outside it a photo shows no spots
_LINEAR = np.where((_v := np.arange(256) / 255.0) <= 0.04045, _v / 12.92, ((_v + 0.055) / 1.055) ** 2.4).astype(np.float32)


@dataclass(frozen=True)
class Spot:
    x: float                         # share of the width and height, from the top left of the photo as stored
    y: float
    width: float                     # share of the photo's width, roughly; a very large spot comes out too small
    depth: float                     # 0.03 = at least 3 % darker than its surroundings (the side where that is least)
    seen: int                        # views that show it
    views: int                       # views that could show it


@dataclass(frozen=True)
class DustReport:
    spots: tuple[Spot, ...]          # deepest first
    views: int
    photos: int
    enough: bool                     # False: too few different views to say anything
    text: str                        # for the screen


@dataclass
class _View:
    stars: np.ndarray                # of the latest photo
    solid: np.ndarray                # where a tree or a roof is
    look: np.ndarray                 # large-scale brightness
    dark: list[np.ndarray]           # of up to KEEP photos


class DustCheck:
    def __init__(self):
        self._photos = 0
        self._shape: tuple[int, int] | None = None
        self._views: list[_View] = []

    def add(self, photo) -> str:
        """A path or an open PIL image. "" or why the photo was left out."""
        img = photo if hasattr(photo, "getexif") else open_image(Path(photo))
        light = _reduce(np.asarray(eight_bit(img).convert("RGB")))
        if min(light.shape) < SMALLEST:
            return "it is too small"
        if self._shape not in (None, light.shape):
            return "its shape is not that of the first photo"
        no_stars = ndi.median_filter(light, 5)
        dark = _darkness(no_stars)
        view = _View(_stars(light, no_stars), _solid(no_stars), _look(no_stars), [dark])
        if not np.isfinite(dark).any() or not view.look.any():
            return "no smooth sky in it"
        self._shape = light.shape
        self._photos += 1
        for known in self._views:
            if _same(known, view, light.shape):
                known.stars = view.stars                    # a long series drifts away from its first photo
                if len(known.dark) < KEEP:
                    known.dark.append(dark)
                return ""
        self._views.append(view)
        return ""

    def report(self) -> DustReport:
        n = len(self._views)
        if n < MIN_VIEWS:
            return DustReport((), n, self._photos, False,
                              f"Dust check: {n} different view(s) of the sky, {MIN_VIEWS} are needed.")
        dark = [v.dark[0] if len(v.dark) == 1 else _median(np.stack(v.dark)) for v in self._views]
        marks = [_mark(d) for d in dark]
        chance = np.median([float(_total([np.roll(m, move, (1, 2)) for m, move in zip(marks, moves)]).max())
                     for moves in _moves(n, self._shape)])
        total = _total(marks)
        total[total < max(MIN_MARK, MARGIN * chance)] = 0
        found: list[Spot] = []
        h, w = self._shape
        best, size = total.max(0), total.argmax(0)
        while best.max() > 0:
            y, x = np.unravel_index(best.argmax(), best.shape)
            r = RADII[size[y, x]]
            here = np.array([d[size[y, x], y, x] for d in dark])
            mark = np.array([m[size[y, x], y, x] for m in marks])
            can = np.isfinite(here)
            top, left = max(0, y - r), max(0, x - r)
            part = total[size[y, x], top:y + r + 1, left:x + r + 1]
            cy, cx = ndi.center_of_mass(np.where(part > 0.8 * part.max(), part, 0))       # the top is flat: its middle
            found.append(Spot((left + cx + 0.5) / w, (top + cy + 0.5) / h, 2 * r / w, float(np.median(here[can])),
                              int((mark[can] > SHOWS).sum()), int(can.sum())))
            away = round(2.2 * r) + 6
            best[max(0, y - away):y + away + 1, max(0, x - away):x + away + 1] = 0
        found.sort(key=lambda q: -q.depth)
        return DustReport(tuple(found), n, self._photos, True, _words(found, n))


def _mark(dark: np.ndarray) -> np.ndarray:
    """Darkness in units of its scatter in the neighbourhood: corners and haze scatter more than the middle."""
    out = np.full_like(dark, np.nan)
    for i, r in enumerate(RADII):
        ok = np.isfinite(dark[i])
        if not ok.any():
            continue
        v = np.where(ok, dark[i], 0)
        s = 1.4826 * float(np.median(np.abs(v[ok]))) + 1e-6
        near = 12 * r + 1
        var = ndi.uniform_filter(np.clip(v, -4 * s, 4 * s) ** 2, near) / np.maximum(
            ndi.uniform_filter(ok.astype(np.float32), near), 0.05)
        out[i] = np.where(ok, np.clip(v / np.sqrt(var + LEAST ** 2), -MOST, MOST), np.nan)
    return out


def _total(marks: list[np.ndarray]) -> np.ndarray:
    """All views together; 0 where too few of them show the place dark."""
    m = np.stack(marks)
    ok = np.isfinite(m)
    can = ok.sum(0)
    seen = (np.where(ok, m, 0) > SHOWS).sum(0)
    total = np.where(ok, m, 0).sum(0) / np.sqrt(np.maximum(can, 1))
    return np.where((can >= MIN_VIEWS) & (seen >= MIN_VIEWS) & (seen >= SHARE * can), total, 0)


def _moves(n: int, shape: tuple[int, int]) -> list[list[tuple[int, int]]]:
    """Ways to move the views so that nothing fixed to the sensor lines up any more; the same ones every time."""
    rng, apart, h, w = np.random.default_rng(1), 3 * RADII[-1], *shape
    out = []
    for _ in range(7):
        moves: list[tuple[int, int]] = []
        for _ in range(200 * n):
            y, x = int(rng.integers(h)), int(rng.integers(w))
            if all(math.hypot(min(abs(y - a), h - abs(y - a)), min(abs(x - b), w - abs(x - b))) > apart for a, b in moves):
                moves.append((y, x))
            if len(moves) == n:
                break
        moves += [(int(rng.integers(h)), int(rng.integers(w))) for _ in range(n - len(moves))]       # very many views
        out.append(moves)
    return out


def _words(spots: list[Spot], views: int) -> str:
    if not spots:
        return f"Dust check: no spots found in {views} views."
    many = "1 dark spot stays" if len(spots) == 1 else f"{len(spots)} dark spots stay"
    return (f"Dust check: {many} at the same place in {views} views, the darkest by at least {100 * spots[0].depth:.0f} %. "
            "Probably dust on the sensor; the same spots with another lens would confirm it.")


def _median(a: np.ndarray) -> np.ndarray:
    """nanmedian along the first axis, NaN where all are NaN, without its warning and much faster."""
    a = np.sort(a, axis=0)                                  # NaN goes last
    n = np.isfinite(a).sum(0)
    lo, hi = np.maximum((n - 1) // 2, 0)[None], np.maximum(n // 2, 0)[None]
    out = (np.take_along_axis(a, lo, 0)[0] + np.take_along_axis(a, np.minimum(hi, len(a) - 1), 0)[0]) / 2
    return np.where(n > 0, out, np.nan)


def _reduce(rgb: np.ndarray) -> np.ndarray:
    """Linear light with a long edge near EDGE (a photo below 1.5 x EDGE stays as it is). In strips, to need less memory."""
    k = max(1, round(max(rgb.shape[:2]) / EDGE))
    h, w = rgb.shape[0] // k, rgb.shape[1] // k
    out = np.empty((h, w), np.float32)
    for top in range(0, h, 64):
        rows = min(64, h - top)
        strip = _LINEAR[rgb[top * k:(top + rows) * k, :w * k]].mean(2)      # three colours: their 8-bit steps differ
        out[top:top + rows] = strip.reshape(rows, k, w, k).mean((1, 3))
    return out


def _look(no_stars: np.ndarray) -> np.ndarray:
    small = ndi.zoom(ndi.gaussian_filter(np.log(no_stars + 1e-4), 12), 48 / max(no_stars.shape), order=1)
    return small - small.mean() if np.ptp(small) > 1e-4 else np.zeros_like(small)


def _solid(no_stars: np.ndarray) -> np.ndarray:
    around = ndi.gaussian_filter(no_stars, 40)
    return np.abs(no_stars - around) > SOLID * around + 1e-4


def _stars(light: np.ndarray, no_stars: np.ndarray) -> np.ndarray:
    """(n, 2) rows and columns of the brightest points."""
    up = ndi.gaussian_filter(light - no_stars, 1)           # one top for each star
    limit = 8 * 1.4826 * float(np.median(np.abs(up))) + 1e-4
    y, x = np.nonzero((up > limit) & (up == ndi.maximum_filter(up, 7)))
    best = np.argsort(-up[y, x], kind="stable")[:STARS]
    return np.column_stack((y[best], x[best]))


def _same(a: _View, b: _View, shape: tuple[int, int]) -> bool:
    """One view: a tree or a roof is at the same place, or many stars moved by one and the same small distance. Without stars:
    the same large-scale brightness."""
    both, either = np.count_nonzero(a.solid & b.solid), np.count_nonzero(a.solid | b.solid)
    if both > SOLID_AREA * a.solid.size and both > 0.5 * either:
        return True                                         # the camera did not move, whatever the stars did
    n = min(len(a.stars), len(b.stars))
    if n < MATCHES:
        return float(np.corrcoef(a.look.ravel(), b.look.ravel())[0, 1]) > SAME_LOOK
    move = (b.stars[:, None] - a.stars[None]).reshape(-1, 2)
    far = round(MOVED * shape[1])
    move = move[np.abs(move).max(1) <= far] + far
    votes = np.zeros((2 * far + 1,) * 2, np.float32)
    np.add.at(votes, (move[:, 0], move[:, 1]), 1)
    return float(ndi.uniform_filter(votes, 7, mode="constant").max()) * 49 > max(MATCHES, 0.2 * n)


def _darkness(no_stars: np.ndarray) -> np.ndarray:
    """(radii, rows, columns): how much darker each place is than the sky across it, in the direction where that is least;
    NaN = cannot tell."""
    out = np.full((len(RADII), *no_stars.shape), np.nan, np.float32)
    for i, r in enumerate(RADII):
        middle = ndi.gaussian_filter(no_stars, 0.45 * r)
        far = round(1.9 * r)
        near = round(far / math.sqrt(2))
        sides = np.full((8, *no_stars.shape), np.nan, np.float32)
        for j, (dy, dx) in enumerate(((0, far), (near, near), (far, 0), (near, -near), (0, -far), (-near, -near),
                                      (-far, 0), (-near, near))):
            to = tuple(slice(max(0, -d), n - max(0, d)) for d, n in zip((dy, dx), no_stars.shape))
            of = tuple(slice(max(0, d), n - max(0, -d)) for d, n in zip((dy, dx), no_stars.shape))
            sides[j][to] = middle[of]
        low, high = sides.min(0), sides.max(0)              # NaN at the border of the photo
        across = (sides[:4] + sides[4:]) / 2                # two opposite sides: a slope of the sky cancels out
        with np.errstate(all="ignore"):
            rel = 1 - middle / across.min(0)
            ok = (low > DARKEST) & (high < BRIGHTEST) & (high < 1.35 * low)       # smooth sky around it
        out[i] = np.where(ok, rel, np.nan)
    return out


def main(argv=None) -> int:
    """``python -m astro_id.dust FOLDER_OR_PHOTOS``"""
    import argparse
    import json
    from dataclasses import asdict

    ap = argparse.ArgumentParser(prog="python -m astro_id.dust", description="Look for dust on the camera sensor.")
    ap.add_argument("photos", nargs="+", type=Path, help="photos of different parts of the sky, or a folder of JPEGs")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    ap.add_argument("--map", type=Path, help="also save the first photo that was used, with the spots circled, as this JPEG")
    args = ap.parse_args(argv)
    if args.map and (args.map.exists() or not args.map.parent.is_dir()):
        ap.error(f"--map: {args.map} exists already, or its folder does not")
    paths = [q for p in args.photos for q in (sorted(f for f in p.iterdir() if f.suffix.lower() in (".jpg", ".jpeg"))
                                              if p.is_dir() else [p])]
    check, used = DustCheck(), []
    for path in paths:
        try:
            why = check.add(path)
        except (OSError, ValueError) as exc:
            why = f"cannot be read ({exc})"
        if why:
            print(f"left out: {path.name}: {why}")
        else:
            used.append(path)
    report = check.report()
    if args.json:
        print(json.dumps(asdict(report), indent=1))
    else:
        print(report.text)
        for n, s in enumerate(report.spots, 1):
            print(f"{n:3d}  {100 * s.x:5.1f} % from the left, {100 * s.y:5.1f} % from the top, at least {100 * s.depth:.1f} % darker, "
                  f"in {s.seen} of {s.views} views")
    if args.map and report.spots:
        _draw(used[0], report, args.map)
        print(args.map)
    return 0 if report.enough else 1


def _draw(photo: Path, report: DustReport, out: Path) -> None:
    from PIL import ImageDraw, ImageFont

    img = eight_bit(open_image(photo)).convert("RGB")
    img.thumbnail((2400, 2400))
    d, font = ImageDraw.Draw(img), ImageFont.load_default(28)
    for n, s in enumerate(report.spots, 1):
        x, y, r = s.x * img.width, s.y * img.height, max(18.0, s.width * img.width * 0.75)
        d.ellipse((x - r, y - r, x + r, y + r), outline=(255, 220, 0), width=3)
        d.text((x + r + 4, y - 16), str(n), fill=(255, 220, 0), font=font)
    img.save(out, "JPEG", quality=90)


if __name__ == "__main__":
    raise SystemExit(main())
