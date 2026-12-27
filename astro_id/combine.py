"""Combine many photos of one field into one: cull, line up, average, take satellites and planes out.

:class:`PhotoStack` takes photos one at a time, so a program can show the picture while it grows::

    stack = PhotoStack(solve=lambda path, cancel: core.plate_solve(path, cancel=cancel))     # solve is optional
    for n, path in enumerate(files):
        stack.add(n, path)
        show(stack.picture(), stack.verdicts())
    stack.finish()                        # reads the photos again and leaves out what only one of them shows
    stack.save(folder, "M45")             # M45.jpg to look at, M45.fits with linear light

The parts that exist are used, not written again: star detection (``core.stars``), the shift vote and first fit
(``stack.register``), photo quality (``quality``), cull rules (``cull``). New here is the pixel work:

- **Line up:** the stars of a photo are matched to the reference photo's, starting from where the previous photo was, and
  a cubic polynomial is fitted. That follows field rotation, the wide-angle projection and lens distortion, which no
  shift-and-rotate can (26 px off in the corners at 24 mm after 1 degree of drift). ``solve`` is asked for the reference
  photo, and for a photo whose stars could not be matched.
  Red and blue are read where the photo's own stars show them beside green (``_colour_shift``), in the same step.
- **Add up:** in linear light (a RAW file has it; from a JPEG, sRGB is undone; not both kinds in one stack), sky
  level and slope matched to the reference, weighted by 1 / noise^2. Memory does not grow with the number of photos; a
  photo can be taken out again.
- **finish():** a pixel of a photo that is ``CLIP`` sigma away from the mean of all the *other* photos is left out.
  Where two trails cross in a small stack both can stay.

- **Picture:** the smooth sky glow is taken off and faint light raised (``stretch``). ``linear()`` and the FITS file keep it.

The framing is the reference photo's: the first sharp one (``_sharp``). Not thread-safe: one thread at a time.
"""
from __future__ import annotations

import io
import logging
import math
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.interpolate import RectBivariateSpline
from scipy.spatial import cKDTree

from .core.image import eight_bit, open_image
from .core.solve import safe_world2pix
from .core.stars import detect, fwhm_estimate
from .cull import cull_session
from .imageio import RAW_EXT, load_camera, load_linear
from .quality import GRADE_B, measure_arrays
from .stack import register

log = logging.getLogger("astro_id")

MAX_EDGE = 4800          # the stack's long edge; a larger photo is halved (61 MP: 9504 -> 4752 px)
GRID = 64                # px between the points where the mapping is worked out; a spline fills in the rest
BRIGHT = 200             # stars that vote for the shift
FIRST_SHIFT, WIDE_SHIFT = 0.03, 0.15     # searched around the previous photo's place, as a share of the diagonal
MIN_PAIRS, QUADRATIC_PAIRS, CUBIC_PAIRS = 15, 40, 150
MAX_RMS = 1.0            # stack px: a looser fit would blur the stars
MIN_SHARED = 0.4         # share of the reference's bright stars inside the photo that must be found in it
MIN_SPREAD = 4           # ... in at least this many ninths of the picture (lamps and roofs fill fewer), or 3 where the
#                          reference has stars in no more
SKY_SHARED, SKY_BRIGHT = 0.8, 50         # ... or this share of the 50 brightest in each of MIN_SPREAD ninths: lit leaves and
#                          a house can be most of the brightest points (real RAW photos: 34-37 % of the 200 brightest
#                          found, but 94-100 % in the four ninths of open sky; a wrong match gives 6 % at most)
SOLVES = 2               # tries per photo: a solver that ran out of time may do better once
STILL = 2.0              # px: matched points that moved less than this may be lamps, not stars
LAMPS_LEFT = 0.7         # a ninth with stars where this share of the reference's points moved: the sky went, lamps stayed
LAMP_STARS = 2 * BRIGHT  # ... counted on this many of its brightest: noise detections are lost between any two photos
FILLED, FILLED_MIN = 0.25, 5   # a ninth has stars with this share of the mean of the three fullest, and this many points
REFERENCE_STARS = 40     # a reference has this many or more; how many a good photo shows depends on lens and sky
SOFT_PX = 16.0           # through a telescope all stars are wide: this wide is accepted when three photos agree
EMPTY = 0.05             # no photo weighs under 0.1, so less than this is what rounding left of photos taken out
CLIP = 4.0
CLIP_MIN_PHOTOS = 4      # with fewer there is nothing to compare a pixel with
CELL = 96                # px, for the sky level and slope
COLOUR_STARS, COLOUR_RADIAL = 12, 40     # stars to measure the shift between the colours; ... and how it grows outward
COLOUR_SCATTER = 0.5     # stack px: stars that agree less than this (median) say nothing about the lens
COLOUR_LEAST = 0.05      # stack px: a smaller shift is not worth touching the photo
SKY_ROUGH = 1.6          # a tile this many times as uneven as calm sky of its brightness is house, tree or a trail of them
SKY_TILES = 30           # sky tiles that carry a third-order curve
COLOUR_BLUR = 1.3        # px: the picture takes colour, not brightness, from this much around a pixel
SKY_ABOVE_BLACK = 8.0    # times the noise: black lies this far under the sky, so the noise stays a few gray steps
_LINEAR = np.where((_v := np.arange(256) / 255.0) <= 0.04045, _v / 12.92, ((_v + 0.055) / 1.055) ** 2.4).astype(np.float32)
_ENCODED = (255 * np.where((_v := np.arange(65536) / 65535.0) <= 0.0031308, 12.92 * _v,
                           1.055 * _v ** (1 / 2.4) - 0.055)).astype(np.float32)      # linear 16-bit -> sRGB 0-255
_WORKERS = min(8, os.cpu_count() or 1)
NO_MEMORY = "There was not enough memory for this photo."


@dataclass(frozen=True)
class Verdict:
    used: bool
    reason: str = ""             # why not, or why it is used although the rules say no; "" when all is well
    quality: dict | None = None  # quality.measure_arrays of the middle of the photo; "detected": in the whole photo
    usable: bool = True          # False: no choice can bring it in


@dataclass
class _Photo:
    path: Path
    size: tuple[int, int] = (0, 0)
    quality: dict | None = None
    xy: np.ndarray | None = None         # stars, stack px, brightest first
    psf: float = 2.0
    problem: str = ""                    # cannot be used at all
    coef: np.ndarray | None = None       # reference px -> this photo's px
    colour: np.ndarray | None = None     # red and blue beside green (_colour_shift); None: not measured
    matrix: np.ndarray | None = None     # the pixels' colours -> linear sRGB; None: they are sRGB
    sky: np.ndarray | None = None        # (3 colours, 3): level and slopes to take off
    weight: float = 0.0
    choice: bool | None = None
    solution: object | None = None
    added: bool = field(default=False)
    usable: bool = True
    stuck: bool = False                  # in the sum, and its file is gone
    solves: int = 0
    short: bool = False                  # only memory was missing: it is tried again

    @property
    def raw(self) -> bool:
        return self.path.suffix.lower() in RAW_EXT


