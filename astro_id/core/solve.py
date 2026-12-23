"""Plate solving: ASTAP on a central crop, then a full-frame TAN-SIP refit against Hipparcos.

Everything here works on pixels in memory; when ASTAP fails, a caller's ``fallback`` may supply a solution.
"""
from __future__ import annotations

import logging
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from astropy.coordinates import SkyCoord
import astropy.units as u
from astropy.io import fits
from astropy.wcs import WCS
from astropy.wcs.utils import fit_wcs_from_points
from PIL import Image
from scipy.spatial import cKDTree
from scipy.stats import binom

from . import data
from .stars import Detections, detect, detect_bg, fwhm_estimate, refine, smoothed_noise

log = logging.getLogger("astro_id")

REDUCE = 2  # large frames: detection / crop work happens on a 1/2-scale image
REDUCE_MIN_EDGE = 6000  # ... only when the long edge is at least this (so the work image keeps >= 3000 px);
#                        smaller images are worked at full size
SMOOTH_SCALES = (1.0, 3.0, 6.0, 12.0)  # gaussian sigma in reduced pixels
CORNER_GROWTH = 0.0  # optional extra match radius toward the corners (0: corners are handled by ring growth)
RING_MAG, RING_RADIUS, RING_MAX_DET = 5.5, 15.0, 400  # corner growth: bright stars, radius px @3000 wide


def reduce_for(width: int, height: int) -> int:
    """Integer downscale for detection and the ASTAP crops.

    Halving a 60-megapixel frame costs nothing (stars span several pixels), but a web-sized copy has
    1-2 px stars already: halving it again merged or erased the faint ones, and ASTAP then saw a
    ~300"/px image (B-E1). Small images are therefore used as they are."""
    return REDUCE if max(width, height) >= REDUCE_MIN_EDGE else 1


# Below this long edge a failed solve is reported as "image too small". Measured (B-E1) on 8 A7R IV 20 mm
# frames: all solve at grade A from 2400 px; at 2000 a twilight frame fails and one solves only at grade C.
TOO_SMALL_EDGE = 2400


def small_image_hint(width: int, height: int) -> str:
    """One sentence for a failed solve of a small image, '' for a large one."""
    if max(width, height) >= TOO_SMALL_EDGE:
        return ""
    return (f"too few stars at this size ({max(width, height)} px long edge); "
            f"use a larger copy (at least {TOO_SMALL_EDGE} px)")


# ---------------------------------------------------------------- ASTAP discovery
def find_astap() -> tuple[Path | None, Path | None]:
    """Return (executable, database dir). ASTAP_PATH may point at the exe or its folder."""
    cands: list[Path] = []
    env = os.environ.get("ASTAP_PATH")
    if env:
        p = Path(env)
        cands += [p] if p.suffix.lower() == ".exe" or p.is_file() else [p / "astap_cli.exe", p / "astap.exe",
                                                                        p / "astap_cli", p / "astap"]
    for base in [os.environ.get("LOCALAPPDATA"), os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")]:
        if base:
            cands += [Path(base) / "astap" / "astap_cli.exe", Path(base) / "astap" / "astap.exe"]
    for name in ("astap_cli", "astap"):
        w = shutil.which(name)
        if w:
            cands.append(Path(w))
    cands += [Path("/opt/astap/astap_cli"), Path("/opt/astap/astap")]
    exe = next((c for c in cands if c.is_file()), None)
    if exe is None:
        return None, None
    dbs = [os.environ.get("ASTAP_DB"), str(exe.parent)]
    db = next((Path(d) for d in dbs if d and any(Path(d).glob("*_0101.*"))), None)
    return exe, db


def available_databases(db: Path | None) -> set[str]:
    if not db:
        return set()
    return {p.name.split("_")[0].lower() for p in db.glob("*_0101.*")}


def plain_path(p: Path) -> Path:
    """``p`` in a spelling ASTAP can open. On Windows it reads its arguments in the old code page and fails on a path
    with other letters (a user name, for example), so such a path is given by its short 8.3 name where it has one."""
    if sys.platform != "win32" or str(p).isascii():
        return p
    import ctypes

    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(p), buf, len(buf))
    return Path(buf.value) if 0 < n < len(buf) and buf.value.isascii() else p


def _work_dir() -> tempfile.TemporaryDirectory:
    """A private temporary folder for the pictures ASTAP reads, on a path it can open (:func:`plain_path`)."""
    parents: list = [None]
    if not plain_path(Path(tempfile.gettempdir())).as_posix().isascii():     # no short name on this drive
        parents = [d for d in (os.environ.get("PROGRAMDATA"), os.environ.get("PUBLIC")) if d and d.isascii()] + [None]
    for parent in parents[:-1]:
        try:
            return tempfile.TemporaryDirectory(prefix="astro-id-", dir=parent)
        except OSError:
            continue
    return tempfile.TemporaryDirectory(prefix="astro-id-")


def _plain_db(db: Path | None, work: Path) -> Path | None:
    """The star database folder on a path ASTAP can open. ASTAP finds no star at all in a folder it cannot spell, its
    own included (it sits under the user's name), and says "no solution": such a folder gets a plain second name, a
    junction in ``work``. The caller removes it (:func:`_drop_link`)."""
    if db is None or sys.platform != "win32" or str(plain_path(db)).isascii():
        return db
    import _winapi

    link = work / "db"
    try:
        _winapi.CreateJunction(str(db), str(link))
    except OSError as exc:
        log.warning("ASTAP cannot open %s: %s", db, exc)
        return db
    return link


def _drop_link(work: Path) -> None:
    """Remove the junction, never what it points to."""
    if os.path.isjunction(work / "db"):
        try:
            os.unlink(work / "db")
        except OSError as exc:      # the folder's own clean-up treats it as a link too
            log.warning("could not remove %s: %s", work / "db", exc)


# ---------------------------------------------------------------- limits a caller sets
class SolveStopped(Exception):
    """The caller's time limit passed or it cancelled (raised inside a solve; ``solve_gray`` turns it into an error)."""


@dataclass
class Limits:
    """What a calling program asks of one solve: an end (``time.monotonic``), a cancel event (``threading.Event`` or
    anything with ``is_set``) and where the camera points, (RA, Dec) in degrees."""
    end: float | None = None
    cancel: object | None = None
    near: tuple[float, float] | None = None

    def check(self) -> None:
        if self.cancel is not None and self.cancel.is_set():
            raise SolveStopped("cancelled")
        if self.end is not None and time.monotonic() >= self.end:
            raise SolveStopped("time limit reached")


    def wait_s(self, most: float) -> float:
        """How long one blocking call may take: ``most``, or the time left."""
        self.check()
        return most if self.end is None else min(most, self.end - time.monotonic() + 0.05)   # past the end, so it shows


NO_LIMITS = Limits()


# ---------------------------------------------------------------- results
@dataclass
class Solution:
    solved: bool
    solver: str | None = None
    wcs: WCS | None = None
    width: int = 0
    height: int = 0
    matched: int = 0
    rms_px: float | None = None
    grade: str | None = None
    lim_mag: float | None = None
    psf_px: float = 4.0
    error: str | None = None
    det: Detections | None = None  # full-res coordinates
    match_xy: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))
    match_resid: np.ndarray = field(default_factory=lambda: np.zeros(0))
    match_hip: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=int))
    attempts: list[str] = field(default_factory=list)
    det_smooth: float = 1.0  # detection smoothing scale (reduced px) the fit used
    reduce: int = REDUCE  # downscale of the work image (1 = the photo's own pixels, see reduce_for)
    notes: list[str] = field(default_factory=list)  # plain-language caveats for the frame's warnings
    trail: list[dict] = field(default_factory=list)  # structured solve records for the frame's steps
    lim_method: str | None = None  # how lim_mag was estimated
    glow: object | None = None  # glow.Glow: the star-free photo for extended-light evidence (set by the pipeline)

    @property
    def center(self) -> tuple[float, float] | None:
        if self.wcs is None:
            return None
        c = self.wcs.pixel_to_world((self.width - 1) / 2, (self.height - 1) / 2)
        return float(c.ra.deg), float(c.dec.deg)

    def fov_deg(self) -> tuple[float, float] | None:
        if self.wcs is None:
            return None
        w, h = self.width - 1, self.height - 1
        l, r = self.wcs.pixel_to_world([0, w], [h / 2, h / 2])
        t, b = self.wcs.pixel_to_world([w / 2, w / 2], [0, h])
        return float(l.separation(r).deg), float(t.separation(b).deg)

    def local_error(self, x: float, y: float, k: int = 8) -> float:
        """Predicted pixel error at (x, y): RMS of the k nearest matched stars' residuals,
        inflated when the point is far from any matched star (extrapolation)."""
        if len(self.match_resid) == 0:
            return 50.0
        tree = cKDTree(self.match_xy)
        kk = min(k, len(self.match_resid))
        d, i = tree.query([x, y], k=kk)
        d, i = np.atleast_1d(d), np.atleast_1d(i)
        local = float(np.sqrt(np.mean(self.match_resid[i] ** 2)))
        spacing = math.sqrt(self.width * self.height / max(len(self.match_resid), 1))
        return local * (1.0 + max(0.0, d[0] - spacing) / spacing)


def grade_for(matched: int, rms: float | None) -> str | None:
    if rms is None or matched < 6:
        return None
    if matched >= 100 and rms <= 1.0:
        return "A"
    if matched >= 30 and rms <= 2.0:
        return "B"
    return "C"


