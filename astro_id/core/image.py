"""Pixels for the solver and the drawings, from anything Pillow opens (no RAW: a caller decodes RAW to an array)."""
from __future__ import annotations

import numpy as np
from PIL import ExifTags, Image


def gray_pixels(im: Image.Image, reduce: int = 1) -> np.ndarray:
    """``im`` as float32 grayscale; ``reduce`` is an integer downscale (a JPEG just opened uses DCT scaling)."""
    w, h = im.size
    if reduce > 1 and im.format == "JPEG":
        im.draft("L", (w // reduce, h // reduce))
    g = im.convert("L")
    if g.size != (w // reduce, h // reduce):
        g = g.resize((w // reduce, h // reduce), Image.BOX)
    return np.asarray(g, dtype=np.float32)


def rgb_scaled(im: Image.Image, width: int = 3000) -> Image.Image:
    """An RGB copy of ``im`` at most ``width`` px wide (a JPEG just opened uses DCT scaling)."""
    w, h = im.size
    if im.format == "JPEG":
        im.draft("RGB", (width, int(h * width / w)))
    return fit_width(im.convert("RGB"), width)


def fit_width(im: Image.Image, width: int) -> Image.Image:
    w, h = im.size
    if w > width:
        im = im.resize((width, round(h * width / w)), Image.LANCZOS)
    return im


def exif_focal(im: Image.Image) -> tuple[float | None, float | None]:
    """(focal length mm, 35 mm equivalent) from the picture's EXIF, None where not recorded."""
    ex = im.getexif()
    sub = ex.get_ifd(ExifTags.IFD.Exif) if ex else {}

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError, ZeroDivisionError):
            return None
    return num(sub.get(37386)), num(sub.get(41989))
