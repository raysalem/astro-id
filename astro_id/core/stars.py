"""Star / bright-source detection on a grayscale array."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi


@dataclass
class Detections:
    x: np.ndarray  # pixel coords in the array that was searched (0-based, origin top-left)
    y: np.ndarray
    flux: np.ndarray
    peak: np.ndarray
    npix: np.ndarray
    noise: float
    background: float
    scale: float = 1.0  # full-resolution pixels per searched-array pixel (``scaled``); flux and peak stay per searched pixel

    def __len__(self) -> int:
        return len(self.x)

    def scaled(self, factor: float) -> "Detections":
        """Map coordinates from a reduced array back to full resolution."""
        return Detections((self.x + 0.5) * factor - 0.5, (self.y + 0.5) * factor - 0.5, self.flux,
                          self.peak, self.npix * factor * factor, self.noise, self.background, self.scale * factor)

    def order(self) -> np.ndarray:
        """Brightest first: flux within the blob."""
        return np.argsort(-self.flux)

    def order_by_peak(self) -> np.ndarray:
        """Brightest first by peak (saturated stars and planets on top), flux breaking ties. Large diffuse
        blobs (Milky Way patches) have big summed flux but modest peaks, so they sink."""
        return np.lexsort((-self.flux, -self.peak))

    def order_by_brightness(self, clip_frac: float = 0.97) -> np.ndarray:
        """Like order_by_peak, but peaks within ``clip_frac`` of the highest are one tie, ranked by flux.

        An 8-bit image at its own resolution (a downscaled copy, not halved again) clips hundreds of stars
        at 252-255; their peaks then rank by JPEG noise and a V 1.8 star fell to rank ~190 (B-E1)."""
        if len(self.peak) == 0:
            return np.zeros(0, int)
        pk = np.minimum(self.peak, clip_frac * float(np.max(self.peak)))
        return np.lexsort((-self.flux, -pk))


def background_map(img: np.ndarray, cell: int = 64, aligned: bool = False) -> np.ndarray:
    """Smooth sky background: per-cell medians, 3x3 median-filtered, interpolated back to the image size.

    ``aligned=True`` interpolates each median from its cell centre. The default (``ndi.zoom``) pins the first
    and last cells to the image edges, which shifts the mesh by up to half a cell: on a steep sky gradient
    (twilight) the residual then keeps a ramp larger than a faint star (B-E3). The default is kept for the
    solve's detection, whose results the examples pin."""
    h, w = img.shape
    gh, gw = max(1, h // cell), max(1, w // cell)
    small = img[: gh * cell, : gw * cell].reshape(gh, cell, gw, cell)
    med = np.median(small, axis=(1, 3))
    med = ndi.median_filter(med, size=3, mode="nearest")
    if aligned:
        yy = (np.arange(h, dtype=np.float32) + 0.5) / cell - 0.5   # pixel centre in cell-index units
        xx = (np.arange(w, dtype=np.float32) + 0.5) / cell - 0.5
        y0 = np.clip(np.floor(yy).astype(int), 0, gh - 1)
        x0 = np.clip(np.floor(xx).astype(int), 0, gw - 1)
        y1, x1 = np.minimum(y0 + 1, gh - 1), np.minimum(x0 + 1, gw - 1)
        fy = np.clip(yy - y0, 0.0, 1.0)[:, None]          # edges clamp to the outer cell's median
        fx = np.clip(xx - x0, 0.0, 1.0)[None, :]
        top = med[y0][:, x0] * (1 - fx) + med[y0][:, x1] * fx
        bot = med[y1][:, x0] * (1 - fx) + med[y1][:, x1] * fx
        return (top * (1 - fy) + bot * fy).astype(img.dtype, copy=False)
    zoom = (h / gh, w / gw)
    bg = ndi.zoom(med, zoom, order=1, mode="nearest")
    out = np.empty_like(img)
    hh, ww = min(h, bg.shape[0]), min(w, bg.shape[1])
    out[:hh, :ww] = bg[:hh, :ww]
    if hh < h:
        out[hh:, :] = out[hh - 1 : hh, :]
    if ww < w:
        out[:, ww:] = out[:, ww - 1 : ww]
    return out


def detect(img: np.ndarray, sigma: float = 5.0, smooth: float = 1.0, max_npix: int | None = None,
           cell: int = 64, aligned: bool = False) -> Detections:
    """Threshold above a smooth background, label blobs, return flux-weighted centroids.
    ``aligned``: centre-aligned background mesh (see background_map)."""
    return _detect(img, sigma, smooth, max_npix, cell, aligned)[0]


def detect_bg(img: np.ndarray, sigma: float = 5.0, smooth: float = 1.0, cell: int = 64):
    """(``detect``, its background map): the coarse pass of the coarse-to-fine solve, whose background the full-
    resolution windows reuse (``refine``)."""
    return _detect(img, sigma, smooth, None, cell, False, with_bg=True)


def _detect(img, sigma, smooth, max_npix, cell, aligned, with_bg: bool = False):
    bg = background_map(img, cell, aligned)
    res = img - bg
    mad = np.median(np.abs(res - np.median(res)))
    noise = float(max(1.4826 * mad, 1e-3))
    sm = ndi.gaussian_filter(res, smooth) if smooth > 0 else res
    noise_s = float(max(1.4826 * np.median(np.abs(sm - np.median(sm))), 1e-4))
    mask = sm > sigma * noise_s
    lab, n = ndi.label(mask)
    if n == 0:
        z = np.zeros(0)
        det = Detections(z, z, z, z, z, noise, float(np.median(bg)))
        return (det, bg) if with_bg else (det,)
    idx = np.arange(1, n + 1)
    w = np.clip(res, 0, None)
    flux = ndi.sum(w, lab, idx)
    npix = ndi.sum(np.ones_like(res), lab, idx)
    peak = ndi.maximum(img, lab, idx)
    with np.errstate(invalid="ignore", divide="ignore"):
        cy, cx = np.array(ndi.center_of_mass(w, lab, idx)).T
    keep = (npix >= max(2, smooth * smooth)) & np.isfinite(cx) & (flux > 0)
    if max_npix:
        keep &= npix <= max_npix
    det = Detections(cx[keep], cy[keep], flux[keep], peak[keep], npix[keep], noise, float(np.median(bg)))
    return (det, bg) if with_bg else (det,)


def smoothed_noise(img: np.ndarray, bg, smooth: float, tile: int = 128, tiles: int = 25) -> float:
    """``detect``'s noise of the smoothed residual (1.4826 MAD), estimated on ``tiles`` sample tiles of ``img``
    on a regular grid instead of the whole image (``bg`` at ``img``'s size, or a callable (y0, y1, x0, x1) -> bg).
    Each tile is smoothed with a margin of 4 sigma, so its centre equals the whole-image smoothing."""
    h, w = img.shape
    pad = int(np.ceil(4 * smooth)) + 1
    n = max(1, int(np.sqrt(tiles)))
    vals = []
    for ty in np.linspace(0, max(h - tile, 0), n).astype(int):
        for tx in np.linspace(0, max(w - tile, 0), n).astype(int):
            y0, y1 = max(ty - pad, 0), min(ty + tile + pad, h)
            x0, x1 = max(tx - pad, 0), min(tx + tile + pad, w)
            r = img[y0:y1, x0:x1] - bg(y0, y1, x0, x1)
            s = ndi.gaussian_filter(r, smooth) if smooth > 0 else r
            vals.append(s[ty - y0: ty - y0 + tile, tx - x0: tx - x0 + tile].ravel())
    v = np.concatenate(vals)
    return float(max(1.4826 * np.median(np.abs(v - np.median(v))), 1e-4))


REFINE_PAD_SIGMA = 3.0   # refine: window margin in smoothing sigmas (the kernel's weight beyond 3 sigma is 0.3 %)


def refine(img: np.ndarray, bg_at, xs, ys, r: int, smooth: float, noise_s: float, sigma: float = 5.0,
           noise: float = 0.0, background: float = 0.0, grow: int = 3) -> Detections:
    """Detections measured at ``img``'s full resolution in small windows only (the coarse-to-fine solve).

    One square window of half-size ``r`` + 3 smoothing sigmas around each (``xs``, ``ys``) (``img`` px): a coarse
    star or a predicted catalog star. ``bg_at(yy, xx)`` gives the background at integer pixel arrays; ``noise_s`` is
    the whole image's smoothed-residual noise (``smoothed_noise``). Each window is smoothed, thresholded,
    labelled and measured as ``detect`` does (flux-weighted centroid, flux, peak, pixel count), the windows in
    batches as one stack. The REFINE_PAD_SIGMA margin makes the smoothing inside match the whole-image one. A blob that
    touches its window's edge (larger than the window) is dropped there; a blob seen in two windows is kept once
    (keyed by its first pixel, the order ``detect`` numbers blobs in)."""
    found: dict[int, tuple] = {}
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    for _ in range(grow + 1):   # windows whose centre sits on a blob larger than the window: again, twice as large
        again = _refine_once(img, bg_at, xs, ys, int(r), smooth, sigma * noise_s, found)
        if not again.any():
            break
        xs, ys, r = xs[again], ys[again], 2 * r + 1
    if not found:
        z = np.zeros(0)
        return Detections(z, z, z, z, z, noise, background)
    v = np.array([found[k] for k in sorted(found)], float)
    keep = (v[:, 4] >= max(2, smooth * smooth)) & np.isfinite(v[:, 0]) & (v[:, 2] > 0)
    v = v[keep]
    return Detections(v[:, 0], v[:, 1], v[:, 2], v[:, 3], v[:, 4], noise, background)


def _refine_once(img, bg_at, xs, ys, r: int, smooth: float, thr: float, found: dict, batch: int = 256) -> np.ndarray:
    """One pass of ``refine`` at window half-size ``r``: adds the measured blobs to ``found``; returns which windows
    have their centre on a blob that touches the window edge."""
    h, w = img.shape
    pad = int(np.ceil(REFINE_PAD_SIGMA * smooth)) + 1
    half = int(r) + pad
    S = 2 * half + 1
    cx = np.clip(np.round(np.asarray(xs, float)).astype(int), half, max(w - 1 - half, half))
    cy = np.clip(np.round(np.asarray(ys, float)).astype(int), half, max(h - 1 - half, half))
    again = np.zeros(len(cx), bool)
    if S > min(h, w) or len(cx) == 0:
        return again
    off = np.arange(S) - half
    st = np.zeros((3, 3, 3), bool)
    st[1] = ndi.generate_binary_structure(2, 1)        # 4-connected inside a window, never across windows
    for k0 in range(0, len(cx), batch):
        yy = cy[k0:k0 + batch, None] + off[None, :]      # (n, S)
        xx = cx[k0:k0 + batch, None] + off[None, :]
        n = len(yy)
        raw = img[yy[:, :, None], xx[:, None, :]]
        res = raw - bg_at(yy[:, :, None], xx[:, None, :])
        sm = ndi.gaussian_filter(res, (0, smooth, smooth)) if smooth > 0 else res
        lab, nl = ndi.label(sm > thr, structure=st)
        if nl == 0:
            continue
        edge = np.zeros(nl + 1, bool)
        for e in (lab[:, 0, :], lab[:, -1, :], lab[:, :, 0], lab[:, :, -1]):
            edge[np.unique(e)] = True
        sel = lab > 0                                    # sums over the labelled pixels only (bincount, no sorting)
        L = lab[sel]
        wv = np.clip(res[sel], 0, None)
        gy = np.broadcast_to(yy[:, :, None], lab.shape)[sel]
        gx = np.broadcast_to(xx[:, None, :], lab.shape)[sel]
        flux = np.bincount(L, wv, nl + 1)[1:]
        npix = np.bincount(L, None, nl + 1)[1:].astype(float)
        peak = np.full(nl + 1, -np.inf)
        np.maximum.at(peak, L, raw[sel])
        peak = peak[1:]
        first = np.full(nl + 1, np.iinfo(np.int64).max, np.int64)
        np.minimum.at(first, L, gy.astype(np.int64) * w + gx)
        first = first[1:]
        with np.errstate(invalid="ignore", divide="ignore"):
            mx = np.bincount(L, wv * gx, nl + 1)[1:] / flux
            my = np.bincount(L, wv * gy, nl + 1)[1:] / flux
        again[k0:k0 + n] = edge[lab[:, half, half]] & (lab[:, half, half] > 0)
        ok = ~edge[1:]
        for key, x_, y_, f_, p_, n_ in zip(first[ok], mx[ok], my[ok], flux[ok], peak[ok], npix[ok]):
            found.setdefault(int(key), (x_, y_, f_, p_, n_))
    return again


def fwhm_estimate(det: Detections) -> float:
    """Rough PSF FWHM (pixels of the searched array) from blob areas of mid-bright stars."""
    if len(det) < 5:
        return 3.0
    o = det.order()
    mid = o[len(o) // 10 : max(len(o) // 2, len(o) // 10 + 1)]
    area = np.median(det.npix[mid])
    return float(max(1.5, 2 * np.sqrt(area / np.pi)))
