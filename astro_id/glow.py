"""Extended light of a photo file (JPG or RAW). The measure is :mod:`astro_id.core.glow`; this old path also stands
for every name in it (see ``_moved``)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from ._moved import forward
from .core import glow as _core
from .core.glow import Glow
from .imageio import RAW_EXT, load_gray


def measure(path: Path, width: int, psf_px: float, crop=None) -> Glow | None:
    """The star-free planes of the photo at ``path`` (full size ``width`` px, star width ``psf_px``). RAW sources
    (``crop`` given or a RAW suffix) use the grey work image without colour. None when it cannot be read."""
    try:
        if Path(path).suffix.lower() in RAW_EXT:
            # a half-size demosaic when the binning allows it (memory: review 2026-12-15)
            half = _core.bin_factor(width, width, width, psf_px) >= 2
            gray, rgb = load_gray(Path(path), 2 if half else 1, crop=crop), None
        else:
            with Image.open(path) as im:
                rgb = _core.rgb_pixels(im, width, psf_px)
            gray = rgb.mean(axis=2)
    except Exception:  # noqa: BLE001 - no glow evidence is a fallback, never an error (MemoryError included)
        return None
    return _core.measure_pixels(gray, rgb, width, psf_px)


forward(__name__, _core)