def _ninths(xy: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """Which ninth of the picture (0-8) each point is in."""
    h, w = shape
    return np.clip((3 * xy / (w, h)).astype(int), 0, 2) @ (3, 1)


def _filled(ninth: np.ndarray) -> np.ndarray:
    """The ninths that have stars, not a speck of noise on dark ground: ``FILLED`` of the mean of the three fullest."""
    counts = np.bincount(ninth, minlength=9)
    return np.flatnonzero(counts >= max(FILLED_MIN, FILLED * np.sort(counts)[-3:].mean()))


def _terms(n_pairs: int) -> int:
    return 10 if n_pairs >= CUBIC_PAIRS else 6 if n_pairs >= QUADRATIC_PAIRS else 3


class PhotoStack:
    def __init__(self, solve=None, rule: dict | None = None):
        """``solve(path, cancel)`` gives a solved ``core.Solution`` or None. ``rule``: a cull rule (``cull.py``)."""
        self._solve, self._rule = solve, rule
        self._photos: dict[int, _Photo] = {}
        self.reference: int | None = None
        self._reduce = 1
        self._shape = (0, 0)                     # rows, columns of the stack
        self._last: np.ndarray | None = None     # the mapping of the photo lined up last
        self._ref_sky: np.ndarray | None = None  # sky of the reference per cell
        self._sum = self._weight = self._square = None
        self._clean: tuple[np.ndarray, np.ndarray] | None = None     # finish(): sum and weight without outliers
        self._lined_up: tuple | None = None      # (photo, its mapping, pixels, where) of _line_up: _pixels is next to ask
        self._hopeless = False                   # finish() found no photo to start from
        self.note = ""                           # what finish() could not do, in plain words

    # ---- photos in, verdicts out ------------------------------------------------------------------------------

    def add(self, key: int, path: Path, cancel=None) -> None:
        """Measure the photo and use it if it is good. A bad or unreadable photo gets a verdict, never an error."""
        p = self._photos[key] = _Photo(Path(path))
        self._clean, self._hopeless = None, False
        rgb = self._measure(p)
        if rgb is None:
            return
        self._place(key, rgb, cancel)
        self._update(cancel, {key: rgb})
        self._lined_up = None

    def _measure(self, p: _Photo) -> np.ndarray | None:
        """Its pixels, after its quality and stars were measured; None: it has a problem now."""
        try:
            rgb, gray, reduce = self._read(p)
            with ThreadPoolExecutor(2) as pool:                    # the slow half: 1.5 and 5 s on a laptop
                quality = pool.submit(self._quality, gray, reduce)
                stars = pool.submit(self._stars, gray)
                measured, (xy, psf) = quality.result(), stars.result()
            colour = _colour_shift(rgb, xy, psf)
        except Exception as exc:  # noqa: BLE001 - any broken file
            self._failed(p, exc, "The photo could not be read.")
            return None
        measured["detected"] = len(xy)                             # the rules count the stars of a whole photo
        p.quality, p.xy, p.psf, p.colour = measured, xy, psf, colour
        return rgb

    def _place(self, key: int, rgb: np.ndarray | None, cancel) -> None:
        """Line the photo up, or start the stack with it. ``rgb``: its pixels if they are at hand."""
        try:
            if self.reference is not None:
                self._line_up(key, self._read(self._photos[key])[0] if rgb is None else rgb, cancel)
            elif not _stopped(cancel):
                first = key if _sharp(self._photos[key]) else self._soft_reference()
                if first is not None:
                    self._start(first, rgb if first == key else None, cancel)
        except Exception as exc:  # noqa: BLE001 - one photo must not cost the others
            self._failed(self._photos[key], exc, "Something went wrong with this photo.")

    @staticmethod
    def _failed(p: _Photo, exc: Exception, text: str) -> None:
        """The photo is out. Not for good when only memory was missing: ``choose()`` and ``finish()`` try it again."""
        p.short = _no_memory(exc)
        log.warning("%s: %s (%s: %s)", p.path.name, text, type(exc).__name__, exc, exc_info=None if p.short else exc)
        p.problem, p.usable = (NO_MEMORY, True) if p.short else (text, False)
        p.coef = None

    def _again(self, p: _Photo) -> np.ndarray | None:
        """Forget that memory was missing; the pixels if the photo had to be measured."""
        p.short, p.stuck, p.problem = False, False, ""
        return self._measure(p) if p.xy is None else None

    def choose(self, key: int, use: bool | None, cancel=None) -> None:
        """A person's choice for one photo; None: the rules decide again. Slow when the photo was not lined up yet."""
        p = self._photos[key]
        p.choice = use
        if p.short and (use is not False or p.stuck):
            rgb = self._again(p)
            if p.xy is not None and p.coef is None:
                self._place(key, rgb, cancel)
        elif use and p.usable and p.xy is not None and p.coef is None and self.reference is not None:
            ref = self._photos[self.reference]
            ref.solution = ref.solution or self._ask(ref, cancel)
            try:
                self._line_up(key, self._read(p)[0], cancel)
            except Exception as exc:  # noqa: BLE001
                self._failed(p, exc, "Something went wrong with this photo.")
            p.usable = p.short or p.coef is not None or _stopped(cancel) or self._solve_may_help(p)
        self._clean = None
        self._update(cancel, {})
        self._lined_up = None

    def verdicts(self) -> dict[int, Verdict]:
        rules = self._rules()
        return {key: self._verdict(key, p, rules) for key, p in self._photos.items()}

    def solution(self, key: int):
        return self._photos[key].solution if key in self._photos else None

    @property
    def reference_solution(self):
        return None if self.reference is None else self._photos[self.reference].solution

    @property
    def used(self) -> int:
        return sum(p.added for p in self._photos.values())

    def _rules(self) -> dict[int, dict]:
        """The cull verdicts, each photo against all of them: they can change while photos arrive."""
        return cull_session({k: p.quality for k, p in self._photos.items() if p.quality}, self._rule)["frames"]

    def _verdict(self, key: int, p: _Photo, rules: dict) -> Verdict:
        checks = rules[key]["checks"] if key in rules else []
        bad = _plain(checks[0]) if checks else ""          # the first says it: a blurred photo also shows fewer stars
        if p.stuck:
            return Verdict(True, "It could not be taken out: " + ("there was not enough memory." if p.short else
                                                                  "its file cannot be read any more."), p.quality)
        if p.problem:                                              # "out of focus" says more than "no stars matched"
            return Verdict(False, bad or p.problem, p.quality, p.usable)
        if p.coef is None:
            return Verdict(False, bad or ("Too few clear stars to line the photos up." if self._hopeless else
                                          "Waiting for the first good photo."), p.quality)
        if p.choice is None:
            return Verdict(not bad, bad, p.quality)
        return Verdict(p.choice, (f"Used by choice. {bad}".strip() if bad else "") if p.choice else "Left out by choice.",
                       p.quality)

    # ---- one photo ----------------------------------------------------------------------------------------------

    def _read(self, p: _Photo) -> tuple[np.ndarray, np.ndarray, int]:
        """(RGB at stack scale, uint8 sRGB or from RAW uint16 linear in the camera's colours; its gray with the sRGB curve
        as float, 0-255; how much smaller than the photo)."""
        if p.raw:
            rgb, p.size, reduce, p.matrix = load_camera(p.path, MAX_EDGE)
            return rgb, _ENCODED[rgb] @ np.float32([0.299, 0.587, 0.114]), reduce      # the weights of convert("L")
        with open_image(p.path) as im:
            w, h = p.size = im.size
            reduce = max(1, math.ceil(max(w, h) / MAX_EDGE))
            size = (w // reduce, h // reduce)
            if reduce > 1 and im.format == "JPEG":
                im.draft("RGB", size)
            im = eight_bit(im)
            im = (im.convert("L") if im.mode == "F" else im).convert("RGB")
            if im.size != size:
                im = im.resize(size, Image.BOX)
            return np.asarray(im), np.asarray(im.convert("L"), dtype=np.float32), reduce

    @staticmethod
    def _quality(gray: np.ndarray, reduce: int) -> dict:
        """Of the middle half: a quarter of the time, and corner stars say more about the lens than about focus."""
        h, w = gray.shape
        return measure_arrays(gray[h // 4:h - h // 4, w // 4:w - w // 4], None, None, 255.0, reduce=reduce)

    @staticmethod
    def _stars(gray: np.ndarray) -> tuple[np.ndarray, float]:
        det = detect(gray, sigma=5.0, smooth=1.0, cell=max(32, gray.shape[1] // 75))
        return np.c_[det.x, det.y][det.order_by_brightness()], max(2.0, fwhm_estimate(det)) if len(det) else 2.0

    def _soft_reference(self) -> int | None:
        """Three photos with the same wide stars: that is this telescope and this air, not one photo out of focus."""
        wide = sorted((p.quality["fwhm_px"], k) for k, p in self._ready().items()
                      if p.quality["fwhm_px"] <= SOFT_PX and (p.quality["elongation"] or 1.0) <= GRADE_B["elongation"])
        return next((k for (w, k), (w3, _) in zip(wide, wide[2:]) if w3 <= 1.3 * w), None)

    def _ready(self) -> dict[int, _Photo]:
        return {k: p for k, p in self._photos.items() if p.quality and p.quality["fwhm_px"] and len(p.xy) >= MIN_PAIRS}

    def _start(self, key: int, rgb: np.ndarray | None, cancel) -> None:
        """This photo is the reference; the ones that waited are lined up with it."""
        p = self._photos[key]
        if rgb is None:
            rgb = self._read(p)[0]
        self._reduce, self._shape = max(1, math.ceil(max(p.size) / MAX_EDGE)), rgb.shape[:2]
        linear = _light(rgb)                       # what needs memory comes first: the stack starts whole or not at all
        self._ref_sky, self._ref_noise = _cells(linear), _noise(linear)
        del linear
        self._sum = np.zeros((*self._shape, 3), np.float32)
        self._weight = np.zeros(self._shape, np.float32)
        self._square = np.zeros(self._shape, np.float32)
        p.solution = p.solution or self._ask(p, cancel)
        p.coef = self._last = _identity(self._norm(np.zeros((1, 2))).shape[1])
        p.sky, p.weight = np.zeros((3, 3), np.float32), 1.0
        p.colour = np.zeros((2, 5)) if p.colour is None else p.colour
        self.reference = key
        self._join(cancel)

    def _join(self, cancel) -> None:
        """Line up the photos that came before the reference, or were interrupted."""
        for k, p in self._photos.items():
            if p.xy is not None and p.coef is None and not p.problem and p.usable and not _stopped(cancel):
                try:
                    self._line_up(k, self._read(p)[0], cancel)
                except Exception as exc:  # noqa: BLE001
                    self._failed(p, exc, "Something went wrong with this photo.")

    def _ask(self, p: _Photo, cancel):
        if self._solve is None or p.solves >= SOLVES or _stopped(cancel):
            return None
        try:
            sol = self._solve(p.path, cancel)
        except Exception as exc:  # noqa: BLE001 - the stars alone line most photos up; a plate is not worth a photo
            log.warning("%s: the solver failed (%s: %s)", p.path.name, type(exc).__name__, exc)
            sol = None
        p.solves += not _stopped(cancel)
        if sol is None or not sol.solved:
            return None
        if sol.width and (sol.width, sol.height) != p.size:        # made from a smaller JPEG of this RAW
            log.warning("%s: its solution is for another picture size", p.path.name)
            return None
        return sol

    def _solve_may_help(self, p: _Photo) -> bool:
        ref = self._photos[self.reference]
        return (self._solve is not None and p.solution is None and p.solves < SOLVES
                and (ref.solution is not None or ref.solves < SOLVES))

    def _line_up(self, key: int, rgb: np.ndarray, cancel) -> None:
        p, ref = self._photos[key], self._photos[self.reference]
        p.problem = ""
        if p.raw != ref.raw:
            p.usable = False
            p.problem = ("This is a RAW file and the first photo is not" if p.raw else
                         "The first photo is a RAW file and this one is not") + ": they cannot be mixed in one picture."
            return
        if p.size != ref.size:
            p.usable = False
            p.problem = f"Another picture size ({p.size[0]} x {p.size[1]}) than the first photo."
            return
        coef = self._by_stars(ref, p)
        # a solve is slow: only when it can help, and not for a photo the rules leave out anyway
        if coef is None and ref.solution is not None and (p.choice or not self._rules()[key]["checks"]):
            p.solution = p.solution or self._ask(p, cancel)
            if _stopped(cancel):
                return
            coef = self._by_solution(ref, p)
            p.usable = coef is not None or self._solve_may_help(p)
        if coef is None:
            p.problem = "It could not be lined up with the first photo: too few of the same stars."
            return
        p.coef = self._last = coef
        p.colour = ref.colour if p.colour is None else p.colour    # kept: what goes in must come out the same
        self._lined_up = None                              # before memory is asked for
        warped, inside = self._warp(p, rgb)
        p.sky = self._sky_difference(warped, inside)
        if p.sky is None:
            p.problem, p.coef, p.usable = "It hardly overlaps with the first photo.", None, False
            return
        p.weight = float(np.clip((self._ref_noise / max(_noise(_light(rgb)), 1e-6)) ** 2, 0.1, 10.0))
        self._lined_up = p, coef, warped, inside

    def _norm(self, xy: np.ndarray) -> np.ndarray:
        """The polynomial's terms at reference px ``xy``, lowest first."""
        h, w = self._shape
        x, y = (xy[:, 0] - w / 2) / (w / 2), (xy[:, 1] - h / 2) / (w / 2)
        return np.stack([np.ones_like(x), x, y, x * x, x * y, y * y, x ** 3, x * x * y, x * y * y, y ** 3], axis=1)

    def _at(self, coef: np.ndarray, xy: np.ndarray) -> np.ndarray:
        """Reference px -> the photo's px: a shift from the same place, so a small one keeps its precision."""
        return xy + self._norm(xy) @ coef

    def _by_stars(self, ref: _Photo, p: _Photo) -> np.ndarray | None:
        """The mapping by star pattern alone. On a mount that stands still, lamps and roofs stand still while the stars
        move. So when several points stayed in place, the match without them counts: with them the lamps can win, or the
        curve bends to please both."""
        psf = max(ref.psf, p.psf)
        found = self._search(ref.xy, p.xy, psf, p.path.name)
        gone = np.isinf(cKDTree(p.xy).query(ref.xy, distance_upper_bound=STILL)[0])
        if (~gone).sum() < MIN_PAIRS:
            return None if found is None else found[0]
        new = np.isinf(cKDTree(ref.xy).query(p.xy, distance_upper_bound=STILL)[0])
        moving = self._search(ref.xy[gone], p.xy[new], psf, p.path.name)
        moved = found is None or np.median(np.hypot(*(self._norm(ref.xy) @ found[0]).T)) >= STILL
        if moving is None:                     # nothing moved: right unless whole parts of the sky went, the lamps stayed
            return found[0] if not moved and not self._sky_went(ref.xy[:LAMP_STARS], gone[:LAMP_STARS]) else None
        return moving[0] if moved or 3 * moving[1] >= found[1] else found[0]

    def _sky_went(self, xy: np.ndarray, gone: np.ndarray) -> bool:
        """Judged by place: faint stars that are not found again go evenly (39-43 % in real photos, however well lined
        up); when the stars moved and lamps stood still, ninths with stars lose nearly all of them (about 80 %). ``xy``:
        the brightest only, as a noisy photo loses most of its faint points (golden 03: 69 % of all, 6 % of the 400
        brightest)."""
        ninth = _ninths(xy, self._shape)
        return any(gone[ninth == n].mean() >= LAMPS_LEFT for n in _filled(ninth))

    def _search(self, a: np.ndarray, b: np.ndarray, psf: float, name: str) -> tuple[np.ndarray, int] | None:
        """(mapping, matched stars) from stars ``a`` of the reference to stars ``b``, both brightest first."""
        if len(a) < MIN_PAIRS or len(b) < MIN_PAIRS:
            return None
        h, w = self._shape
        for share in (FIRST_SHIFT, WIDE_SHIFT):
            for start in (self._last, np.zeros_like(self._last)):
                there = self._at(start, a)
                m = register(there, there[:BRIGHT], b, b[:BRIGHT], w, h, psf, share * math.hypot(w, h))
                if m is None:
                    continue
                fit = self._fit(a, b, np.stack(m.apply(there[:, 0], there[:, 1]), axis=1), name)
                if fit is not None:
                    return fit
        return None

    def _by_solution(self, ref: _Photo, p: _Photo) -> np.ndarray | None:
        """Both plates say where a reference star is on this photo; the stars found there make it exact."""
        if ref.solution is None or p.solution is None:
            return None
        k = self._reduce
        full = (ref.xy + 0.5) * k - 0.5
        ra, dec = ref.solution.wcs.all_pix2world(full[:, 0], full[:, 1], 0)
        x, y = safe_world2pix(p.solution.wcs, ra, dec, *p.size)
        guess = (np.stack([x, y], axis=1) + 0.5) / k - 0.5
        fit = self._fit(ref.xy, p.xy, guess, p.path.name)
        return None if fit is None else fit[0]

    def _fit(self, a: np.ndarray, b: np.ndarray, guess: np.ndarray, name: str) -> tuple[np.ndarray, int] | None:
        """The polynomial through the pairs of ``a`` (reference) and ``b`` near ``guess``, and how many; None if they do
        not prove the match."""
        h, w = self._shape
        tree, basis = cKDTree(b), self._norm(a)
        coef = np.zeros((basis.shape[1], 2))
        for radius in (6.0, 3.0, 2.0, 2.0):
            known = np.isfinite(guess).all(axis=1)
            d, i = tree.query(np.where(known[:, None], guess, -1e6), distance_upper_bound=radius)
            ok = np.isfinite(d)
            if ok.sum() < MIN_PAIRS:
                return None
            n = _terms(int(ok.sum()))
            coef[:] = 0
            coef[:n] = np.linalg.lstsq(basis[ok, :n], b[i[ok]] - a[ok], rcond=None)[0]
            guess = a + basis @ coef
        rms = float(np.sqrt(np.mean(np.sum((guess[ok] - b[i[ok]]) ** 2, axis=1))))
        first = guess[:BRIGHT]
        visible = ((first > 8) & (first < (w - 8, h - 8))).all(axis=1)
        found = np.isfinite(tree.query(first[visible], distance_upper_bound=3.0)[0]) if visible.any() else np.zeros(1)
        ninth = _ninths(a, self._shape)
        spread = np.unique(ninth[ok])
        log.info("%s: %d stars matched, %.2f px, %.0f%% of the bright ones", name, ok.sum(), rms, 100 * found.mean())
        shared = found.mean() >= MIN_SHARED or self._sky_shared(guess, ninth, tree) >= MIN_SPREAD
        good = rms <= MAX_RMS and shared and len(spread) >= max(3, min(MIN_SPREAD, len(_filled(ninth))))
        return (coef, int(ok.sum())) if good else None

    def _sky_shared(self, there: np.ndarray, ninth: np.ndarray, tree: cKDTree) -> int:
        """In how many ninths nearly all of the brightest stars are found again. ``there``: where the reference's stars
        should be on the photo, brightest first."""
        h, w = self._shape
        visible = ((there > 8) & (there < (w - 8, h - 8))).all(axis=1)
        parts = [there[visible & (ninth == n)][:SKY_BRIGHT] for n in range(9)]
        return sum(len(part) >= MIN_PAIRS and np.isfinite(tree.query(part, distance_upper_bound=3.0)[0]).mean() >= SKY_SHARED
                   for part in parts)

    # ---- pixels -------------------------------------------------------------------------------------------------

    def _warp(self, p: _Photo, rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(the photo in linear light on the reference's pixels, where it has any). Red and blue are read where they
        fell on this photo, so all is put right by one interpolation."""
        ref = self._photos[self.reference]
        h, w = self._shape
        if p.matrix is not None and ref.matrix is not None and not np.allclose(p.matrix, ref.matrix):    # another camera
            rgb = _light(rgb) @ (np.linalg.inv(ref.matrix) @ p.matrix).T.astype(np.float32)
        if not p.coef.any() and not p.colour.any():
            return _light(rgb), np.ones((h, w), bool)
        gy, gx = (np.unique(np.r_[np.arange(0, n, GRID), n - 1]).astype(float) for n in (h, w))
        xx, yy = np.meshgrid(gx, gy)
        there = self._at(p.coef, np.c_[xx.ravel(), yy.ravel()]).reshape(*xx.shape, 2)
        out, inside, columns = np.empty((h, w, 3), np.float32), np.zeros((h, w), bool), np.arange(w)
        for c in range(3):                                 # one colour at a time, for memory
            place = there if c == 1 else there + _shift_at(p.colour[c // 2], there, w, h)
            fx, fy = (RectBivariateSpline(gy, gx, place[..., i], s=0) for i in (0, 1))
            plane = _light(rgb[..., c])
            least = plane.copy()
            _along(ndi.minimum_filter1d, least, 3)
            _along(ndi.spline_filter1d, plane, 3)          # a cubic curve: reading linearly would blur the stars

            def part(rows: range) -> None:
                s = slice(rows.start, rows.stop)
                r = np.arange(rows.start, rows.stop)
                at = np.stack([fy(r, columns), fx(r, columns)]).astype(np.float32)
                if c == 1:                                 # green says where the photo ends
                    inside[s] = ((at >= 0) & (at <= np.array([h - 1, w - 1]).reshape(2, 1, 1))).all(axis=0)
                read = ndi.map_coordinates(plane, at, order=3, mode="nearest", prefilter=False, output=np.float32)
                floor = ndi.map_coordinates(least, at, order=0, mode="nearest", output=np.float32)
                out[s, :, c] = np.maximum(read, floor)     # the curve dips beside a bright star: no dark rings
            self._parts(part)
        out[~inside] = 0
        return out, inside

    def _parts(self, work) -> None:
        h, step = self._shape[0], max(1, math.ceil(self._shape[0] / _WORKERS))
        with ThreadPoolExecutor(_WORKERS) as pool:
            list(pool.map(work, [range(y, min(y + step, h)) for y in range(0, h, step)]))

    def _sky_difference(self, warped: np.ndarray, inside: np.ndarray) -> np.ndarray | None:
        """Level and slope by which this photo's sky is brighter than the reference's, per colour."""
        cells = _cells(warped) - self._ref_sky
        whole = _cells(inside[..., None].astype(np.float32), np.min)[..., 0] > 0
        if whole.sum() < 12:
            return None
        gy, gx = np.nonzero(whole)
        basis = np.c_[np.ones(len(gx)), _unit(gx, whole.shape[1]), _unit(gy, whole.shape[0])]
        return np.stack([_robust_fit(basis, cells[whole][:, c]) for c in range(3)]).astype(np.float32)

    def _pixels(self, p: _Photo, rgb: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
        """The photo as it goes into the sum, and where."""
        have, self._lined_up = self._lined_up, None
        if have is not None and have[0] is p and have[1] is p.coef:
            warped, inside = have[2:]
        else:
            del have
            warped, inside = self._warp(p, self._read(p)[0] if rgb is None else rgb)
        if p.sky.any():
            h, w = self._shape
            u, v = _unit(np.arange(w) / CELL - 0.5, w // CELL), _unit(np.arange(h) / CELL - 0.5, h // CELL)
            for c in range(3):
                level, across, down = p.sky[c]
                warped[..., c] -= ((level + across * u)[None, :] + (down * v)[:, None]).astype(np.float32)
            warped[~inside] = 0
        return warped, inside

    def _update(self, cancel, have: dict[int, np.ndarray]) -> None:
        """Put photos in or take them out until the sum holds exactly the used ones."""
        if self.reference is None:
            return
        rules = self._rules()
        for key, p in self._photos.items():
            want = self._verdict(key, p, rules).used
            if want == p.added:
                continue
            if _stopped(cancel):
                return
            try:
                pixels, square, weight = self._share(p, p.weight if want else -p.weight, have.get(key))
                none = None if want else np.empty(self._shape, bool)
            except Exception as exc:  # noqa: BLE001 - the file is gone or memory is short; the sum is untouched
                log.warning("%s: not readable again (%s: %s)", p.path.name, type(exc).__name__, exc)
                p.short = _no_memory(exc)
                if want:
                    p.problem, p.usable = (NO_MEMORY, True) if p.short else ("The photo could not be read again.", False)
                else:
                    p.stuck = True
                continue
            # nothing here asks for memory or a thread, so a photo is in the sum whole or not at all
            self._sum += pixels
            self._square += square
            self._weight += weight
            if not want:                                   # rounding leaves crumbs where only this photo was
                np.less(self._weight, EMPTY, out=none)
                np.copyto(self._sum, 0, where=none[..., None])
                np.copyto(self._square, 0, where=none)
                np.copyto(self._weight, 0, where=none)
            p.added = want
            self._clean = None                             # it was made from the sum before
            del pixels, square, weight, none               # before the next photo is read

    def _share(self, p: _Photo, w: float, rgb: np.ndarray | None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """What the photo with weight ``w`` adds to the sum, the sum of squares and the weights."""
        pixels, inside = self._pixels(p, rgb)
        square, weight = np.empty(self._shape, np.float32), np.empty(self._shape, np.float32)

        def part(rows: range) -> None:
            s = slice(rows.start, rows.stop)
            gray = pixels[s].mean(axis=2)
            square[s] = w * gray * gray
            weight[s] = w * inside[s]
            pixels[s] *= w
        self._parts(part)
        return pixels, square, weight

    def finish(self, cancel=None) -> None:
        """Leave out what only one photo shows. Without a sound photo the least blurred one becomes the reference.
        Photos that memory was missing for are tried again. When it is missing here, the plain mean stays (``note``)."""
        self.note = ""
        for p in self._photos.values():
            if p.short and not _stopped(cancel):
                self._again(p)
        if self.reference is None:
            ready = self._ready()
            starry = {k: p for k, p in self._photos.items() if p.xy is not None and len(p.xy) >= MIN_PAIRS}
            if not starry:
                self._hopeless = True
                return
            first = (min(ready, key=lambda k: ready[k].quality["fwhm_px"]) if ready else         # else: no width to go by
                     max(starry, key=lambda k: len(starry[k].xy)))
            try:
                self._start(first, None, cancel)
            except Exception as exc:  # noqa: BLE001
                self._failed(self._photos[first], exc, "The photo could not be read again.")
                return
        else:
            self._join(cancel)
        ref = self._photos[self.reference]
        ref.solution = ref.solution or self._ask(ref, cancel)      # it may have run out of time before
        self._update(cancel, {})
        photos = [p for p in self._photos.values() if p.added]
        if len(photos) < CLIP_MIN_PHOTOS or _stopped(cancel):
            return
        try:
            self._clip(photos, cancel)
        except Exception as exc:  # noqa: BLE001 - the plain mean is whole
            log.warning("trails are not taken out (%s: %s)", type(exc).__name__, exc)
            if self._clean is None:                        # else the picture of an earlier pass still holds
                self.note = ("Satellites and planes were not taken out: " +
                             ("there was not enough memory." if _no_memory(exc) else "a photo could not be read again."))

    def _clip(self, photos: list[_Photo], cancel) -> None:
        total, weight = np.zeros_like(self._sum), np.zeros_like(self._weight)
        for p in photos:
            if _stopped(cancel):
                return
            pixels, inside = self._pixels(p, None)
            floor = self._ref_noise ** 2 / p.weight        # a few photos can agree by chance, closer than their noise
            keep = np.zeros(self._shape, bool)

            def judge(rows: range) -> None:
                s = slice(rows.start, rows.stop)
                gray, w = pixels[s].mean(axis=2), p.weight
                rest = self._weight[s] - w                 # everything but this photo
                enough = rest > (CLIP_MIN_PHOTOS - 1.5) * w * 0.5
                rest = np.where(enough, rest, 1.0)
                mean = (self._sum[s].mean(axis=2) - w * gray) / rest
                spread = np.maximum((self._square[s] - w * gray * gray) / rest - mean * mean, floor)
                keep[s] = ~enough | ((gray - mean) ** 2 <= CLIP ** 2 * spread)
            self._parts(judge)
            keep = ~ndi.binary_dilation(~keep) & inside    # the soft edge of a trail goes too

            def part(rows: range) -> None:
                s = slice(rows.start, rows.stop)
                total[s] += p.weight * pixels[s] * keep[s][..., None]
                weight[s] += p.weight * keep[s]
            self._parts(part)
        empty = weight <= 0                                # every photo disagreed: the plain mean is all there is
        total[empty], weight[empty] = self._sum[empty], self._weight[empty]
        self._clean = total, weight

    # ---- the picture ----------------------------------------------------------------------------------------------

    def linear(self, step: int = 1) -> np.ndarray | None:
        """The mean, linear light (0-1), black where there is nothing. ``step``: averaged over step x step pixels."""
        if not self.used:
            return None
        total, weight = self._clean or (self._sum, self._weight)
        if step > 1:
            h, w = (n // step * step for n in self._shape)
            total = total[:h, :w].reshape(h // step, step, w // step, step, 3).sum(axis=(1, 3))
            weight = weight[:h, :w].reshape(h // step, step, w // step, step).sum(axis=(1, 3))
        light = total / np.where(weight > 0, weight, np.inf)[..., None]
        matrix = self._photos[self.reference].matrix
        if matrix is not None:
            for y in range(0, len(light), 256):            # in place: a second picture costs 180 MB
                light[y:y + 256] = light[y:y + 256] @ matrix.T.astype(np.float32)
        return light

    def picture(self) -> bytes | None:
        """A JPEG to look at: sky glow taken off, faint light raised. Half size until ``finish()`` has cleaned it."""
        light = self.linear(1 if self._clean else 2)
        if light is None:
            return None
        out = io.BytesIO()
        Image.fromarray(stretch(light)).save(out, "JPEG", quality=92, subsampling=0)
        return out.getvalue()

    def save(self, folder: Path, stem: str) -> list[Path]:
        """``stem``.jpg and ``stem``.fits (float32, colour x rows x columns, with the sky coordinates when solved), under
        a new name if there is one already."""
        from astropy.io import fits

        light = self.linear()
        if light is None:
            return []
        head = fits.Header()
        if self.reference_solution is not None:
            head.update(_header(self.reference_solution.wcs, self._reduce))
        head["NCOMBINE"] = (self.used, "photos used")
        head["COMMENT"] = ("Mean of RAW photos: linear light, with the camera's white balance and sRGB colours."
                           if self._photos[self.reference].raw else
                           "Mean of JPEG photos with sRGB undone: close to linear, the camera's tone curve remains.")
        head["COMMENT"] = "The sky glow is still in it; it is taken off in the .jpg picture only."
        jpeg = io.BytesIO()                                # first: the picture needs the most memory
        Image.fromarray(stretch(light)).save(jpeg, "JPEG", quality=95, subsampling=0)
        fit = io.BytesIO()
        fits.PrimaryHDU(np.moveaxis(light, 2, 0), head).writeto(fit)
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        for n in range(1000):
            paths = [folder / f"{stem}{f'-{n}' if n else ''}{ext}" for ext in (".jpg", ".fits")]
            if any(q.exists() for q in paths):
                continue
            for q, data in zip(paths, (jpeg, fit)):
                with open(q, "xb") as f:
                    f.write(data.getbuffer())
            return paths
        raise OSError(f"no free name for {stem} in {folder}")


# ---- helpers ------------------------------------------------------------------------------------------------------

def _stopped(cancel) -> bool:
    return cancel is not None and cancel.is_set()


def _no_memory(exc: BaseException) -> bool:
    return (isinstance(exc, MemoryError) or type(exc).__name__ == "LibRawUnsufficientMemoryError"
            or isinstance(exc, RuntimeError) and "start new thread" in str(exc))


def _light(rgb: np.ndarray) -> np.ndarray:
    """Pixels from ``_read`` -> linear light, 0-1."""
    if rgb.dtype == np.float32:
        return rgb.copy()                                  # is linear light already
    return _LINEAR[rgb] if rgb.dtype == np.uint8 else rgb.astype(np.float32) / 65535


def _shift_at(k: np.ndarray, xy: np.ndarray, w: int, h: int) -> np.ndarray:
    """How far a colour lies from green at photo px ``xy``. ``k``: the shift that is the same everywhere (x, y), the
    radial one (r and r^3, as a lens makes it) and the r^2 up to which stars showed it: beyond, the scale stays."""
    u = (xy - (w / 2, h / 2)) / (w / 2)
    r2 = np.minimum((u ** 2).sum(axis=-1, keepdims=True), k[4])
    return k[:2] + u * (k[2] + k[3] * r2)


def _colour_shift(rgb: np.ndarray, xy: np.ndarray, psf: float) -> np.ndarray | None:
    """Where red and blue lie beside green on this photo, by its own stars: (red, blue) x the numbers of ``_shift_at``.
    None: too few stars that agree. Two causes, both found here without knowing camera or lens: a RAW file at half size
    has red and blue a quarter pixel to either side of green, and a lens draws each colour at its own scale."""
    h, w = rgb.shape[:2]
    sigma = max(1.0, psf / 3)
    n = min(12, math.ceil(3 * sigma))
    xy = xy[((xy > n + 2) & (xy < (w - n - 3, h - n - 3))).all(axis=1)]
    if len(xy) < COLOUR_STARS:
        return None
    xy = xy[cKDTree(xy).query(xy, k=2)[0][:, 1] > 2 * n][:3000]              # brightest first; alone in its window
    at = np.round(xy).astype(int)
    dy, dx = np.mgrid[-n:n + 1, -n:n + 1]
    cut = _light(rgb[at[:, 1, None, None] + dy, at[:, 0, None, None] + dx])  # star, row, column, colour
    edge = cut[:, np.maximum(abs(dx), abs(dy)) == n]
    level = np.median(edge, axis=1)
    noise = 1.4826 * np.median(abs(edge - level[:, None]), axis=1)
    peak, cut = cut.max(axis=(1, 2)), cut - level[:, None, None]
    start = np.repeat((xy - at)[:, None], 3, axis=1)                         # star, colour, (x, y)
    place = start.copy()
    for _ in range(12):                                                      # centroid in a window that follows it
        ox, oy = dx[..., None] - place[:, None, None, :, 0], dy[..., None] - place[:, None, None, :, 1]
        light = np.exp(-(ox ** 2 + oy ** 2) / (2 * sigma ** 2)) * cut
        total = light.sum(axis=(1, 2))
        total = np.where(total > 0, total, np.inf)
        place += 2 * np.stack([(light * ox).sum(axis=(1, 2)) / total, (light * oy).sum(axis=(1, 2)) / total], axis=-1)
    good = ((peak < 0.9) & (peak - level > 10 * noise) & (abs(place - start).max(axis=2) < 2)).all(axis=1)
    if good.sum() < COLOUR_STARS:
        return None
    xy, place = xy[good], place[good]
    fits = [_radial_fit(xy, place[:, c] - place[:, 1], w, h) for c in (0, 2)]
    if any(k is None for k in fits):
        return None
    corners = np.array([[0, 0], [w, 0], [0, h], [w, h], [w / 2, h / 2]], float)
    most = max(np.hypot(*_shift_at(k, corners, w, h).T).max() for k in fits)
    return np.stack(fits) if most >= COLOUR_LEAST else np.zeros((2, 5))


def _radial_fit(xy: np.ndarray, off: np.ndarray, w: int, h: int) -> np.ndarray | None:
    """The numbers of ``_shift_at`` for the shifts ``off`` of the stars at ``xy``; lit leaves and double stars are left out."""
    u = (xy - (w / 2, h / 2)) / (w / 2)
    r2 = (u ** 2).sum(axis=1)
    one, none = np.ones(len(u)), np.zeros(len(u))
    basis = np.stack([np.stack([one, none, u[:, 0], u[:, 0] * r2], axis=1),
                      np.stack([none, one, u[:, 1], u[:, 1] * r2], axis=1)], axis=1)      # star, (x, y), term
    miss = np.hypot(*(off - np.median(off, axis=0)).T)
    ok = miss <= max(3 * np.median(miss), 0.02)
    for _ in range(6):
        if ok.sum() < COLOUR_STARS:
            return None
        terms = 4 if ok.sum() >= COLOUR_RADIAL else 2
        k = np.zeros(4)
        k[:terms] = np.linalg.lstsq(basis[ok, :, :terms].reshape(-1, terms), off[ok].ravel(), rcond=None)[0]
        miss = np.hypot(*(off - basis @ k).T)
        scatter = np.median(miss[ok])
        ok = miss <= max(3 * scatter, 0.02)
    return np.r_[k, np.percentile(r2[ok], 98)] if scatter <= COLOUR_SCATTER else None


def _along(work, plane: np.ndarray, size: int) -> None:
    """scipy's ``work``, a filter along one axis, down and then across ``plane``, in place and in parallel."""
    with ThreadPoolExecutor(_WORKERS) as pool:
        for axis in (0, 1):
            n = plane.shape[1 - axis]
            step = max(1, math.ceil(n / _WORKERS))
            bands = [plane[:, i:i + step] if axis == 0 else plane[i:i + step] for i in range(0, n, step)]
            list(pool.map(lambda band: work(band, size, axis=axis, output=band, mode="nearest"), bands))


def _sharp(p: _Photo) -> bool:
    """Focused and untrailed by the limits of quality grade B, whose star count would refuse a sparse field."""
    q = p.quality
    return (len(p.xy) >= REFERENCE_STARS and q["fwhm_px"] is not None and q["fwhm_px"] <= GRADE_B["fwhm_px"]
            and (q["elongation"] or 1.0) <= GRADE_B["elongation"])


def _identity(terms: int) -> np.ndarray:
    return np.zeros((terms, 2))


def _plain(check: dict) -> str:
    """A cull check in words for the person at the camera; the cull's own text speaks of keeping frames for stacking."""
    value, limit = check["value"], check["threshold"]
    if check["check"] == "focus":
        return f"Out of focus: its stars are {value:.1f} px wide, the limit is {limit:.1f} px."
    if check["check"] == "trailing":
        return f"Blurred by movement: its stars are {value:.1f} times as long as wide."
    if check["check"] == "stars":
        return f"Too few stars ({value}): cloud, or something in front of the lens?"
    return check["reason"][:1].upper() + check["reason"][1:] + "."


def _unit(v, n: int) -> np.ndarray:
    """Cell number -> -1 to 1."""
    return 2.0 * np.asarray(v, float) / max(n - 1, 1) - 1.0


def _cells(a: np.ndarray, how=np.median) -> np.ndarray:
    """One value per CELL x CELL square and colour, from every third pixel."""
    h, w = a.shape[0] // CELL, a.shape[1] // CELL
    a = a[:h * CELL, :w * CELL].reshape(h, CELL, w, CELL, -1)[:, ::3, :, ::3]
    return how(a, axis=(1, 3))


def _noise(linear: np.ndarray) -> float:
    """Pixel noise of the gray sky: the scatter of neighbour differences, which a slope or a nebula does not raise."""
    g = linear[::2].mean(axis=2)
    d = g[:, 2::4] - g[:, :-2:4]
    return float(1.4826 * np.median(np.abs(d - np.median(d))) / math.sqrt(2)) or 1e-6


def _robust_fit(basis: np.ndarray, v: np.ndarray, rounds: int = 4) -> np.ndarray:
    ok = np.isfinite(v)
    for _ in range(rounds):
        coef = np.linalg.lstsq(basis[ok], v[ok], rcond=None)[0]
        off = v - basis @ coef
        sigma = 1.4826 * np.median(np.abs(off[ok])) + 1e-7
        ok = np.isfinite(v) & (np.abs(off) <= 3 * sigma)
    return coef


def _sky_tiles(light: np.ndarray, empty: np.ndarray, ys: np.ndarray, xs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(the middle brightness of every tile and colour, which tiles are sky). Sky is even from one pixel to the next but
    for its noise, which goes with the root of its brightness; leaves, walls and streaks are not, whatever their light."""
    shape = (len(ys) - 1, len(xs) - 1)
    level, rough = np.full((*shape, 3), np.nan), np.full(shape, np.nan)
    for i in range(shape[0]):
        for j in range(shape[1]):
            cut = np.s_[ys[i]:ys[i + 1], xs[j]:xs[j + 1]]
            if empty[cut].any():
                continue
            tile = light[cut]
            level[i, j] = np.median(tile[::3, ::3], axis=(0, 1))
            gray = tile[::2].mean(axis=2)
            rough[i, j] = np.median(np.abs(gray[:, 4:] - gray[:, :-4]))
    whole = np.isfinite(rough)
    if not whole.any():
        return level, whole
    bright = np.where(whole, np.nan_to_num(level).mean(axis=2), 0)
    ratio = np.where(whole, rough, np.inf) / np.sqrt(np.maximum(bright, 1e-6))
    lit = whole & (bright > 0.2 * np.percentile(bright[whole], 75))                # black ground has no noise either
    sky = whole & (ratio <= SKY_ROUGH * np.percentile(ratio[lit if lit.any() else whole], 30))
    return level, sky if sky.sum() >= SKY_TILES else whole


def _sky_glow(light: np.ndarray, empty: np.ndarray) -> tuple[list, np.ndarray]:
    """(per colour a function rows -> the smooth glow of the sky there, a mask of the pixels that are sky). The glow is a
    third-order curve through the logarithm of the sky tiles: city light and lens shading multiply, and it cannot fall
    below zero where house and trees hide the sky. It bends too little to follow a nebula or a star cloud."""
    h, w = light.shape[:2]
    gh, gw = max(1, min(24, h // 8)), max(1, min(36, w // 8))
    ys, xs = np.linspace(0, h, gh + 1).astype(int), np.linspace(0, w, gw + 1).astype(int)
    level, sky = _sky_tiles(light, empty, ys, xs)
    mask = np.repeat(np.repeat(sky, np.diff(ys), axis=0), np.diff(xs), axis=1) & ~empty
    if sky.sum() < 12:
        return [lambda rows, v=float(np.median(light[..., c])): np.float32(v) for c in range(3)], ~empty
    order = 3 if sky.sum() >= SKY_TILES else 1
    powers = [(i, j) for i in range(order + 1) for j in range(order + 1 - i)]
    u, v = np.meshgrid(_unit(np.arange(gw), gw), _unit(np.arange(gh), gh))
    basis = np.stack([u[sky] ** i * v[sky] ** j for i, j in powers], axis=1)
    x, y = _unit((np.arange(w) + 0.5) * gw / w - 0.5, gw), _unit((np.arange(h) + 0.5) * gh / h - 0.5, gh)
    across = np.stack([x ** i for i, _ in powers]).astype(np.float32)
    glows = []
    for c in range(3):
        tiles = level[sky][:, c]
        lift = max(0.0, 1e-5 - float(tiles.min()))                                 # the logarithm needs light
        k = _robust_fit(basis, np.log(tiles + lift + 1e-5))
        down = np.stack([a * y ** j for a, (_, j) in zip(k, powers)], axis=1).astype(np.float32)
        top = math.log(float(tiles.max()) + lift + 1e-5)                           # no guess beyond what the sky shows
        glows.append(lambda rows, down=down, top=top, lift=lift: np.exp(np.minimum(down[rows] @ across, top)) - np.float32(lift + 1e-5))
    return glows, mask


def _no_green_points(colour: np.ndarray, gray: np.ndarray) -> None:
    """No star is green, but one narrower than a sensor pixel can fall on a green one in every photo. So a point of light
    has no more green than the mean of red and blue; wide light (a comet, an aurora) keeps its own. ``colour``: what
    each colour is above ``gray``, the three together 0; changed in place."""
    over = ndi.gaussian_filter(gray, 3 * COLOUR_BLUR)
    bands = [slice(y, y + 64) for y in range(0, len(gray), 64)]              # in place and in bands, for memory
    for b in bands:                                        # 0: wide light, 1: a point
        over[b] = np.clip((0.7 - over[b] / np.maximum(gray[b], 1e-9)) / 0.3, 0, 1)
    _along(ndi.maximum_filter1d, over, 7)
    for b in bands:
        less = over[b] * np.maximum(colour[b][..., 1], 0)
        colour[b] += less[..., None] * np.float32([0.5, -1.0, 0.5])


def stretch(light: np.ndarray, sky: float = 0.13) -> np.ndarray:
    """Linear light -> 8-bit picture, in floating point until the last line. The glow of the sky is taken off per colour
    (``_sky_glow``), so the sky is a neutral gray at ``sky`` of full brightness. One asinh curve on the brightness raises
    faint light and holds the cores of stars and nebulae; the colours keep their proportions. Colour is taken over a few
    pixels: a sharp star falls on one or two sensor pixels, and each sees one colour only. What is not clearly brighter
    than the sky is drawn in gray: its colour is noise, and would show as blotches."""
    h, w = light.shape[:2]
    empty = ~light.any(axis=2)
    if empty.all():
        return np.zeros((h, w, 3), np.uint8)
    glows, mask = _sky_glow(light, empty)
    flat = np.empty((h, w, 3), np.float32)
    bands = [slice(y, min(y + 16, h)) for y in range(0, h, 16)]          # small ones, for memory

    def level_off(rows: slice) -> None:
        for c in range(3):
            flat[rows, :, c] = light[rows, :, c] - glows[c](rows)
    with ThreadPoolExecutor(_WORKERS) as pool:
        list(pool.map(level_off, bands))
    gray = flat.mean(axis=2)
    seen = mask[::3, ::3]
    if not seen.any():
        seen = ~empty[::3, ::3] if (~empty[::3, ::3]).any() else np.ones_like(seen)
    sample = gray[::3, ::3][seen]
    noise = 1.4826 * float(np.median(np.abs(sample - np.median(sample)))) + 1e-7
    white = max(float(np.percentile(sample, 99.99)), float(np.percentile(gray[::3, ::3], 99.5)), 50 * noise)
    black = SKY_ABOVE_BLACK * noise
    level = black / (white + black)
    low, high = 1e-3, 1e6                                  # the curve's strength, found by halving
    for _ in range(50):
        a = math.sqrt(low * high)
        low, high = (a, high) if math.asinh(a * level) / math.asinh(a) < sky else (low, a)
    for c in range(3):
        flat[..., c] -= gray
        ndi.gaussian_filter(flat[..., c], COLOUR_BLUR, output=flat[..., c])
    smooth = ndi.gaussian_filter(gray, COLOUR_BLUR)
    _no_green_points(flat, smooth)
    quiet = smooth[::3, ::3][seen]
    scatter = 1.4826 * float(np.median(np.abs(quiet - np.median(quiet)))) + 1e-7
    out = np.zeros((h, w, 3), np.uint8)

    def draw(rows: slice) -> None:
        g = gray[rows]
        base = np.maximum((g + black) / (white + black), 0)
        shown = np.arcsinh(a * base) / math.asinh(a)
        sure = np.clip((smooth[rows] / scatter - 3) / 5, 0, 1)
        sure *= sure * (3 - 2 * sure)
        gain = shown / np.maximum(smooth[rows] + black, black)
        rgb = shown[..., None] + flat[rows] * (gain * sure)[..., None]
        top = rgb.max(axis=2)                              # too bright for the screen: toward white, not to another hue
        fade = np.where(top > 1, np.clip((1 - shown) / np.maximum(top - shown, 1e-9), 0, 1), 1)
        rgb = shown[..., None] + (rgb - shown[..., None]) * fade[..., None]
        rgb[empty[rows]] = 0
        out[rows] = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
    with ThreadPoolExecutor(_WORKERS) as pool:
        list(pool.map(draw, bands))
    return out


def _header(wcs, k: int):
    """The photo's TAN-SIP plate for a picture ``k`` times smaller."""
    w = wcs.deepcopy()
    w.wcs.crpix = (w.wcs.crpix - 0.5) / k + 0.5
    if w.wcs.has_cd():
        w.wcs.cd = w.wcs.cd * k
    else:
        w.wcs.cdelt = w.wcs.cdelt * k
    if wcs.sip is not None:
        from astropy.wcs import Sip

        def smaller(m):
            if m is None:
                return None
            p, q = np.indices(m.shape)
            return m * float(k) ** (p + q - 1)
        w.sip = Sip(smaller(wcs.sip.a), smaller(wcs.sip.b), smaller(wcs.sip.ap), smaller(wcs.sip.bp), w.wcs.crpix)
    return w.to_header(relax=True)

def main(argv=None) -> int:
    """``python -m astro_id.combine FOLDER_OR_PHOTOS --out FOLDER``"""
    import argparse

    from . import catalogs  # noqa: F401 - lets this command fetch a missing catalogue; the class itself never downloads
    from .core import plate_solve
    from .imageio import collect, raw_size, read_exif

    ap = argparse.ArgumentParser(prog="python -m astro_id.combine", description="Combine photos of one field into one.")
    ap.add_argument("photos", nargs="+", type=Path, help="photos in the order they were taken, or a folder of them")
    ap.add_argument("--out", type=Path, required=True, help="folder for the picture and the FITS file")
    ap.add_argument("--name", default="stack")
    ap.add_argument("--no-solve", action="store_true", help="line up by the star pattern only; no sky coordinates")
    ap.add_argument("--raw", action="store_true", help="use the RAW files (default: the JPEGs, or RAW files if there "
                                                       "is nothing else); the sky coordinates come from the JPEG twins")
    args = ap.parse_args(argv)
    files = [q for p in args.photos for q in (sorted(f for f in p.iterdir() if f.suffix.lower() in
                                                     {".jpg", ".jpeg"} | RAW_EXT) if p.is_dir() else [p])]
    raws, others = ([f for f in files if (f.suffix.lower() in RAW_EXT) == kind] for kind in (True, False))
    paths = raws if args.raw or not others else others
    if len(paths) < len(files):
        print(f"{len(files) - len(paths)} {'other' if args.raw else 'RAW'} files not used"
              + ("" if args.raw else " (--raw uses them instead)"))

    def plate(photo, cancel, **focal):
        s = plate_solve(photo, mode="coarse_fine", time_limit_s=60, cancel=cancel, **focal)
        return s if s.solved and s.grade in ("A", "B") else None

    def solve(path, cancel):
        if path.suffix.lower() not in RAW_EXT:
            return plate(path, cancel)
        twin, ex = collect(path)[0], None                  # its JPEG, or the RAW file itself
        if twin != path:
            try:
                ex = read_exif(twin)
                if (ex.width, ex.height) == raw_size(path):
                    return plate(twin, cancel)
            except MemoryError:                            # the RAW needs more
                raise
            except Exception as exc:  # noqa: BLE001 - a JPEG cut off, for example
                log.warning("%s: not used (%s: %s), solving %s", twin.name, type(exc).__name__, exc, path.name)
        own = read_exif(path)
        focal = {"focal_mm": own.focal_mm or ex and ex.focal_mm, "focal35_mm": own.focal35_mm or ex and ex.focal35_mm}
        gray = load_linear(path)[0].mean(axis=2, dtype=np.float32)
        gray /= 256
        return plate(gray, cancel, **focal)
    stack = PhotoStack(None if args.no_solve else solve)
    for n, path in enumerate(paths):
        stack.add(n, path)
        print(f"{n + 1} of {len(paths)}  {path.name}", flush=True)
    stack.finish()
    for n, v in stack.verdicts().items():
        if not v.used:
            print(f"left out: {paths[n].name}: {v.reason}")
    print(f"{stack.used} of {len(paths)} photos used", stack.note, sep="\n" if stack.note else "")
    files = stack.save(args.out, args.name)
    print(*files, sep="\n")
    return 0 if files else 1


if __name__ == "__main__":
    raise SystemExit(main())
