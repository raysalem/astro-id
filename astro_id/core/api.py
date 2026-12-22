"""The public functions (re-exported by the package): picture -> plate solution -> objects -> payload -> drawing."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from os import PathLike

import numpy as np
from PIL import Image

from . import glow, image as pixels
from .annotations import build_annotations, legend_text
from .identify import Identification, identify
from .observer import Site
from .render import render_image
from .solve import SMOOTH_SCALES, SOLVE_MODES, Solution, reduce_for, solve_gray
from .tagpolicy import TagPolicy


@dataclass
class _Frame:
    """What the solver asks of a frame: its size and its lens."""
    width: int
    height: int
    focal_mm: float | None = None
    focal35_mm: float | None = None


def _picture(image) -> Image.Image:
    """A Pillow image the caller may change: a freshly opened file, or a copy."""
    if isinstance(image, (str, PathLike)):
        return _eight_bit(pixels.open_image(image))
    if isinstance(image, Image.Image):
        return _eight_bit(image.copy())
    a = np.asarray(image)
    if a.ndim == 3 and a.shape[2] == 3 and a.dtype == np.uint8:
        return Image.fromarray(a)
    if a.ndim == 2:
        return Image.fromarray(a if a.dtype == np.uint8 else a.astype(np.float32))
    raise ValueError(f"expected a (height, width) array or a uint8 (height, width, 3) array, got {a.dtype} {a.shape}")


def _eight_bit(im: Image.Image) -> Image.Image:
    """:func:`image.eight_bit` for a file; a float picture the caller made is taken as it is (0-255 scale)."""
    if im.mode == "F" and not im.format:
        return im
    out = pixels.eight_bit(im)
    if out is not im:
        im.close()
    return out


def _gray(im: Image.Image, reduce: int) -> np.ndarray:
    if im.mode != "F":
        return pixels.gray_pixels(im, reduce)
    return np.asarray(im.resize((im.width // reduce, im.height // reduce), Image.BOX), dtype=np.float32)


def _focal(image) -> tuple[float | None, float | None]:
    """From the EXIF of the caller's own picture: Pillow's copy of an open TIFF drops it."""
    if isinstance(image, Image.Image):
        return pixels.exif_focal(image)
    if isinstance(image, (str, PathLike)):
        with pixels.open_image(image) as im:
            return pixels.exif_focal(im)
    return None, None


def plate_solve(image, *, focal_mm: float | None = None, focal35_mm: float | None = None,
                scale_arcsec: float | None = None, time: datetime | None = None, mode: str = "full",
                fallback=None, time_limit_s: float | None = None, cancel=None,
                near: tuple[float, float] | None = None) -> Solution:
    """Solve a picture. ``image``: a path, a Pillow image, a uint8 RGB array, or a grayscale array on a 0-255 scale
    (floats are fine; scale a 12- or 16-bit array first; a 16-bit gray file is scaled here). Pixels are used as stored: an EXIF rotation is not applied.

    One hint of the field size makes it fast and reliable, best first: ``scale_arcsec`` (arcsec per pixel at the
    centre), ``focal35_mm`` (35 mm equivalent), ``focal_mm`` (on a full-frame sensor). With none, the focal length
    in the picture's EXIF is used, else every field size is tried.

    ``time`` sets the epoch for proper motion (default: now). ``mode``: "full", "fast" or "coarse_fine".
    ``fallback(gray, width, height, attempts, scale_deg)`` is called when ASTAP finds nothing and returns
    [(solver name, WCS in full-size pixels)]. ``time_limit_s``, ``cancel`` (a ``threading.Event``): end the solve early,
    ``error`` then starts with "stopped:"; reading the picture is not counted. ``near``: (RA, Dec) in degrees where the camera points, to start there.

    Never raises for a picture that does not solve: ``solved`` is False and ``error`` says why. Raises
    :class:`~astro_id.core.data.CatalogMissing` when a catalogue file is not there."""
    if mode not in SOLVE_MODES:
        raise ValueError(f"mode must be one of {SOLVE_MODES}, got {mode!r}")
    with _picture(image) as im:
        w, h = im.size
        if scale_arcsec:
            focal35_mm = 36.0 / max(w, h) / math.tan(math.radians(scale_arcsec / 3600))
        elif not (focal_mm or focal35_mm):
            focal_mm, focal35_mm = _focal(image)
        reduce = reduce_for(w, h)
        gray = _gray(im, reduce)
    if min(gray.shape) < max(32, gray.shape[1] // 75, int(10 * max(SMOOTH_SCALES))):   # solve_gray's largest cell
        return Solution(False, width=w, height=h, reduce=reduce, error=f"picture too small to solve ({w} x {h} px)")
    t = time or datetime.now().astimezone()
    epoch = t.year + (t.timetuple().tm_yday - 0.5) / 365.25
    sol = solve_gray(gray, _Frame(w, h, focal_mm, focal35_mm), reduce, epoch=epoch, mode=mode, fallback=fallback,
                     time_limit_s=time_limit_s, cancel=cancel, near=near)
    if sol.solved:   # the evidence for nebulae and galaxies, read by identify_objects
        with _picture(image) as im:
            sol.glow = (glow.measure_pixels(_gray(im, 1), None, sol.width, sol.psf_px) if im.mode == "F"
                        else glow.measure_image(im, sol.width, sol.psf_px))
    return sol


def identify_objects(solution: Solution, time: datetime, *, site: Site | None = None, time_confirmed: bool = True,
                     tolerance_min: float = 15.0, policy: TagPolicy | None = None,
                     min_confidence: int = 65) -> Identification:
    """Name what is in a solved picture. ``time`` must be timezone-aware.

    ``time_confirmed``: the clock is known to be right within ``tolerance_min`` minutes. When False, the Sun, Moon and
    planets are held (``Obj.held``) unless the photo shows them, and nothing is checked against the horizon. Without
    a ``site`` there is no horizon check and the Moon may sit up to about 1 degree off.

    ``.objects`` lists every object, best first, each with ``name``, ``kind``, ``confidence`` (0-100, how visible it
    is in this picture), ``x`` / ``y`` (full-size pixels) and ``ra`` / ``dec``; ``Obj.as_dict()`` is the JSON form."""
    if not solution.solved:
        raise ValueError(f"the picture is not solved: {solution.error}")
    if time.tzinfo is None:
        raise ValueError("time needs a timezone")
    return identify(solution, time, tolerance_min, site, "config" if time_confirmed else "exif", policy, min_confidence)


def annotation_payload(solution: Solution, found: Identification, *, time: datetime | None = None,
                       tolerance_min: float | None = None, legend: str | None = None) -> dict:
    """The labels as JSON (ANNOTATIONS.md v1): points, circles and figures in full-size pixels, with label places.
    ``legend``: the info line; by default the time (when given), the solver and the star count."""
    if legend is None:
        legend = legend_text(time, tolerance_min, solution.solver, solution.grade, solution.matched)
    return build_annotations(found.objects, solution, solution.width, solution.height, legend)


def draw_labels(image, payload: dict, *, view: dict | None = None, width: int = 3000, lines: bool = True,
                scores: bool = False, legend: bool = True) -> Image.Image:
    """A labeled copy of ``image`` (as for :func:`plate_solve`) at most ``width`` px wide, as a Pillow RGB image.
    ``view`` narrows what shows, e.g. ``{"score": 80, "groups": {"star": False}, "star_mag": 3}``."""
    with _picture(image) as im:
        out = pixels.rgb_scaled(im.convert("L") if im.mode == "F" else im, width)
    render_image(out, payload, view, lines=lines, scores=scores, legend=legend)
    return out