# ---------------------------------------------------------------- geometry helpers
def pixel_scale_deg(exif, width: int, height: int) -> float | None:
    """Full-resolution pixel scale (deg/px) at the image center from EXIF focal length."""
    f35 = exif.focal35_mm if exif and exif.focal35_mm else None
    if f35 is None and exif and exif.focal_mm:
        f35 = exif.focal_mm  # assume full frame
    if not f35:
        return None
    pitch = 36.0 / max(width, height)
    return math.degrees(math.atan(pitch / f35))


def span_deg(npx: float, scale_deg: float) -> float:
    """Angular span of npx pixels centered on the axis of a rectilinear lens."""
    pitch_over_f = math.tan(math.radians(scale_deg))
    return 2 * math.degrees(math.atan(npx / 2 * pitch_over_f))


def npx_for_span(deg: float, scale_deg: float) -> int:
    return int(2 * math.tan(math.radians(deg / 2)) / math.tan(math.radians(scale_deg)))


def _wcs_from_header_dict(h: dict, nx: int, ny: int) -> WCS:
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crpix = [float(h["CRPIX1"]), float(h["CRPIX2"])]
    w.wcs.crval = [float(h["CRVAL1"]), float(h["CRVAL2"])]
    w.wcs.cd = [[float(h["CD1_1"]), float(h["CD1_2"])], [float(h["CD2_1"]), float(h["CD2_2"])]]
    w.pixel_shape = (nx, ny)
    return w


