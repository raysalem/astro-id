"""Solve a photo file: loads the JPG or its RAW twin, offers the astrometry.net fallback.

The solver is :mod:`astro_id.core.solve`; this old path also stands for every name in it (see ``_moved``)."""
from __future__ import annotations

import io
import time
from functools import partial
from pathlib import Path

from . import catalogs, nova  # noqa: F401  (catalogs: a first use downloads them)
from ._moved import forward
from .core import solve as _core
from .core.image import gray_pixels, open_image


def solve_image(path: Path | str | bytes, exif=None, use_fallback: bool = False, epoch: float = 2026.0,
                source: Path | None = None, raw_crop: tuple[int, int, int, int] | None = None, mode: str = "full", *,
                time_limit_s: float | None = None, cancel=None, near: tuple[float, float] | None = None) -> _core.Solution:
    """Solve ``path``, a photo file or the bytes of one (JPG, PNG or TIFF, not RAW). ``exif``: its size and lens
    (``imageio.read_exif``; read here when left out). ``source`` (a RAW twin) supplies the pixels
    instead, cropped by ``raw_crop`` = (left, top, width, height) to the frame of ``path``, so every
    coordinate stays in ``path``'s pixel space. ``mode``: ``SOLVE_MODES`` (full resolution, fast, coarse-to-fine).

    ``use_fallback``: when ASTAP finds nothing, upload a small copy to nova.astrometry.net (only with
    ``ASTROMETRY_API_KEY`` set and not offline). Off unless the caller asks for it.
    ``time_limit_s``, ``cancel``, ``near``: see ``core.solve.solve_gray``; the limit covers loading the photo too."""
    from . import imageio

    start = time.monotonic()
    if isinstance(path, (bytes, bytearray, memoryview)):
        with open_image(io.BytesIO(path)) as im:
            exif = exif or imageio.exif_of(im)
            reduce = _core.reduce_for(exif.width, exif.height)
            gray = gray_pixels(im, reduce)
    else:
        path = Path(path)
        exif = exif or imageio.read_exif(path)
        reduce = _core.reduce_for(exif.width, exif.height)
        gray = imageio.load_gray(source or path, reduce, crop=raw_crop)
    if time_limit_s is not None:
        time_limit_s -= time.monotonic() - start
    upload = None
    if use_fallback:
        end = None if time_limit_s is None else time.monotonic() + time_limit_s
        limits = _core.NO_LIMITS if end is None and cancel is None else _core.Limits(end, cancel)
        upload = nova.fallback if limits is _core.NO_LIMITS else partial(nova.fallback, limits=limits)
    return _core.solve_gray(gray, exif, reduce, epoch=epoch, mode=mode, fallback=upload, time_limit_s=time_limit_s,
                            cancel=cancel, near=near)


forward(__name__, _core, nova)   # nova: the upload lived here
