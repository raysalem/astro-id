"""Pixels for the solver and the drawings, from anything Pillow opens (no RAW: a caller decodes RAW to an array)."""
from __future__ import annotations

import threading

import numpy as np
from PIL import ExifTags, Image

_limit_lock = threading.Lock()


def open_image(src) -> Image.Image:
    """``Image.open`` for a photo of any size. Pillow's guard against oversized pictures is a setting of the whole
    program, so it is lifted only while this file is being opened and then put back."""
    with _limit_lock:
        limit = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = None
        try:
            return Image.open(src)
        finally:
            Image.MAX_IMAGE_PIXELS = limit


def eight_bit(im: Image.Image) -> Image.Image:
    """``im`` on the 0-255 scale the solver and the drawings expect. A 16-bit, 32-bit or float gray picture becomes a
    float one (mode "F", fractions kept): Pillow's own conversion clips every value above 255 to white."""
    if im.mode.startswith("I;16"):
        return Image.fromarray(np.asarray(im).astype(np.float32) / 257)
    if im.mode not in ("I", "F"):
        return im
    a = np.nan_to_num(np.asarray(im, dtype=np.float64), nan=0.0, posinf=0.0, neginf=0.0)
    top = float(a.max()) if a.size else 0.0
    if im.mode == "F" and top <= 1.0:
        a = a * 255.0
    elif top > 65535:
        a = a * (255.0 / top)
    elif top > 255:
        a = a / 257.0
    return Image.fromarray(np.clip(a, 0, 255).astype(np.float32))


# ---------------------------------------------------------------- EXIF orientation
# Every coordinate astro-id works with is a pixel of the picture as stored: the EXIF Orientation tag is not applied.
# Only a picture made for looking at is turned, together with the coordinates drawn on it (``upright``, ``turn_point``).
_TURN = {2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180, 4: Image.Transpose.FLIP_TOP_BOTTOM,
         5: Image.Transpose.TRANSPOSE, 6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
         8: Image.Transpose.ROTATE_90}


def orientation_of(ex) -> int:
    """EXIF Orientation 1-8; 1 (as stored) when absent or not a valid value."""
    try:
        v = int(ex.get(274) or 1) if ex else 1
    except (TypeError, ValueError):
        return 1
    return v if v in _TURN else 1


def upright(im: Image.Image, orientation: int) -> Image.Image:
    """``im`` turned the way a viewer shows it."""
    return im.transpose(_TURN[orientation]) if orientation in _TURN else im


def turned_size(width, height, orientation: int) -> tuple:
    return (height, width) if orientation >= 5 else (width, height)


def turn_point(x: float, y: float, width, height, orientation: int) -> tuple[float, float]:
    """Pixel (x, y) of the stored ``width`` x ``height`` picture -> the same spot in the upright one."""
    w, h = width - 1, height - 1
    return {2: (w - x, y), 3: (w - x, h - y), 4: (x, h - y), 5: (y, x), 6: (h - y, x), 7: (h - y, w - x),
            8: (y, w - x)}.get(orientation, (x, y))


def gray_pixels(im: Image.Image, reduce: int = 1) -> np.ndarray:
    """``im`` as float32 grayscale; ``reduce`` is an integer downscale (a JPEG just opened uses DCT scaling)."""
    w, h = im.size
    if reduce > 1 and im.format == "JPEG":
        im.draft("L", (w // reduce, h // reduce))
    g = eight_bit(im)
    if g.mode != "F":
        g = g.convert("L")
    if g.size != (w // reduce, h // reduce):
        g = g.resize((w // reduce, h // reduce), Image.BOX)
    return np.asarray(g, dtype=np.float32)


def rgb_scaled(im: Image.Image, width: int = 3000) -> Image.Image:
    """An RGB copy of ``im`` at most ``width`` px wide (a JPEG just opened uses DCT scaling)."""
    w, h = im.size
    if im.format == "JPEG":
        im.draft("RGB", (width, int(h * width / w)))
    g = eight_bit(im)
    return fit_width((g.convert("L") if g.mode == "F" else g).convert("RGB"), width)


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
