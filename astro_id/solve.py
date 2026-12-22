"""Solve a photo file: loads the JPG or its RAW twin, offers the astrometry.net fallback.

The solver is :mod:`astro_id.core.solve`; this old path also stands for every name in it (see ``_moved``)."""
from __future__ import annotations

from pathlib import Path

from . import catalogs, nova  # noqa: F401  (catalogs: a first use downloads them)
from ._moved import forward
from .core import solve as _core
from .core.solve import Solution
from .imageio import load_gray
from .nova import NOVA, solve_with_astrometry_net  # noqa: F401  (old names)


def solve_image(path: Path, exif, use_fallback: bool = True, epoch: float = 2026.0, source: Path | None = None,
                raw_crop: tuple[int, int, int, int] | None = None, mode: str = "full") -> Solution:
    """Solve ``path`` (whose EXIF/size ``exif`` describes). ``source`` (a RAW twin) supplies the pixels
    instead, cropped by ``raw_crop`` = (left, top, width, height) to the frame of ``path``, so every
    coordinate stays in ``path``'s pixel space. ``mode``: ``SOLVE_MODES`` (full resolution, fast, coarse-to-fine)."""
    reduce = _core.reduce_for(exif.width, exif.height)
    gray = load_gray(source or path, reduce, crop=raw_crop)
    return _core.solve_gray(gray, exif, reduce, epoch=epoch, mode=mode, fallback=nova.fallback if use_fallback else None)


forward(__name__, _core)
