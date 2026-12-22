"""Extended light in the photo: is a bright nebula, galaxy or cluster glow plainly there?

The confidence of a deep-sky object on a wide field came from the catalogue only (``confidence.extended_mag``:
its magnitude spread over its size), so M42, M8 or M31 that a 24-50 mm frame shows plainly scored as invisible
(B-G2, plan 2026-12-15-golden-gaps). This module measures the photo instead: the frame is binned to about one star
width per pixel and median filtered over 5 of those pixels, which removes the stars and keeps light spread wider
than a few star widths (nebulae, galaxies, the glow of a rich cluster). At the object's position the mean of that
image over a core disc is compared with the median of an annulus around the object (1.5 to 2.5 of its radius), in
units of the annulus's own scatter (1.4826 x MAD), so a Milky Way field with a lot of structure needs a stronger
glow than a smooth sky. The same is done on red minus green, the colour of hydrogen-alpha emission (the Rosette is
faint in brightness, plain in colour).

Pure numpy/scipy on the pixels; ``measure_pixels`` runs once per solved photo.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

MAX_EDGE = 1600  # the binned image is at most this long (speed); stars stay below the median filter size
MEDIAN_SIZE = 5  # median filter size in binned pixels (about 5 star widths)
CORES = (0.15, 0.3, 0.5)  # core disc radii as a share of the object's radius; the best is kept
ANNULUS = (1.5, 2.5)  # background annulus, in object radii
MIN_CORE_PX = 1.5  # binned pixels: a smaller core is one noisy pixel
SIGMA_FLOOR = 1.0  # grey levels: an annulus of one flat value (a black sky, 8-bit steps) is not infinitely quiet


FOOT_WINDOW = 1.5  # footprint: measured within this many object radii (the annulus starts there)
FOOT_EDGE = 1.4  # ... a footprint reaching this far is not the object's own (a bigger patch, a Milky Way cloud)


@dataclass
class Footprint:
    """The glow's connected patch at an object (full-size px): centroid, semi-axes from its second moments (a
    uniform ellipse of semi-axes a, b has variances a^2/4, b^2/4), long-axis angle in the image (deg from +x
    towards +y, 0-180), peak excess in sigma, and whether it runs off the measured window or the frame."""
    x: float
    y: float
    a: float
    b: float
    angle_deg: float
    peak_z: float
    clipped: bool


@dataclass
class Glow:
    lum: np.ndarray  # star-free brightness, binned
    red: np.ndarray | None  # star-free red minus green (None for a grey or RAW source)
    factor: float  # full-size pixels per binned pixel

    def _to_bin(self, x: float, y: float, r: float):
        f = self.factor
        return (x + 0.5) / f - 0.5, (y + 0.5) / f - 0.5, r / f

    def _ring(self, img, x: float, y: float, r: float):
        """(sub-image, its pixel grids, distance from (x, y), background median, sigma) in binned pixels."""
        xb, yb, rb = self._to_bin(x, y, r)
        h, w = img.shape
        b2 = ANNULUS[1] * rb
        x0, x1 = int(max(0, math.floor(xb - b2))), int(min(w, math.ceil(xb + b2) + 1))
        y0, y1 = int(max(0, math.floor(yb - b2))), int(min(h, math.ceil(yb + b2) + 1))
        if x1 - x0 < 3 or y1 - y0 < 3:
            return None
        sub = img[y0:y1, x0:x1]
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d = np.hypot(xx - xb, yy - yb)
        ann = sub[(d >= ANNULUS[0] * rb) & (d <= b2)]
        if len(ann) < 12:
            return None
        mb = float(np.median(ann))
        sig = max(1.4826 * float(np.median(np.abs(ann - mb))), SIGMA_FLOOR)
        return sub, xx, yy, d, mb, sig

    def peak(self, x: float, y: float, r: float, search: float) -> tuple[float, float] | None:
        """Full-size (x, y) of the brightest star-free spot within ``search`` px of (x, y)."""
        ring = self._ring(self.lum, x, y, r)
        if ring is None:
            return None
        sub, xx, yy, d, _mb, _sig = ring
        near = d <= search / self.factor
        if not near.any():
            return None
        k = int(np.argmax(np.where(near, sub, -np.inf)))
        f = self.factor
        return (float(xx.flat[k]) + 0.5) * f - 0.5, (float(yy.flat[k]) + 0.5) * f - 0.5

    def excess(self, x: float, y: float, r: float, red: bool = False, at: tuple[float, float] | None = None
               ) -> float | None:
        """Best glow excess (in sigma) of an object of radius ``r`` px at full-size (x, y): the largest over the
        CORES discs of the mean minus the annulus median. ``at``: centre the cores there instead (a catalogue
        centre beside the bright part, e.g. M20); the annulus stays on (x, y). None when the annulus leaves too
        little of the frame or every core is under MIN_CORE_PX."""
        img = self.red if red else self.lum
        if img is None:
            return None
        ring = self._ring(img, x, y, r)
        if ring is None:
            return None
        sub, xx, yy, d, mb, sig = ring
        rb = r / self.factor
        dc = d if at is None else np.hypot(xx - ((at[0] + 0.5) / self.factor - 0.5),
                                            yy - ((at[1] + 0.5) / self.factor - 0.5))
        best = None
        for f in CORES:
            rc = f * rb
            if rc < MIN_CORE_PX:
                continue
            core = sub[dc <= rc]
            if len(core):
                z = (float(np.mean(core)) - mb) / sig
                best = z if best is None else max(best, z)
        return best


    def footprint(self, x: float, y: float, r: float, z: float) -> Footprint | None:
        """The connected patch of star-free light at least ``z`` sigma above the annulus around (x, y) (object
        radius ``r`` px), the one nearest (x, y) within FOOT_WINDOW radii (B-G9). None when there is none or it is
        too small to measure (under 5 binned pixels)."""
        from scipy import ndimage

        ring = self._ring(self.lum, x, y, r)
        if ring is None:
            return None
        sub, xx, yy, d, mb, sig = ring
        rb = r / self.factor
        mask = ((sub - mb) >= z * sig) & (d <= FOOT_WINDOW * rb)
        if not mask.any():
            return None
        lab, _n = ndimage.label(mask)
        part = lab == lab.flat[int(np.argmin(np.where(mask, d, np.inf)))]
        if part.sum() < 5:
            return None
        h, w = self.lum.shape
        px, py = xx[part].astype(float), yy[part].astype(float)
        clipped = bool(d[part].max() >= FOOT_EDGE * rb or px.min() <= 0 or py.min() <= 0
                       or px.max() >= w - 1 or py.max() >= h - 1)
        cx, cy = float(px.mean()), float(py.mean())
        ev, vec = np.linalg.eigh(np.cov(np.vstack([px - cx, py - cy])) + np.eye(2) / 12.0)  # + a pixel's own spread
        f = self.factor
        return Footprint((cx + 0.5) * f - 0.5, (cy + 0.5) * f - 0.5, 2.0 * math.sqrt(ev[1]) * f,
                         2.0 * math.sqrt(max(ev[0], 0.0)) * f, math.degrees(math.atan2(vec[1, 1], vec[0, 1])) % 180.0,
                         float((sub[part].max() - mb) / sig), clipped)


def bin_factor(cols: int, rows: int, width: int, psf_px: float) -> int:
    """Binning of a ``cols`` x ``rows`` picture for about one star width (``psf_px`` at full size, ``width`` px) per
    pixel, at most MAX_EDGE."""
    return max(1, int(round(max(psf_px, 2.0) / (width / cols))), int(math.ceil(max(cols, rows) / MAX_EDGE)))


def rgb_pixels(im, width: int, psf_px: float) -> np.ndarray:
    """``im`` (a Pillow image) as float32 RGB, no larger than the binning needs."""
    cols, rows = im.size
    k = bin_factor(cols, rows, width, psf_px)
    if k >= 2 and im.format == "JPEG":
        im.draft("RGB", (cols // k, rows // k))   # DCT scaling: never smaller than asked
    from .image import eight_bit

    im = eight_bit(im)
    if im.mode == "F":      # 16-bit gray: no colour, fractions kept
        return np.repeat(np.asarray(im, dtype=np.float32)[..., None], 3, axis=2)
    return np.asarray(im.convert("RGB"), dtype=np.float32)


def measure_image(im, width: int, psf_px: float) -> Glow | None:
    """:func:`measure_pixels` of a Pillow image."""
    rgb = rgb_pixels(im, width, psf_px)
    return measure_pixels(rgb.mean(axis=2), rgb, width, psf_px)


def measure_pixels(gray: np.ndarray, rgb: np.ndarray | None, width: int, psf_px: float) -> Glow | None:
    """The star-free planes of a photo (full size ``width`` px, star width ``psf_px``) from its pixels, in colour when
    ``rgb`` is given. None when it is too small."""
    from scipy import ndimage

    native = width / gray.shape[1]
    b = bin_factor(gray.shape[1], gray.shape[0], width, psf_px)
    h, w = (gray.shape[0] // b) * b, (gray.shape[1] // b) * b
    if h < 8 or w < 8:
        return None

    def bin_(a):
        return a[:h, :w].reshape(h // b, b, w // b, b).mean(axis=(1, 3))

    lum = ndimage.median_filter(bin_(gray), size=MEDIAN_SIZE)
    red = None
    if rgb is not None:
        red = ndimage.median_filter(bin_(rgb[..., 0] - rgb[..., 1]), size=MEDIAN_SIZE)
    return Glow(lum.astype(np.float32), None if red is None else red.astype(np.float32), native * b)