def wcs_to_full(sub_wcs: WCS, nx: int, ny: int, to_full) -> WCS:
    """Re-express a WCS defined on a crop/binned image in full-resolution image pixels.

    `to_full(u, v)` maps crop pixel coords (0-based) to full-res pixel coords (0-based)."""
    gu, gv = np.meshgrid(np.linspace(0, nx - 1, 9), np.linspace(0, ny - 1, 9))
    gu, gv = gu.ravel(), gv.ravel()
    sky = sub_wcs.pixel_to_world(gu, gv)
    fx, fy = to_full(gu, gv)
    # proj_point='center' mis-centres some fields (seen near RA 0/360 and high dec): pass it explicitly
    return fit_wcs_from_points((fx, fy), sky, proj_point=sky[len(sky) // 2], projection="TAN")


# ---------------------------------------------------------------- ASTAP
WIDE_DB_FOV = 20.0  # field height (deg) from which the wide W08 database is used


def pick_database(fov: float, dbs: set[str]) -> str | None:
    """ASTAP database for a field-height guess. ``fov`` 0 is ASTAP's blind mode, which only searches
    fields of 0.3-10 deg, so it gets the narrow database."""
    if fov >= WIDE_DB_FOV and "w08" in dbs:
        return "w08"
    if fov < WIDE_DB_FOV:
        return next((d for d in ("d50", "d20", "d05", "v50", "h18", "g05") if d in dbs), None)
    return None


ASTAP_TIMEOUT_S = 180


ASTAP_BROKEN = {16: "ASTAP could not read the picture astro-id gave it", 32: "ASTAP found no star database",
                33: "ASTAP could not read its star database"}   # exit codes that say nothing about the photo


def run_astap(fits_path: Path, fov: float, exe: Path, db: Path | None, timeout: int = ASTAP_TIMEOUT_S,
              downsample: int | None = None, tolerance: float | None = None, limits: Limits = NO_LIMITS) -> dict | None:
    """One ASTAP run: its answer, or None. Its exit code is left beside the picture in ``<name>.exit``, not returned:
    programs replace this function and rely on what it returns."""
    cmd = [str(exe), "-f", str(fits_path), "-fov", f"{fov:.3f}", "-r", "180"]
    if limits.near is not None:     # the search starts there and spirals outwards, still over the whole sky
        cmd += ["-ra", f"{limits.near[0] % 360 / 15:.5f}", "-spd", f"{limits.near[1] + 90:.4f}"]   # hours, from the south pole
    if tolerance is not None:
        cmd += ["-t", f"{tolerance:g}"]
    if db:
        cmd += ["-d", str(plain_path(db))]
        pick = pick_database(fov, available_databases(db))
        if pick:
            cmd += ["-D", pick]
    if downsample is not None:
        cmd += ["-z", str(downsample)]
    ini = fits_path.with_suffix(".ini")
    end = time.monotonic() + timeout
    run = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        while True:
            limits.check()
            left = end - time.monotonic()
            if left <= 0:
                return None
            try:
                run.wait(left if limits.end is None and limits.cancel is None else min(left, 0.1))
                break
            except subprocess.TimeoutExpired:
                continue
    finally:
        if run.poll() is None:
            run.kill()
            run.wait()
    fits_path.with_suffix(".exit").write_text(str(run.returncode))
    if not ini.exists():
        return None
    h = {}
    for line in ini.read_text(errors="replace").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            h[k.strip()] = v.strip()
    if h.get("PLTSOLVD", "F").upper() != "T":
        return None
    return h


def _write_fits(a: np.ndarray, path: Path) -> None:
    lo, hi = np.percentile(a, 0.5), np.percentile(a, 99.995)
    scaled = np.clip((a - lo) / max(hi - lo, 1e-6), 0, 1) * 65000
    fits.PrimaryHDU(scaled.astype(np.uint16)).writeto(path, overwrite=True)


COARSE_ARCSEC = 100.0  # work image coarser than this ("/px): stars are 1-2 px, see coarse_work_image()
LOOSE_TOLERANCE = 0.014  # ASTAP quad tolerance for coarse images (ASTAP default 0.007)


def coarse_work_image(scale_full: float | None, reduce: float) -> bool:
    """True when the work image's pixels are coarse (a downscaled copy, or a halved 24 MP frame at 20 mm).

    Stars are then 1-2 px, so each star position is uncertain by a larger share of the small quads ASTAP
    builds, and ASTAP's default quad tolerance rejects true matches (B-E1). A full-size 60 MP frame at 20 mm
    is worked at ~78"/px and never takes this path."""
    return bool(scale_full) and reduce * scale_full * 3600 >= COARSE_ARCSEC


def astap_attempts(gray: np.ndarray, scale_full: float | None, full_w: int, full_h: int):
    """Yield (label, crop array, fov_height_deg, to_full, quad tolerance or None) attempts,
    cheapest/likeliest first."""
    seen: set[tuple] = set()
    for att in _astap_attempts(gray, scale_full, full_w, full_h):
        key = (att[1].shape, round(att[2], 6), tuple(np.round(att[3](0, 0), 1)), att[4])
        if key not in seen:  # a bin clamped to the work scale can repeat an earlier attempt
            seen.add(key)
            yield att


def _astap_attempts(gray: np.ndarray, scale_full: float | None, full_w: int, full_h: int):
    rh, rw = gray.shape
    R = full_w / rw  # reduce factor actually applied

    def make(cx_f: float, cy_f: float, size_full: int, bin_full: float, label: str, tol: float | None = None,
             upsample: bool = False):
        # Never finer than the work image by accident: a BOX upsample of a reduced image only adds blocky,
        # blurred pixels (B-E1). ``upsample`` asks for a smooth 2x of the work pixels on purpose.
        bin_full = R / 2 if upsample else max(bin_full, R)
        size_r = int(min(size_full / R, rw, rh))
        x0 = int(round(min(max(cx_f / R - size_r / 2, 0), rw - size_r)))
        y0 = int(round(min(max(cy_f / R - size_r / 2, 0), rh - size_r)))
        crop = gray[y0 : y0 + size_r, x0 : x0 + size_r]
        n = max(64, int(round(size_r * R / bin_full)))
        img = np.asarray(Image.fromarray(crop).resize((n, n), Image.BICUBIC if upsample else Image.BOX),
                         dtype=np.float32)
        k = size_r / n

        def to_full(uu, vv, x0=x0, y0=y0, k=k):
            return (x0 + (np.asarray(uu) + 0.5) * k) * R - 0.5, (y0 + (np.asarray(vv) + 0.5) * k) * R - 0.5

        fov = span_deg(size_r * R, scale_full) if scale_full else 0.0
        return label, img, fov, to_full, tol

    cx, cy = full_w / 2, full_h / 2
    if scale_full is None:
        yield make(cx, cy, min(full_w, full_h), max(1, min(full_w, full_h) / 1400), "center-auto")
        return
    fov_h = span_deg(full_h, scale_full)
    base_bin = min(8, max(1, round(120 / (scale_full * 3600))))
    if fov_h <= 35:  # narrow field: solve the frame directly
        side = min(full_w, full_h)
        yield make(cx, cy, side, max(1, side / 1500), "full")
        yield make(cx, cy, side, max(1, side / 1000), "full-bin")
        return
    s30 = min(npx_for_span(30, scale_full), full_h)
    s40 = min(npx_for_span(40, scale_full), full_h)
    yield make(cx, cy, s30, base_bin, f"c30/b{base_bin}")
    if coarse_work_image(scale_full, R):
        # small photos: the same field at the work scale, then smoothly 2x upsampled (stars ~3 px, which
        # ASTAP's detector handles better), both with a looser quad tolerance. Measured on 8 frames at
        # 1600-6400 px, the two together solve what the default attempts miss (dev-notes BUGS B-E1).
        bw = round(R)
        yield make(cx, cy, s30, R, f"c30/b{bw}/t", LOOSE_TOLERANCE)
        yield make(cx, cy, s30, R, f"c30/up2/t", LOOSE_TOLERANCE, upsample=True)
    yield make(cx, cy, s30, base_bin + 1, f"c30/b{base_bin + 1}")
    yield make(cx, cy, s40, base_bin + 1, f"c40/b{base_bin + 1}")
    for dx, dy, tag in [(0, -0.25, "up"), (0, 0.25, "down"), (-0.25, 0, "left"), (0.25, 0, "right")]:
        yield make(cx + dx * full_w, cy + dy * full_h, s30, base_bin + 1, f"c30-{tag}")
    yield make(cx, cy, s30, max(1, base_bin - 1), f"c30/b{max(1, base_bin - 1)}")


# Field-height guesses (deg) for frames whose field is unknown or whose EXIF guess failed (B-E4). ASTAP's
# blind mode (-fov 0) only searches 0.3-10 deg, so wide frames need a guess; ASTAP accepts a guess within
# roughly 0.7-1.4x of the true height, hence a ~1.4x ladder. Measured: a 21.5 deg frame solves from 21 and
# 15 (W08), a 14.7 deg frame from 21 (W08), a 1.49 deg frame from 1.7 and 1.2 (D50).
FOV_LADDER = (60.0, 42.0, 30.0, 21.0, 15.0, 10.5, 7.4, 5.2, 3.6, 2.5, 1.8, 1.25, 0.9)
LADDER_NARROWER, LADDER_WIDER = 4.0, 1.5  # with an EXIF guess, try fields this much narrower / wider only
STAR_LIST_N = 300  # brightest detections drawn into the star-list image (ASTAP's own default uses 500)
STAR_LIST_HEIGHT = 1400  # px; ASTAP solves best at 1000-3000 px image height
LADDER_MIN_STARS = 30  # ASTAP needs ~30 stars; below this the ladder is not tried


def fov_ladder(exif_fov: float | None) -> list[float]:
    """Field heights to try when the first attempts failed. Without EXIF: the whole ladder, wide first
    (wide guesses fail in under a second). With an EXIF guess: that guess first, then the ladder steps
    between 1/4 and 1.5x of it, nearest first (cropped or resized copies and EXIF without a crop factor
    make the real field narrower than the guess)."""
    if not exif_fov:
        return list(FOV_LADDER)
    lo, hi = exif_fov / LADDER_NARROWER, exif_fov * LADDER_WIDER
    near = sorted((f for f in FOV_LADDER if lo <= f <= hi), key=lambda f: abs(math.log(f / exif_fov)))
    return [exif_fov] + near


def star_list_image(det: Detections, work_w: int, work_h: int, n: int = STAR_LIST_N,
                    height: int = STAR_LIST_HEIGHT):
    """The ``n`` brightest detections drawn as clean round stars on a flat, noisy background.

    Heavily processed frames (stretched Milky Way, a carpet of unresolved stars, nebula glow) leave ASTAP's
    own star finder with 0 stars; the engine's detector, with its local background, still finds them. This
    is the image form of a star list (astrometry.net solves from an x/y list the same way). Returns
    (image, to_full) with ``to_full`` mapping image pixels to full-resolution pixels given the work
    image's reduce factor via ``det``'s coordinates (work pixels)."""
    k = height / work_h
    w = max(64, round(work_w * k))
    img = np.random.default_rng(0).normal(1000.0, 30.0, (height, w))
    order = det.order_by_brightness()[:n]
    if len(order):
        flux = np.maximum(det.flux[order], 0.0)
        amp = 300.0 + 30000.0 * np.sqrt(flux / max(float(flux.max()), 1e-9))
        r = 4
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        for x, y, a in zip(det.x[order] * k, det.y[order] * k, amp):
            x0, y0 = int(round(x)), int(round(y))
            if r < x0 < w - r - 1 and r < y0 < height - r - 1:
                img[y0 - r:y0 + r + 1, x0 - r:x0 + r + 1] += a * np.exp(-((xx + x0 - x) ** 2 + (yy + y0 - y) ** 2)
                                                                        / (2 * 1.3 ** 2))
    return np.clip(img, 0, 65000).astype(np.float32), k


def _write_raw_fits(a: np.ndarray, path: Path) -> None:
    fits.PrimaryHDU(np.clip(a, 0, 65000).astype(np.uint16)).writeto(path, overwrite=True)


def ladder_attempts(det: Detections | None, gray_shape: tuple[int, int], scale_full: float | None,
                    full_w: int, full_h: int):
    """Yield (label, image, fov, to_full, writer) for the field-size ladder on the star-list image."""
    if det is None or len(det) < LADDER_MIN_STARS:
        return
    rh, rw = gray_shape
    R = full_w / rw
    exif_fov = span_deg(full_h, scale_full) if scale_full else None
    img, k = star_list_image(det, rw, rh)

    def to_full(uu, vv, k=k):
        return (np.asarray(uu) / k + 0.5) * R - 0.5, (np.asarray(vv) / k + 0.5) * R - 0.5

    for fov in fov_ladder(exif_fov):
        yield f"stars/fov{fov:g}", img, fov, to_full, _write_raw_fits


def solve_with_astap(gray, scale_full, full_w, full_h, attempts_log: list[str],
                     det: Detections | None = None, trail: list[dict] | None = None,
                     limits: Limits = NO_LIMITS) -> WCS | None:
    """Try the prepared attempts (``astap_attempts``), then the field-size ladder (``ladder_attempts``).
    Without EXIF the ladder goes first: the single blind attempt only covers fields of 0.3-10 deg and takes
    about a minute to fail."""
    exe, db = find_astap()
    if exe is None:
        attempts_log.append("astap: not found")
        return None

    def prepared():
        for label, img, fov, to_full, tol in astap_attempts(gray, scale_full, full_w, full_h):
            yield label, img, fov, to_full, tol, _write_fits

    def ladder():
        for label, img, fov, to_full, writer in ladder_attempts(det, gray.shape, scale_full, full_w, full_h):
            yield label, img, fov, to_full, None, writer

    order = (ladder, prepared) if scale_full is None else (prepared, ladder)
    more = {} if limits is NO_LIMITS else {"limits": limits}     # a replaced run_astap may not know the argument
    with _work_dir() as td:
        work = plain_path(Path(td))
        db = _plain_db(db, work)
        try:
            for label, img, fov, to_full, tol, writer in (a for gen in order for a in gen()):
                limits.check()
                fp = work / "crop.fits"
                for ext in (".ini", ".wcs", ".exit"):
                    fp.with_suffix(ext).unlink(missing_ok=True)
                writer(img, fp)
                t0 = time.time()
                h = run_astap(fp, fov, exe, db, tolerance=tol, **more)
                dt = time.time() - t0
                try:
                    code = int(fp.with_suffix(".exit").read_text())
                except (OSError, ValueError):
                    code = None
                attempts_log.append(f"astap {label} fov={fov:.1f}: {'ok' if h else 'fail'} ({dt:.1f}s"
                                    + (")" if h or code in (None, 1) else f", exit code {code}: "
                                       + (ASTAP_BROKEN.get(code) or ("not enough stars" if code == 2 else "unknown")) + ")"))
                if trail is not None:
                    trail.append({"kind": "astap", "label": label, "fov": round(float(fov), 2),
                                  "database": pick_database(fov, available_databases(db)), "radius_deg": 180,
                                  "downsample": None, "tolerance": tol, "image": [int(img.shape[1]), int(img.shape[0])],
                                  "elapsed_s": round(dt, 1),
                                  "result": "solved" if h else ("timeout" if dt >= ASTAP_TIMEOUT_S - 1 else "no solution")})
                    if not h and code is not None:
                        trail[-1]["exit_code"] = code
                if h:
                    sub = _wcs_from_header_dict(h, img.shape[1], img.shape[0])
                    return wcs_to_full(sub, img.shape[1], img.shape[0], to_full)
        finally:
            _drop_link(work)
    return None


# ---------------------------------------------------------------- refit
def safe_world2pix(w: WCS, ra, dec, width: int, height: int, max_distortion: float = 0.05):
    """World -> full-res pixel, NaN where the projection cannot be trusted.

    A SIP polynomial is only valid near the stars it was fitted on; far outside it can fold distant sky
    back into the frame. A point is rejected when it lies more than the frame's half-diagonal + 10 deg from
    the center, or when its SIP position differs from the plain TAN position by more than
    `max_distortion` of the frame size."""
    ra = np.atleast_1d(np.asarray(ra, float))
    dec = np.atleast_1d(np.asarray(dec, float))
    c = w.pixel_to_world((width - 1) / 2, (height - 1) / 2)
    corner = w.pixel_to_world(0, 0)
    reach = min(85.0, float(c.separation(corner).deg) + 10.0)
    ra0, dec0 = math.radians(c.ra.deg), math.radians(c.dec.deg)
    cosang = (np.sin(np.radians(dec)) * math.sin(dec0)
              + np.cos(np.radians(dec)) * math.cos(dec0) * np.cos(np.radians(ra) - ra0))
    ok = cosang > math.cos(math.radians(reach))
    x = np.full(ra.shape, np.nan)
    y = np.full(ra.shape, np.nan)
    if not ok.any():
        return x, y
    lx, ly = w.wcs_world2pix(ra[ok], dec[ok], 0)
    if w.sip is not None:
        sx, sy = w.all_world2pix(ra[ok], dec[ok], 0, quiet=True)
        bad = ~(np.hypot(sx - lx, sy - ly) <= max_distortion * max(width, height))
        sx[bad] = np.nan
        sy[bad] = np.nan
    else:
        sx, sy = lx, ly
    x[ok], y[ok] = sx, sy
    return x, y


def _catalog_in_view(w: WCS, width: int, height: int, mag_max: float, epoch: float, pad: float = 0.0):
    cat = data.hipparcos()
    ra, dec = cat.at_epoch(epoch)
    idx = np.nonzero(cat.vmag <= mag_max)[0]
    if len(idx) == 0:
        return idx, np.zeros(0), np.zeros(0)
    x, y = safe_world2pix(w, ra[idx], dec[idx], width, height)
    ok = np.isfinite(x) & np.isfinite(y) & (x > -pad) & (y > -pad) & (x < width - 1 + pad) & (y < height - 1 + pad)
    return idx[ok], x[ok], y[ok]


def radial_factor(x, y, width: int, height: int, growth: float) -> np.ndarray:
    """1 at the center, 1 + growth at the corners (4th power of the radius): wide-angle fits are least
    certain in the corners, so matching and clipping tolerate more there."""
    rho = np.hypot(np.asarray(x) - (width - 1) / 2, np.asarray(y) - (height - 1) / 2) / (math.hypot(width, height) / 2)
    return 1.0 + growth * rho ** 4


def match(w: WCS, det: Detections, width: int, height: int, mag_max: float, radius: float, epoch: float,
          max_det: int | None = None, region: float | None = None, growth: float = 0.0, by_peak: bool = False):
    """Nearest-neighbour match of projected catalog stars to detections (one-to-one)."""
    idx, cx, cy = _catalog_in_view(w, width, height, mag_max, epoch)
    if region is not None and len(idx):
        r = np.hypot(cx - (width - 1) / 2, cy - (height - 1) / 2)
        keep = r <= region
        idx, cx, cy = idx[keep], cx[keep], cy[keep]
    order = det.order_by_peak() if by_peak else det.order()
    if max_det:
        order = order[:max_det]
    if len(idx) == 0 or len(order) == 0:
        return np.zeros(0, int), np.zeros(0, int), np.zeros(0)
    tree = cKDTree(np.c_[det.x[order], det.y[order]])
    rmax = radius * radial_factor(cx, cy, width, height, growth)
    d, j = tree.query(np.c_[cx, cy], distance_upper_bound=float(rmax.max()))
    ok = np.isfinite(d) & (d <= rmax)
    ci, dj, dd = np.nonzero(ok)[0], order[j[ok]], d[ok]
    # one-to-one: keep the closest catalog star per detection
    best: dict[int, int] = {}
    for n, (a, b) in enumerate(zip(ci, dj)):
        if b not in best or dd[n] < dd[best[b]]:
            best[b] = n
    keep = np.array(sorted(best.values()), dtype=int)
    return idx[ci[keep]], dj[keep], dd[keep]


def gnomonic(ra, dec, ra0: float, dec0: float):
    """Sky (deg) -> TAN-plane standard coordinates xi, eta (deg) about (ra0, dec0)."""
    a, d = np.radians(ra), np.radians(dec)
    a0, d0 = math.radians(ra0), math.radians(dec0)
    cosc = math.sin(d0) * np.sin(d) + math.cos(d0) * np.cos(d) * np.cos(a - a0)
    xi = np.cos(d) * np.sin(a - a0) / cosc
    eta = (math.cos(d0) * np.sin(d) - math.sin(d0) * np.cos(d) * np.cos(a - a0)) / cosc
    return np.degrees(xi), np.degrees(eta)


def fit_tan_sip(x, y, ra, dec, width: int, height: int, crval: tuple[float, float], order: int | None) -> WCS:
    """Linear least-squares TAN(-SIP) fit with CRPIX fixed at the frame center.

    xi, eta = full polynomial in (u, v) = pixel - center, up to `order` (1 = plain TAN). The linear part is
    the CD matrix, higher terms become SIP A/B (A = CD^-1 [xi_hi, eta_hi]). CRVAL is re-centred twice."""
    x, y, ra, dec = (np.asarray(t, float) for t in (x, y, ra, dec))
    order = max(1, order or 1)
    cx, cy = (width - 1) / 2, (height - 1) / 2
    u, v = x - cx, y - cy
    sc = max(width, height) / 2  # normalise for conditioning
    un, vn = u / sc, v / sc
    terms = [(p, q) for n in range(0, order + 1) for p in range(n, -1, -1) for q in [n - p]]
    M = np.stack([un ** p * vn ** q for p, q in terms], axis=1)
    ra0, dec0 = crval
    for _ in range(3):
        xi, eta = gnomonic(ra, dec, ra0, dec0)
        cxi, *_ = np.linalg.lstsq(M, xi, rcond=None)
        ceta, *_ = np.linalg.lstsq(M, eta, rcond=None)
        # move the tangent point to the sky position of the frame center (constant term)
        w = WCS(naxis=2)
        w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
        w.wcs.crval = [ra0, dec0]
        w.wcs.crpix = [1.0, 1.0]
        w.wcs.cd = np.eye(2)
        c = w.wcs_pix2world([[cxi[0], ceta[0]]], 0)[0]  # intermediate (deg) -> sky with identity CD
        # with identity CD, pixel (0-based) p maps to intermediate = p + 1 - crpix = p
        ra0, dec0 = float(c[0]), float(c[1])
        if abs(cxi[0]) < 1e-7 and abs(ceta[0]) < 1e-7:
            break
    lin = {t: k for k, t in enumerate(terms)}
    cd = np.array([[cxi[lin[(1, 0)]], cxi[lin[(0, 1)]]], [ceta[lin[(1, 0)]], ceta[lin[(0, 1)]]]]) / sc
    out = WCS(naxis=2)
    out.wcs.crval = [ra0, dec0]
    out.wcs.crpix = [cx + 1, cy + 1]
    out.wcs.cd = cd
    out.pixel_shape = (width, height)
    if order >= 2:
        from astropy.wcs import Sip

        A = np.zeros((order + 1, order + 1))
        B = np.zeros((order + 1, order + 1))
        cdinv = np.linalg.inv(cd)
        for (p, q), k in lin.items():
            if p + q < 2:
                continue
            hi = np.array([cxi[k], ceta[k]]) / sc ** (p + q)
            ab = cdinv @ hi
            A[p, q], B[p, q] = ab[0], ab[1]
        out.wcs.ctype = ["RA---TAN-SIP", "DEC--TAN-SIP"]
        out.sip = Sip(A, B, None, None, out.wcs.crpix)
    else:
        out.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    out.wcs.set()
    return out


def _fit(det: Detections, cat_idx: np.ndarray, det_idx: np.ndarray, epoch: float, sip: int | None,
         center: SkyCoord, width: int, height: int) -> WCS:
    cat = data.hipparcos()
    ra, dec = cat.at_epoch(epoch)
    return fit_tan_sip(det.x[det_idx], det.y[det_idx], ra[cat_idx], dec[cat_idx], width, height,
                       (float(center.ra.deg), float(center.dec.deg)), sip)


def _residuals(w: WCS, det: Detections, cat_idx, det_idx, epoch: float) -> np.ndarray:
    cat = data.hipparcos()
    ra, dec = cat.at_epoch(epoch)
    x, y = w.all_world2pix(ra[cat_idx], dec[cat_idx], 0, quiet=True)
    return np.hypot(x - det.x[det_idx], y - det.y[det_idx])


def refit(w0: WCS, det: Detections, width: int, height: int, epoch: float, log_: list[str], warm: float | None = None):
    """Grow the match from the solved center outwards and fit TAN-SIP over the whole frame.

    Each round re-matches with a radius set from the previous fit (about 2.5x its median residual),
    fits, clips 2.5x-median outliers and refits. SIP degree tops out at 4 (5 is unstable on 80+ deg fields).

    ``warm`` (coarse-to-fine): ``w0`` is already a full-frame TAN-SIP fit good to about this many px, so only the
    full-frame rounds run, with the match radius starting from it.
    """
    half = math.hypot(width, height) / 2
    scale = max(width, height) / 3000.0  # radii are tuned on a ~3000 px wide frame
    w = w0
    rounds = [  # (region fraction, mag limit, max detections, sip degree, corner growth)
        (1.01, 3.0, 80, None, 0.0),  # coarse: bright stars only, wide radius (rescues crude/offset solutions)
        (0.35, 6.0, 800, None, 0.0),
        (0.60, 6.5, 1500, 2, 0.0),
        (1.01, 7.0, 3000, 3, CORNER_GROWTH),
        (1.01, 7.0, 3000, 3, CORNER_GROWTH),
        (1.01, 7.5, 4000, 4, CORNER_GROWTH),
        (1.01, 7.5, 4000, 4, CORNER_GROWTH),
        (1.01, 7.5, 4000, 4, CORNER_GROWTH),
    ]
    radius = 0.04 * max(width, height)
    cap = radius
    if warm is not None:   # only the full-frame rounds: the start already holds the corners
        rounds = [r for r in rounds[1:] if r[0] > 1]
        cap = 5.0 * scale
        radius = float(min(cap, max(2.5 * warm, 0.8 * scale)))
    prev_med = np.inf
    ci = dj = np.zeros(0, int)
    for frac, mag, nmax, sip, growth in rounds:
        c2, d2, _ = match(w, det, width, height, mag, radius, epoch, nmax, frac * half, growth)
        need = 6 if sip is None else 8 * (sip + 1) * (sip + 2) // 2
        if len(c2) < need:
            log_.append(f"refit r={frac:.2f} m<{mag}: {len(c2)} matches, keep previous")
            continue
        center = w.pixel_to_world((width - 1) / 2, (height - 1) / 2)
        try:
            w_new = _fit(det, c2, d2, epoch, sip, center, width, height)
            res = _residuals(w_new, det, c2, d2, epoch)
            rf = radial_factor(det.x[d2], det.y[d2], width, height, growth)
            clip = res < max(2.5 * np.median(res / rf), 0.3 * scale) * rf
            if need <= clip.sum() < len(res):
                c2, d2 = c2[clip], d2[clip]
                w_new = _fit(det, c2, d2, epoch, sip, center, width, height)
                res = _residuals(w_new, det, c2, d2, epoch)
        except Exception as exc:
            log_.append(f"refit failed: {exc}")
            continue
        med_new = float(np.median(res)) if len(res) else np.inf
        if not np.all(np.isfinite(res)) or (len(ci) and med_new > 1.5 * prev_med + 0.2 * scale):
            log_.append(f"refit r={frac:.2f} sip={sip}: median {med_new:.2f}px, worse - keep previous")
            continue
        prev_med = med_new
        w, ci, dj = w_new, c2, d2
        med = float(np.median(res))
        log_.append(f"refit r={frac:.2f} m<{mag} sip={sip}: {len(ci)} matches, median {med:.2f}px")
        radius = float(min(cap, max(2.5 * med, 0.8 * scale)))
        if sip is None and frac > 1:  # after the coarse round, never search wider than the normal start
            cap = 5.0 * scale
            radius = min(radius, max(cap, 2.5 * med))
    if len(ci) == 0:
        return None, ci, dj, np.zeros(0)
    w, ci, dj = _grow_into_corners(w, det, ci, dj, width, height, epoch, scale, log_)
    res = _residuals(w, det, ci, dj, epoch)
    return w, ci, dj, res


def _rho(x, y, width: int, height: int) -> np.ndarray:
    return np.hypot(np.asarray(x) - (width - 1) / 2, np.asarray(y) - (height - 1) / 2) / (math.hypot(width, height) / 2)


def _sector_matches(w: WCS, det: Detections, width: int, height: int, epoch: float, rho_in: float, rho_out: float,
                    scale: float, sectors: int = 8):
    """Match bright stars in the ring rho_in..rho_out. Each angular sector first finds its own offset by voting
    over all catalog-detection pair offsets (the extrapolated model can be tens of px off there), then matches
    nearest neighbours around that offset."""
    half = math.hypot(width, height) / 2
    idx, cx, cy = _catalog_in_view(w, width, height, RING_MAG, epoch, pad=0.0)
    if len(idx) == 0:
        return np.zeros(0, int), np.zeros(0, int)
    rho = _rho(cx, cy, width, height)
    ang = np.arctan2(cy - (height - 1) / 2, cx - (width - 1) / 2)
    order = det.order_by_peak()[:RING_MAX_DET * 4]
    dx_, dy_ = det.x[order], det.y[order]
    tree = cKDTree(np.c_[dx_, dy_])
    vmax = RING_RADIUS * scale * 3
    bin_ = max(2.0, 1.5 * scale)
    out_c, out_d = [], []
    for k in range(sectors):
        a0, a1 = -math.pi + 2 * math.pi * k / sectors, -math.pi + 2 * math.pi * (k + 1) / sectors
        sel = (rho > rho_in) & (rho <= rho_out) & (ang >= a0) & (ang < a1)
        if sel.sum() < 3:
            continue
        pts = np.c_[cx[sel], cy[sel]]
        pairs = tree.query_ball_point(pts, vmax)
        offs = [(dx_[j] - p[0], dy_[j] - p[1]) for p, js in zip(pts, pairs) for j in js]
        if len(offs) < 3:
            continue
        offs = np.array(offs)
        nb = int(2 * vmax / bin_) + 1
        hist, xe, ye = np.histogram2d(offs[:, 0], offs[:, 1], bins=nb, range=[[-vmax, vmax], [-vmax, vmax]])
        hist = hist + np.roll(hist, 1, 0) + np.roll(hist, 1, 1) + np.roll(np.roll(hist, 1, 0), 1, 1)  # 2x2 smoothing
        i, j = np.unravel_index(int(np.argmax(hist)), hist.shape)
        if hist[i, j] < 3 or hist[i, j] < 0.3 * sel.sum():
            continue
        sx, sy = xe[i], ye[j]  # lower edges of the 2x2 window's upper-right bin ~ window center
        d, jj = tree.query(pts + [sx, sy], distance_upper_bound=2.5 * bin_)
        ok = np.isfinite(d)
        out_c.extend(idx[sel][ok])
        out_d.extend(order[jj[ok]])
    if not out_c:
        return np.zeros(0, int), np.zeros(0, int)
    c, d = np.array(out_c), np.array(out_d)
    _, first = np.unique(d, return_index=True)
    return c[first], d[first]


def _grow_into_corners(w: WCS, det: Detections, ci, dj, width: int, height: int, epoch: float, scale: float,
                       log_: list[str]):
    """Wide-angle frames: the tight full-frame rounds only match where the model is already good, so the
    corners (strongest distortion) stay empty and are extrapolated. Extend ring by ring with bright stars,
    each sector re-centred by offset voting, refit, then re-run tight rounds that now reach the corners."""
    for _ in range(8):
        rho_m = _rho(det.x[dj], det.y[dj], width, height)
        cov = float(np.percentile(rho_m, 99))
        if cov >= 0.97:
            break
        outer = min(1.01, cov + 0.10)
        cr, dr = _sector_matches(w, det, width, height, epoch, cov, outer, scale)
        new = ~np.isin(dr, dj)
        cr, dr = cr[new], dr[new]
        if len(cr) < 3:
            log_.append(f"corners: ring {cov:.2f}-{outer:.2f} has {len(cr)} bright matches, stop")
            break
        c2, d2 = np.r_[ci, cr], np.r_[dj, dr]
        center = w.pixel_to_world((width - 1) / 2, (height - 1) / 2)
        deg = 5 if len(c2) >= 200 else 4 if len(c2) >= 120 else 3
        w2 = _fit(det, c2, d2, epoch, deg, center, width, height)
        res = _residuals(w2, det, c2, d2, epoch)
        is_ring = np.r_[np.zeros(len(ci), bool), np.ones(len(cr), bool)]
        thr = np.where(is_ring, max(3.0 * np.median(res[is_ring]), 1.0 * scale),
                       max(3.0 * np.median(res[~is_ring]), 0.3 * scale))
        keep = res < thr
        if keep[is_ring].sum() < 3:
            log_.append(f"corners: ring {cov:.2f}-{outer:.2f} did not fit, stop")
            break
        c2, d2 = c2[keep], d2[keep]
        w = _fit(det, c2, d2, epoch, deg, center, width, height)
        ci, dj = c2, d2
        log_.append(f"corners: ring {cov:.2f}-{outer:.2f} +{int(keep[is_ring].sum())} bright stars (sip {deg})")
    # tight full-frame rounds with the corner-aware model
    for _ in range(3):
        res = _residuals(w, det, ci, dj, epoch)
        radius = max(2.5 * float(np.median(res)), 0.8 * scale)
        c2, d2, _ = match(w, det, width, height, 7.5, radius, epoch, 4000, None)
        if len(c2) < 120:
            break
        center = w.pixel_to_world((width - 1) / 2, (height - 1) / 2)
        deg = 5 if len(c2) >= 300 else 4
        w2 = _fit(det, c2, d2, epoch, deg, center, width, height)
        r2 = _residuals(w2, det, c2, d2, epoch)
        keep = r2 < max(2.5 * np.median(r2), 0.3 * scale)
        c2, d2 = c2[keep], d2[keep]
        w2 = _fit(det, c2, d2, epoch, deg, center, width, height)
        w, ci, dj = w2, c2, d2
    rho_m = _rho(det.x[dj], det.y[dj], width, height)
    log_.append(f"final: {len(ci)} matches, coverage rho98 {np.percentile(rho_m, 98):.2f}")
    return w, ci, dj


def limiting_mag(w: WCS, det: Detections, width: int, height: int, epoch: float, radius: float,
                 sky_xy: np.ndarray | None = None) -> float | None:
    """Faintest 0.25-mag bin in which at least half the catalog stars have a detection within `radius`,
    after removing the chance-coincidence rate of the detection density. Only catalog stars near matched
    stars count (foreground, trees and cloud are not sky)."""
    idx, cx, cy = _catalog_in_view(w, width, height, 11.0, epoch)
    if len(idx) < 20 or len(det) == 0:
        return None
    if sky_xy is not None and len(sky_xy) >= 10:
        near = cKDTree(sky_xy).query(np.c_[cx, cy])[0]
        spacing = math.sqrt(width * height / len(sky_xy))
        keep = near <= 1.5 * spacing
        idx, cx, cy = idx[keep], cx[keep], cy[keep]
    tree = cKDTree(np.c_[det.x, det.y])
    d, _ = tree.query(np.c_[cx, cy], distance_upper_bound=radius)
    hit = np.isfinite(d)
    p0 = min(0.9, len(det) / (width * height) * math.pi * radius ** 2)
    mags = data.hipparcos().vmag[idx]
    lim = None
    for m in np.arange(3.0, 11.0, 0.25):
        sel = (mags >= m) & (mags < m + 0.25)
        if sel.sum() < 8:
            continue
        f = (hit[sel].mean() - p0) / (1 - p0)
        if f >= 0.5:
            lim = float(m + 0.25)
        elif lim is not None and m > lim + 0.5:
            break
    return lim


FEW_STARS = 300  # below this many detections a failed small image is told to use a larger copy
NARROW_MAX_CAT = 12  # fewer Hipparcos stars (V <= 9) than this in view: the refit cannot verify the field
NARROW_MIN_MATCH = 3  # ... then at least this many stars to V 11 must be in view and sit on a detection
NARROW_BRIGHT_MIN = 50  # ... among the brightest max(50, 10 x catalog count) detections
NARROW_MAX_FALSE = 0.01  # ... and a wrong solution may pass by chance at most this often (binomial tail)


def narrow_field_check(w: WCS, det: Detections, width: int, height: int, epoch: float, psf_px: float,
                       log_: list[str], trail: list[dict] | None = None):
    """Check an ASTAP solution of a narrow field (telephoto, telescope) that Hipparcos is too sparse for.

    Hipparcos has ~3 stars per square degree to V 9, so a 1.5 x 1.5 deg frame holds a handful and the
    refit (which needs 6+ matches to V 7.5) rejects a correct solution (B-E4). ASTAP solved it against its
    own deep database; here the Hipparcos stars that are in view, to V 11, must land on detections within a
    tight radius. At least NARROW_MIN_MATCH such stars must be in view and matched, and the chance that a
    wrong solution matches that many (binomial tail over the catalog stars) must stay under NARROW_MAX_FALSE.
    Returns (catalog idx, detection idx, residuals) or None (field not narrow, or not checked)."""
    n9 = len(_catalog_in_view(w, width, height, 9.0, epoch)[0])
    if n9 >= NARROW_MAX_CAT:
        return None
    n11 = len(_catalog_in_view(w, width, height, 11.0, epoch)[0])
    if n11 < NARROW_MIN_MATCH:  # too few catalog stars to check anything: never accept on ASTAP's word alone
        log_.append(f"narrow field: {n11} Hipparcos stars to V11 in view, need {NARROW_MIN_MATCH} to check")
        return None
    radius = max(3.0 * psf_px, 5.0, 0.006 * max(width, height))
    # In a field this narrow the V <= 11 stars are among the brightest sources, so only the brightest
    # detections are offered: a dense list of faint detections would match anything by chance. Brightest
    # by flux, not the star-list image's clip-aware peak order: on a processed telephoto frame (B-E4 F9)
    # galaxy cores and noise peaks outrank the V 9-11 stars by peak (1 of 7 matched) but not by flux (7 of 7).
    n_bright = min(max(NARROW_BRIGHT_MIN, 10 * n11), len(det))
    p_star = 1.0 - math.exp(-n_bright * math.pi * radius ** 2 / (width * height))  # one catalog star hits by chance
    false_rate = float(binom.sf(NARROW_MIN_MATCH - 1, n11, p_star))  # P(>= need chance hits) for a wrong solution
    ci, dj, _ = match(w, det, width, height, 11.0, radius, epoch, max_det=n_bright)
    log_.append(f"narrow field: {n9} Hipparcos stars to V9, {len(ci)} of {n11} to V11 on one of the "
                f"{n_bright} brightest detections (radius {radius:.0f}px, false-accept {false_rate:.1e}, "
                f"need {NARROW_MIN_MATCH})")
    if trail is not None:
        trail.append({"kind": "narrow", "n9": n9, "n11": n11, "matched": len(ci), "n_bright": n_bright,
                      "radius_px": round(radius, 1), "false_rate": float(f"{false_rate:.2e}"),
                      "need": NARROW_MIN_MATCH, "max_false": NARROW_MAX_FALSE,
                      "accepted": len(ci) >= NARROW_MIN_MATCH and false_rate <= NARROW_MAX_FALSE})
    if len(ci) < NARROW_MIN_MATCH or false_rate > NARROW_MAX_FALSE:
        return None
    res = _residuals(w, det, ci, dj, epoch) if len(ci) else np.zeros(0)
    return ci, dj, res


CHANCE_MAX = 1e-5       # a full-frame fit must be less likely than this to be a chance match ...
CHANCE_MAGS = (4.5, 5.5, 6.5, 7.5, 9.0)  # ... on the catalogue stars to at least one of these magnitudes
CHANCE_PER_STAR = 3     # ... offered this many of the brightest detections per catalogue star, 50 or more


def chance_match(w: WCS, det: Detections, width: int, height: int, epoch: float, rms: float) -> float:
    """How likely a wrong plate would match the catalogue as well as ``w`` does (the smallest binomial tail over
    CHANCE_MAGS). A fit always finds partners for some stars when the photo holds thousands of detections; bright
    catalogue stars on the photo's bright sources, closer than the fit error, are what only the right plate has.

    Measured (2026-12-21, 14 photos): 53 random plates that ``refit`` accepted gave 2e-3 or more; right plates 1e-5.8
    (a telephoto frame with 6 stars) down to 1e-300."""
    radius, best = max(2.5 * rms, 3.0), 1.0
    for mag in CHANCE_MAGS:
        n = len(_catalog_in_view(w, width, height, mag, epoch)[0])
        if n == 0:
            continue
        k = min(max(50, CHANCE_PER_STAR * n), len(det))
        hits = len(match(w, det, width, height, mag, radius, epoch, max_det=k)[0])
        p = 1.0 - math.exp(-k * math.pi * radius ** 2 / (width * height))
        best = min(best, float(binom.sf(hits - 1, n, p)))
    return best


ZP_MIN_STARS = 3  # matched catalog stars needed for a flux-magnitude zero point
LIM_FAINT_PCT = 10  # the faint end of the detections: this percentile of their flux
LIM_BEYOND_MATCHED = 2.0  # a zero-point limit is kept within the faintest matched star and this much fainter


def zero_point(det: Detections | None, match_xy: np.ndarray, match_hip: np.ndarray) -> tuple[float, float] | None:
    """(median V + 2.5 log10 flux, faintest V) over the matched catalog stars, or None with fewer than
    ZP_MIN_STARS. ``match_xy`` must sit on detections of ``det``."""
    if det is None or len(det) == 0 or len(match_xy) < ZP_MIN_STARS:
        return None
    d, i = cKDTree(np.c_[det.x, det.y]).query(match_xy)
    cat = data.hipparcos()
    idx = cat.index_of()
    mags = np.array([cat.vmag[idx[int(h)]] if int(h) in idx else np.nan for h in match_hip], float)
    flux = det.flux[i]
    ok = (d <= 2.0) & np.isfinite(mags) & (flux > 0)
    if ok.sum() < ZP_MIN_STARS:
        return None
    return float(np.median(mags[ok] + 2.5 * np.log10(flux[ok]))), float(mags[ok].max())


def limiting_mag_from_zero_point(det: Detections | None, match_xy: np.ndarray,
                                 match_hip: np.ndarray) -> float | None:
    """Limiting magnitude when ``limiting_mag`` has too few catalog stars (narrow fields, B-E5): the matched
    stars' zero point applied to the faint end of the detections, kept between the faintest matched star
    and LIM_BEYOND_MATCHED fainter (8-bit clipping flattens bright stars' flux, which would push the zero
    point too deep)."""
    zp = zero_point(det, match_xy, match_hip)
    if zp is None:
        return None
    zp_val, v_max = zp
    f = det.flux[det.flux > 0]
    if len(f) == 0:
        return None
    lim = zp_val - 2.5 * math.log10(float(np.percentile(f, LIM_FAINT_PCT)))
    return float(min(max(lim, v_max), v_max + LIM_BEYOND_MATCHED))


# ---------------------------------------------------------------- solve modes
SOLVE_MODES = ("full", "fast", "coarse_fine")  # see solve_gray and docs/archive/plans/2026-12-15-coarse-fine.md
FAST_BIN = 2         # fast: the whole solve on a FAST_BIN x FAST_BIN binned work image
CF_BIN = 2           # coarse-to-fine: the coarse pass (detection, ASTAP, crude fit) on a CF_BIN x CF_BIN binned copy
CF_MIN_EDGE = 1500   # fast / coarse-to-fine only when the binned long edge keeps at least this many px
CF_MIN_COARSE = LADDER_MIN_STARS  # coarse-to-fine: fewer coarse detections than this -> full resolution
CF_MIN_MATCH = 20    # coarse-to-fine: a fit with fewer matched stars (narrow, sparse fields) -> full resolution
CF_ACCEPT = ("A", "B")  # coarse-to-fine: a fine fit of another grade (C: weak or wrong) -> full resolution
CF_CAT_MAG = 7.5     # coarse-to-fine: a full-resolution window at each Hipparcos star to this magnitude in view
#                      (the faintest the refit matches)
CF_BRIGHT = 200      # coarse-to-fine: ... and at the brightest coarse blobs
CF_DOWNSTREAM = "merged"  # sol.det for identify: "merged" (fine stars + other coarse blobs) or "full" (one
#                           full-resolution pass at the chosen scale)
CF_SCORE_SHARE = 0.75  # coarse-to-fine: scales scoring this share of the best on the coarse pass are refined
#                       (the full path's rule for the scales it refits)


def bin_image(a: np.ndarray, k: int) -> np.ndarray:
    """Mean of k x k blocks (PIL BOX to w // k x h // k, so ``full_w / width`` maps pixels back as for load_gray)."""
    h, w = a.shape
    return np.asarray(Image.fromarray(np.asarray(a, np.float32), mode="F").resize((w // k, h // k), Image.BOX),
                      dtype=np.float32)


def solve_coarse_fine(gray: np.ndarray, exif, reduce: int, epoch: float, attempts: list[str],
                      limits: Limits = NO_LIMITS) -> Solution | None:
    """Coarse-to-fine solve (plan 2026-12-15-coarse-fine): detect and solve (ASTAP) on a CF_BIN x CF_BIN binned
    copy and fit it crudely (``refit`` on the coarse stars, corners included); then measure the stars at the work
    image's own resolution in small windows only (``stars.refine``: the CF_BRIGHT brightest compact coarse blobs and
    every Hipparcos star to CF_CAT_MAG the crude fit puts in the frame) and run the normal verification
    (``_verify``) on those, starting from the best crude fit (``refit(warm=...)``: full-frame rounds only). The
    sources identify reads (``sol.det``) are those stars plus the other coarse blobs (CF_DOWNSTREAM).

    Returns None (the caller then runs the full-resolution path from the start, so a fallback frame gets exactly
    the full result) when the binned copy is too small, has too few stars or does not solve, no crude fit holds
    CF_MIN_MATCH stars, or the fine fit has fewer or is not grade A or B (CF_ACCEPT)."""
    t_start = time.time()
    full_w, full_h = exif.width, exif.height
    gh, gw = gray.shape
    if max(gh, gw) // CF_BIN < CF_MIN_EDGE:
        attempts.append(f"coarse-fine: work image under {CF_MIN_EDGE * CF_BIN} px, full resolution")
        return None
    small = bin_image(gray, CF_BIN)
    sh, sw = small.shape
    kx, ky = gw / sw, gh / sh          # work px per coarse px
    Rw, Rc = full_w / gw, full_w / sw  # full px per work / coarse px
    cell = max(32, gw // 75)
    coarse = {sm: detect_bg(small, 5.0, sm / CF_BIN, cell=max(cell, int(10 * sm)) // CF_BIN)
              for sm in SMOOTH_SCALES}
    det_c1 = coarse[SMOOTH_SCALES[0]][0]
    if max(len(c[0]) for c in coarse.values()) < CF_MIN_COARSE:
        attempts.append("coarse-fine: too few stars on the binned copy, full resolution")
        return None
    scale = pixel_scale_deg(exif, full_w, full_h)
    trail: list[dict] = []
    w0 = solve_with_astap(small, scale, full_w, full_h, attempts, det_c1, trail,
                          *(() if limits is NO_LIMITS else (limits,)))
    if w0 is None:
        attempts.append("coarse-fine: no plate solution on the binned copy, full resolution")
        return None
    half = math.hypot(full_w, full_h) / 2
    rad = max(5.0 * max(full_w, full_h) / 3000.0, 10.0)
    cscore = {sm: len(match(w0, c[0].scaled(Rc), full_w, full_h, 6.0, rad, epoch, 800, 0.35 * half)[0])
              for sm, c in coarse.items()}
    top = max(cscore.values())
    attempts.append("coarse-fine: coarse detect scale " + ", ".join(f"s{k}={v}" for k, v in cscore.items()))
    # a crude full-frame fit (corners included) on each agreeing scale's coarse stars; the best one is refined
    crude = None   # (key, scale, WCS, rms)
    for sm in [k for k, v in cscore.items() if v >= CF_SCORE_SHARE * top and v >= 6]:
        limits.check()
        wc, cci, _, cres = refit(w0, coarse[sm][0].scaled(Rc), full_w, full_h, epoch, [])
        crms = float(np.sqrt(np.mean(cres ** 2))) if len(cres) else float("nan")
        attempts.append(f"coarse-fine: s{sm} crude fit {len(cci)} stars, rms {crms:.2f} px")
        if wc is None or len(cci) < CF_MIN_MATCH:
            continue
        if crude is None or -crms > crude[0]:      # the full path's rule among fits of 20+ stars: lowest RMS
            crude = (-crms, sm, wc, crms)
    if crude is None:
        attempts.append(f"coarse-fine: no crude fit of {CF_MIN_MATCH}+ stars, full resolution")
        return None
    _, sm, wc, crms = crude
    dc, bgc = coarse[sm]

    def bg(a0, a1, b0, b1):   # the coarse background map at work pixels (nearest coarse pixel)
        yi = np.clip(((np.arange(a0, a1) + 0.5) / ky).astype(int), 0, sh - 1)
        xi = np.clip(((np.arange(b0, b1) + 0.5) / kx).astype(int), 0, sw - 1)
        return bgc[np.ix_(yi, xi)]

    def bg_at(yy, xx):
        return bgc[np.clip(((yy + 0.5) / ky).astype(int), 0, sh - 1), np.clip(((xx + 0.5) / kx).astype(int), 0, sw - 1)]

    # the coarse blobs in work px; flux and pixel count as the work image would sum them
    cw = Detections((dc.x + 0.5) * kx - 0.5, (dc.y + 0.5) * ky - 0.5, dc.flux * kx * ky, dc.peak,
                    dc.npix * kx * ky, dc.noise, dc.background)
    psf_w = fwhm_estimate(dc) * kx
    r = int(math.ceil(max(1.5 * psf_w, 5.0)))
    # windows at the brightest compact coarse blobs (bright stars, planets) and at every catalog star the refit
    # can use, placed by the crude fit
    bright = cw.order()[:CF_BRIGHT]
    bright = bright[cw.npix[bright] <= math.pi * r * r]
    _, px, py = _catalog_in_view(wc, full_w, full_h, CF_CAT_MAG, epoch)
    px, py = (px + 0.5) / Rw - 0.5, (py + 0.5) / Rw - 0.5
    fd = refine(gray, bg_at, np.r_[cw.x[bright], px], np.r_[cw.y[bright], py], r, sm, smoothed_noise(gray, bg, sm),
                noise=dc.noise, background=dc.background)
    attempts.append(f"coarse-fine: s{sm}: {len(bright)} bright blobs + {len(px)} catalog windows -> "
                    f"{len(fd)} full-resolution stars (of {len(dc)} coarse)")
    det = fd.scaled(Rw)
    sol = Solution(False, width=full_w, height=full_h, det=det, psf_px=fwhm_estimate(fd) * Rw, attempts=attempts,
                   reduce=reduce)
    sol.trail = trail
    sol = _verify(sol, [("astap", wc)], {sm: det}, {sm: sol.psf_px}, epoch, attempts, lambda default: default, crms, limits)
    if not sol.solved or sol.grade not in CF_ACCEPT or sol.matched < CF_MIN_MATCH:
        attempts.append(f"coarse-fine: fine fit grade {sol.grade}, {sol.matched} stars, full resolution")
        return None
    # what identify, the decision trail and stacking read: the full-resolution stars plus the other coarse blobs
    if CF_DOWNSTREAM == "full":
        sol.det = detect(gray, sigma=5.0, smooth=sm, cell=max(cell, int(10 * sm))).scaled(Rw)
    elif len(fd) and len(cw):
        far = cKDTree(np.c_[fd.x, fd.y]).query(np.c_[cw.x, cw.y])[0] > max(2.0 * psf_w, 3.0)
        extra = Detections(cw.x[far], cw.y[far], cw.flux[far], cw.peak[far], cw.npix[far], cw.noise,
                           cw.background).scaled(Rw)
        sol.det = Detections(np.r_[det.x, extra.x], np.r_[det.y, extra.y], np.r_[det.flux, extra.flux],
                             np.r_[det.peak, extra.peak], np.r_[det.npix, extra.npix], det.noise, det.background)
        sol.psf_px = fwhm_estimate(sol.det)   # over all the sources, as the full path measures it
    sol.lim_mag = limiting_mag(sol.wcs, sol.det, full_w, full_h, epoch, max(2.0, 2.5 * sol.rms_px), sol.match_xy)
    sol.lim_method = "catalog stars detected" if sol.lim_mag is not None else None
    if sol.lim_mag is None:
        sol.lim_mag = limiting_mag_from_zero_point(sol.det, sol.match_xy, sol.match_hip)
        sol.lim_method = "zero point of the matched stars" if sol.lim_mag is not None else None
    attempts.append(f"coarse-fine: done in {time.time() - t_start:.1f}s")
    return sol


# ---------------------------------------------------------------- main entry
DARK_PEAK = 4.0      # grey levels (of 255) above the background: no fainter source counts as seen
DARK_LEVEL = 20.0    # a photo whose brightest 0.1 % stay below this is dark: there a source must also rise ...
DARK_NOISE = 7.0     # ... this many times the pixel noise above the background. Pure noise (sigma up to 5, black level
#                      at 0 or above) then leaves 3 sources at most; docs/DETAILS.md has the measurements and the limit
MIN_SOURCES = 8      # fewer sources than this: not worth a solve


def pixel_noise(gray: np.ndarray, cell: int = 64) -> float:
    """Sigma of the pixel noise: from its upper side (a black frame is clipped at 0), against each cell's own median (sky
    glow does not count), the median of all cells (stars do not either)."""
    h, w = (n // cell * cell for n in gray.shape)
    if not h or not w:
        return 0.0
    b = gray[:h, :w].reshape(h // cell, cell, w // cell, cell)
    return float(np.median(np.percentile(b - np.median(b, axis=(1, 3), keepdims=True), 97.7, axis=(1, 3))) / 2)


def solve_gray(gray: np.ndarray, exif, reduce: int, epoch: float = 2026.0, mode: str = "full",
               fallback=None, *, time_limit_s: float | None = None, cancel=None,
               near: tuple[float, float] | None = None) -> Solution:
    """Solve the frame ``exif`` describes (``width``, ``height``, ``focal_mm``, ``focal35_mm``) from its grayscale
    pixels ``gray``, already downscaled by ``reduce`` (``reduce_for``); every coordinate is in full-size pixels.
    ``mode``: ``SOLVE_MODES`` (full resolution, fast, coarse-to-fine). ``fallback(gray, full_w, full_h, attempts,
    scale_deg)``, called when ASTAP finds nothing, returns more candidates: [(solver name, full-size WCS)].

    ``time_limit_s`` and ``cancel`` (a ``threading.Event``) end the solve early, a running ASTAP included; the answer
    is then unsolved with an ``error`` that starts with "stopped:". ``near``: (RA, Dec) in degrees where the camera
    points; the search starts there, and a wrong position costs time but no solution."""
    gh, gw = gray.shape
    if any(abs(n - full / reduce) > max(2, 0.01 * n) for n, full in ((gw, exif.width), (gh, exif.height))):
        raise ValueError(f"the pixels ({gw} x {gh}, reduced {reduce}x) are not the {exif.width} x {exif.height} photo "
                         "they are said to be: a rotated or cropped copy would put every label in the wrong place")
    limits = NO_LIMITS
    if time_limit_s is not None or cancel is not None or near is not None:
        limits = Limits(None if time_limit_s is None else time.monotonic() + time_limit_s, cancel, near)
    attempts: list[str] = []
    try:
        return _solve(gray, exif, reduce, epoch, mode, fallback, attempts, limits)
    except SolveStopped as exc:
        return Solution(False, width=exif.width, height=exif.height, attempts=attempts, reduce=reduce,
                        error=f"stopped: {exc}")


def _solve(gray, exif, reduce: int, epoch: float, mode: str, fallback, attempts: list[str], limits: Limits) -> Solution:
    full_w, full_h = exif.width, exif.height
    limits.check()
    if mode == "coarse_fine":
        sol = solve_coarse_fine(gray, exif, reduce, epoch, attempts, limits)
        if sol is not None:
            return sol
    elif mode == "fast":
        if max(gray.shape) // FAST_BIN >= CF_MIN_EDGE:
            gray = bin_image(gray, FAST_BIN)
            reduce *= FAST_BIN
            attempts.append(f"fast: detection and solve on a {FAST_BIN}x{FAST_BIN} binned copy")
        else:
            attempts.append(f"fast: image too small to bin (under {CF_MIN_EDGE * FAST_BIN} px), full resolution")
    R = full_w / gray.shape[1]
    cell = max(32, gray.shape[1] // 75)
    # Several smoothing scales: sharp stars need ~1 px, defocused discs need several px.
    dets = {}
    for sm in SMOOTH_SCALES:
        limits.check()
        dets[sm] = detect(gray, sigma=5.0, smooth=sm, cell=max(cell, int(10 * sm)))
    det_r = dets[SMOOTH_SCALES[0]]
    scale = pixel_scale_deg(exif, full_w, full_h)
    sol = Solution(False, width=full_w, height=full_h, det=det_r.scaled(R), psf_px=fwhm_estimate(det_r) * R,
                   attempts=attempts, reduce=reduce)
    n_found = max(len(d) for d in dets.values())
    top = float(np.percentile(gray, 99.9))
    rise = max(DARK_PEAK, DARK_NOISE * pixel_noise(gray)) if top < DARK_LEVEL else DARK_PEAK
    n_seen = max(int((d.peak - d.background >= rise).sum()) for d in dets.values())
    if n_seen < MIN_SOURCES:     # sensor noise and JPEG blocks of a black frame are "sources" too
        if top < DARK_LEVEL:
            sol.error = f"too few stars: the photo is black or nearly black ({n_seen} sources stand out)"
        else:
            sol.error = small_image_hint(full_w, full_h) or f"too few stars ({n_seen} sources stand out)"
        return sol

    def failed(default: str) -> str:
        # "too few stars at this size" only when the stars really are few (B-E4: a 2382 px frame with
        # ~3000 detections failed for another reason and was told to use a larger copy)
        if n_found >= FEW_STARS:
            return default
        hint = small_image_hint(full_w, full_h)
        return hint or default

    candidates: list[tuple[str, WCS]] = []
    w0 = solve_with_astap(gray, scale, full_w, full_h, attempts, det_r, sol.trail,
                          *(() if limits is NO_LIMITS else (limits,)))
    if w0 is not None:
        candidates.append(("astap", w0))
    elif fallback is not None:
        limits.check()
        candidates += fallback(gray, full_w, full_h, attempts, scale)
    if not candidates:
        codes = {r.get("exit_code") for r in sol.trail if r.get("kind") == "astap"}
        if codes and codes <= set(ASTAP_BROKEN):     # every run failed for a reason that is not the photo's
            sol.error = "; ".join(f"{ASTAP_BROKEN[c]} (exit code {c})" for c in sorted(codes))
        elif not find_astap()[0]:
            sol.error = "no plate solution (ASTAP not installed)"
        else:
            sol.error = failed("no plate solution")
        return sol

    return _verify(sol, candidates, {sm: d.scaled(R) for sm, d in dets.items()},
                   {sm: fwhm_estimate(d) * R for sm, d in dets.items()}, epoch, attempts, failed, limits=limits)


def _verify(sol: Solution, candidates, dets: dict, psfs: dict, epoch: float, attempts: list[str], failed,
            warm: float | None = None, limits: Limits = NO_LIMITS) -> Solution:
    """Refit each competitive detection scale (``dets``: full-resolution detections per smoothing scale, ``psfs``
    their star widths in full-resolution px) from the solver's WCS and fill ``sol`` with the best fit, or with the
    narrow-field check, or an error."""
    full_w, full_h = sol.width, sol.height
    # Score each detection scale by its center agreement with the first solution, then fully
    # refit the competitive ones and keep the lowest RMS (defocused discs centroid better smoothed).
    half = math.hypot(full_w, full_h) / 2
    rad = max(5.0 * max(full_w, full_h) / 3000.0, 10.0)
    scores = {}
    for sm, d in dets.items():
        scores[sm] = max(len(match(wc, d, full_w, full_h, 6.0, rad, epoch, 800, 0.35 * half)[0]) for _, wc in candidates)
    attempts.append("detect scale " + ", ".join(f"s{k}={v}" for k, v in scores.items()))
    top = max(scores.values())
    best = None
    for sm in [k for k, v in scores.items() if v >= 0.75 * top and v >= 6]:
        det = dets[sm]
        for solver, wc in candidates:
            limits.check()
            sub_log: list[str] = []
            w, ci, dj, res = refit(wc, det, full_w, full_h, epoch, sub_log, warm)
            attempts.extend(f"[s{sm}] {m}" for m in sub_log)
            if w is None or len(ci) < 6:
                continue
            rms = float(np.sqrt(np.mean(res ** 2)))
            chance = chance_match(w, det, full_w, full_h, epoch, rms)
            if chance > CHANCE_MAX:
                attempts.append(f"[s{sm}] {len(ci)} matches, rms {rms:.1f}px: a wrong plate would match as well "
                                f"(chance {chance:.1g}), rejected")
                continue
            key = (len(ci) >= 20, -rms if len(ci) >= 20 else len(ci))
            if best is None or key > best[0]:
                best = (key, sm, solver, w, ci, dj, res, det)
    if best is not None:
        _, sm, solver, w, ci, dj, res, det = best
        attempts.append(f"chose detect scale s{sm}")
        sol.det, sol.psf_px, sol.det_smooth = det, psfs[sm], sm
        best = (solver, w, ci, dj, res)
    if best is None or len(best[2]) < 6:
        narrow = None
        if best is None:
            for solver, wc in candidates:
                narrow = narrow_field_check(wc, sol.det, full_w, full_h, epoch, sol.psf_px, attempts, sol.trail)
                if narrow is not None:
                    break
        if narrow is None:
            sol.error = failed("solution did not verify against catalog")
            return sol
        ci, dj, res = narrow
        sol.solved, sol.solver, sol.wcs = True, solver, wc
        sol.matched = len(ci)
        sol.rms_px = round(float(np.sqrt(np.mean(res ** 2))), 2) if len(res) else None
        sol.grade = "C"  # checked against only a few catalog stars
        sol.notes.append(f"narrow field: the plate solution was checked against only {len(ci)} catalog stars "
                         "(grade C)")
        sol.match_xy = np.c_[sol.det.x[dj], sol.det.y[dj]]
        sol.match_resid = res
        sol.match_hip = data.hipparcos().hip[ci]
        sol.lim_mag = limiting_mag_from_zero_point(sol.det, sol.match_xy, sol.match_hip)
        sol.lim_method = "zero point of the matched stars" if sol.lim_mag is not None else None
        return sol
    solver, w, ci, dj, res = best
    rms = float(np.sqrt(np.mean(res ** 2)))
    sol.solved, sol.solver, sol.wcs = True, solver, w
    sol.matched, sol.rms_px = len(ci), round(rms, 2)
    sol.grade = grade_for(len(ci), rms)
    sol.match_xy = np.c_[det.x[dj], det.y[dj]]
    sol.match_resid = res
    sol.match_hip = data.hipparcos().hip[ci]
    sol.lim_mag = limiting_mag(w, sol.det, full_w, full_h, epoch, max(2.0, 2.5 * rms), sol.match_xy)
    sol.lim_method = "catalog stars detected" if sol.lim_mag is not None else None
    if sol.lim_mag is None:  # too few catalog stars for the completeness estimate
        sol.lim_mag = limiting_mag_from_zero_point(sol.det, sol.match_xy, sol.match_hip)
        sol.lim_method = "zero point of the matched stars" if sol.lim_mag is not None else None
    return sol
