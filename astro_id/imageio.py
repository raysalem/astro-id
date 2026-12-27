"""Image loading, EXIF reading and RAW -> same-stem JPG mapping.

Every size and pixel here is the picture as stored: no EXIF or RAW rotation is applied (docs/DETAILS.md "Pixel space")."""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ExifTags

from .core.image import fit_width, gray_pixels, open_image, orientation_of, rgb_scaled

log = logging.getLogger("astro_id")

DIRECT_EXT = {".jpg", ".jpeg", ".tif", ".tiff", ".png"}
RAW_EXT = {".arw", ".cr2", ".cr3", ".nef", ".dng", ".orf", ".rw2", ".raf", ".pef", ".srw", ".nrw", ".3fr", ".iiq"}


def select_inputs(paths: list[Path]) -> list[Path]:
    """Pick one file per (folder, stem): a direct image beats its RAW twin.

    RAW files are kept only when no same-stem JPG/TIF/PNG exists next to them.
    """
    chosen: dict[tuple[str, str], Path] = {}
    for p in sorted(paths):
        ext = p.suffix.lower()
        if ext not in DIRECT_EXT and ext not in RAW_EXT:
            continue
        key = (str(p.parent).lower(), p.stem.lower())
        cur = chosen.get(key)
        if cur is None:
            chosen[key] = p
        elif cur.suffix.lower() in RAW_EXT and ext in DIRECT_EXT:
            chosen[key] = p
        elif cur.suffix.lower() in DIRECT_EXT and ext in DIRECT_EXT:
            # prefer jpg over tif/png for speed, deterministic otherwise
            if ext in (".jpg", ".jpeg") and cur.suffix.lower() not in (".jpg", ".jpeg"):
                chosen[key] = p
    return sorted(chosen.values(), key=lambda q: (str(q.parent).lower(), q.name.lower()))


def collect(target: Path) -> list[Path]:
    if target.is_dir():
        return select_inputs([p for p in target.iterdir() if p.is_file()])
    if target.suffix.lower() in RAW_EXT:
        for ext in (".JPG", ".jpg", ".JPEG", ".jpeg"):
            twin = target.with_suffix(ext)
            if twin.exists():
                return [twin]
    return [target]


@dataclass
class ExifInfo:
    datetime_original: datetime | None
    focal_mm: float | None
    focal35_mm: float | None
    width: int
    height: int
    exposure_s: float | None
    lens: str | None = None
    utc_offset: timedelta | None = None  # EXIF OffsetTimeOriginal (36881) or OffsetTime (36880)
    camera: str | None = None             # EXIF Make + Model as one name (camera_name), for the clock offset
    gps: list | None = None               # 0.13.0: the photo's own GPS, [lat, lon] or [lat, lon, elev_m] (exif_gps)
    orientation: int = 1                  # EXIF Orientation; width, height and every coordinate ignore it
    edit_time: bool = False               # datetime_original is only the file's last change (EXIF DateTime, tag 306)


def exif_gps(ex) -> list | None:
    """EXIF GPS IFD -> [lat, lon] or [lat, lon, elev_m]; None when absent, (0, 0) or unreadable. No N/S or E/W
    reference: None (the hemisphere is not guessed)."""
    import math

    try:
        g = ex.get_ifd(ExifTags.IFD.GPSInfo) if ex else {}
        if not g or 2 not in g or 4 not in g or not g.get(1) or not g.get(3):
            return None

        def deg(v, ref):
            d, m, s = (float(x) for x in v)
            out = d + m / 60 + s / 3600
            return -out if str(ref or "").strip("\x00 ").upper() in ("S", "W") else out
        lat, lon = deg(g[2], g.get(1)), deg(g[4], g.get(3))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            return None
        out = [round(lat, 6), round(lon, 6)]
        if 6 in g:
            alt = float(g[6])
            if math.isfinite(alt):
                out.append(round(-alt if g.get(5) in (1, b"\x01") else alt, 1))
        return out
    except Exception:
        return None


def camera_name(make, model) -> str | None:
    """One name for the camera body from EXIF Make (271) and Model (272): the model, led by the make's first word
    when the model does not already start with one of its words ("NIKON CORPORATION" + "NIKON D5500" -> "NIKON D5500",
    "Panasonic" + "DC-G9" -> "Panasonic DC-G9"). None when neither is recorded. A clock offset belongs to one camera
    clock (0.12.19), so photos are matched on this name."""
    def clean(v):
        if isinstance(v, bytes):
            v = v.decode("latin-1", "replace")
        return " ".join(str(v).replace("\x00", " ").split()) if v not in (None, "") else ""
    mk, md = clean(make), clean(model)
    if not md:
        return mk[:80] or None
    words = [w for w in mk.split(" ") if len(w) > 1]
    if words and not any(md.upper().startswith(w.upper()) for w in words):   # "EASTMAN KODAK" + "KODAK C183": kept
        md = f"{words[0]} {md}"
    return md[:80]


def _rational(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _exif_offset(sub) -> timedelta | None:
    """The camera clock's UTC offset, from OffsetTimeOriginal (36881) or OffsetTime (36880): "+03:00"."""
    for tag in (36881, 36880):
        v = sub.get(tag) if sub else None
        txt = str(v).strip("\x00 ") if v else ""
        if len(txt) >= 6 and txt[0] in "+-" and txt[3] == ":":
            try:
                h, m = int(txt[1:3]), int(txt[4:6])
            except ValueError:
                continue
            if h <= 14 and m < 60:
                return (1 if txt[0] == "+" else -1) * timedelta(hours=h, minutes=m)
    return None


def read_exif(path: Path) -> ExifInfo:
    if path.suffix.lower() in RAW_EXT:
        return _read_exif_raw(path)
    with open_image(path) as im:
        return exif_of(im)


def exif_of(im: Image.Image) -> ExifInfo:
    """:func:`read_exif` of an open picture (not RAW)."""
    w, h = im.size
    ex = im.getexif()
    sub = ex.get_ifd(ExifTags.IFD.Exif) if ex else {}
    taken = sub.get(36867) or sub.get(36868)
    dto = taken or ex.get(306)
    dt = None
    if dto:
        try:
            dt = datetime.strptime(str(dto).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
        except ValueError:
            dt = None
    lens = sub.get(42036)
    lens = str(lens).strip("\x00 ") or None if lens else None
    return ExifInfo(dt, _rational(sub.get(37386)), _rational(sub.get(41989)), w, h, _rational(sub.get(33434)), lens,
                    _exif_offset(sub), camera_name(ex.get(271), ex.get(272)) if ex else None, exif_gps(ex),
                    orientation_of(ex), dt is not None and not taken)


def _read_exif_raw(path: Path) -> ExifInfo:
    # Pillow can read the TIFF-based EXIF of most RAW formats.
    try:
        with open_image(path) as im:
            ex = im.getexif()
            sub = ex.get_ifd(ExifTags.IFD.Exif)
            dto = sub.get(36867)
            dt = datetime.strptime(str(dto), "%Y:%m:%d %H:%M:%S") if dto else None
            fl, f35, et = _rational(sub.get(37386)), _rational(sub.get(41989)), _rational(sub.get(33434))
            uo = _exif_offset(sub)
            cam = camera_name(ex.get(271), ex.get(272))
            gps = exif_gps(ex)
    except Exception:
        dt = fl = f35 = et = uo = cam = gps = None
    import rawpy

    with rawpy.imread(str(path)) as r:
        w, h = r.sizes.iwidth, r.sizes.iheight
        turn = _RAW_FLIP.get(r.sizes.flip, 1)
        if fl is None and r.other.focal_length > 0:          # Pillow opens no Sony ARW; without it the solver is blind
            fl = float(r.other.focal_length)
    return ExifInfo(dt, fl, f35, w, h, et, utc_offset=uo, camera=cam, gps=gps, orientation=turn)


_RAW_FLIP = {3: 3, 5: 8, 6: 6}   # LibRaw's flip -> EXIF Orientation


def photo_orientation(path: Path) -> int:
    """How a viewer turns the photo (EXIF Orientation; 1 = as stored, also when it cannot be read)."""
    try:
        if path.suffix.lower() in RAW_EXT:
            import rawpy

            with rawpy.imread(str(path)) as r:
                return _RAW_FLIP.get(r.sizes.flip, 1)
        with open_image(path) as im:
            return orientation_of(im.getexif())
    except Exception as exc:  # noqa: BLE001 - the picture is then shown as stored
        log.debug("%s: no orientation (%s)", path, exc)
        return 1


def raw_twin(jpg: Path) -> Path | None:
    """The same-stem RAW next to ``jpg`` (any case), or None."""
    if jpg.suffix.lower() in RAW_EXT:
        return None
    try:
        for q in jpg.parent.iterdir():
            if q.stem.lower() == jpg.stem.lower() and q.suffix.lower() in RAW_EXT:
                return q
    except OSError:
        pass
    return None


def raw_crop_for(raw: Path, width: int, height: int):
    """(left, top, w, h) of the part of the decoded RAW that is the (width x height) JPG frame, from the
    camera's crop (Sony A7R IV: 9568x6376 decoded area -> 9504x6336 JPG, centered: 32 px left, 20 px top), or None
    when the mapping is not certain (different sizes and no matching camera crop)."""
    try:
        import rawpy

        with rawpy.imread(str(raw)) as r:
            s = r.sizes
            if (s.iwidth, s.iheight) == (width, height):
                return (0, 0, width, height)
            if (s.crop_width, s.crop_height) == (width, height) and width <= s.iwidth and height <= s.iheight:
                # rawpy reports left margin 0, but the Sony JPG is the CENTERED crop of the decoded area
                # (measured on an A7R IV: 32 px left, 20 px top = (9568-9504)/2, (6376-6336)/2)
                return ((s.iwidth - width) // 2, (s.iheight - height) // 2, width, height)
    except Exception as exc:
        log.debug("raw crop lookup failed for %s: %s", raw, exc)
    return None


def choose_source(path: Path, exif, solve_source: str):
    """(pixel source file, crop) for solving ``path``: its RAW twin when ``solve_source`` asks for it and the
    RAW maps onto the JPG frame with certainty, else the file itself. Results stay in ``path``'s pixel space."""
    if solve_source == "jpg" or path.suffix.lower() in RAW_EXT:
        return path, None
    twin = raw_twin(path)
    if twin is None:
        if solve_source == "raw":
            log.info("%s: no RAW twin, solving the JPG", path.name)
        return path, None
    crop = raw_crop_for(twin, exif.width, exif.height)
    if crop is None:
        log.warning("%s: cannot map the RAW onto the JPG frame with certainty, solving the JPG", path.name)
        return path, None
    return twin, crop


def load_gray(path: Path, reduce: int = 1, crop: tuple[int, int, int, int] | None = None) -> np.ndarray:
    """Load as float32 grayscale; `reduce` is an integer downscale (JPEG uses DCT scaling).

    RAW: linear demosaic (gamma 1, no auto-bright, camera white balance), channel mean, so star peaks are
    not clipped; ``crop`` = (left, top, width, height) in full-resolution pixels."""
    if path.suffix.lower() in RAW_EXT:
        import rawpy

        half = reduce >= 2
        with rawpy.imread(str(path)) as raw:
            rgb = raw.postprocess(use_camera_wb=True, no_auto_bright=True, output_bps=16, half_size=half,
                                  gamma=(1, 1), user_flip=0)
        a = rgb.astype(np.float32).mean(axis=2) / 256.0
        if crop is not None:
            k = 2 if half else 1
            l, t, w, h = crop
            a = a[t // k:(t + h) // k, l // k:(l + w) // k]
        step = reduce // 2 if reduce >= 2 else reduce
        if step > 1:
            h, w = (a.shape[0] // step) * step, (a.shape[1] // step) * step
            a = a[:h, :w].reshape(h // step, step, w // step, step).mean(axis=(1, 3))
        return a
    with open_image(path) as im:
        return gray_pixels(im, reduce)


WHITE = 0.95     # of LibRaw's white level


def _raw_frame(s) -> tuple[int, int]:
    """(width, height) of the camera's JPEG by LibRaw's sizes, or all it decodes when the camera does not say."""
    if 0 < s.crop_width <= s.iwidth and 0 < s.crop_height <= s.iheight:
        return s.crop_width, s.crop_height
    return s.iwidth, s.iheight


def raw_size(path: Path) -> tuple[int, int]:
    """The size :func:`load_linear` gives this RAW file."""
    import rawpy

    with rawpy.imread(str(path)) as raw:
        return _raw_frame(raw.sizes)


def load_linear(path: Path, max_edge: int | None = None) -> tuple[np.ndarray, tuple[int, int], int]:
    """A RAW file as (uint16 RGB in linear light, (width, height) of the photo, how much smaller the pixels are): the
    frame of the camera's JPEG, averaged down until the long edge fits ``max_edge``. Raises for a file it cannot read,
    also one that is not completely written."""
    return _decode(path, max_edge, False)[:3]


def load_camera(path: Path, max_edge: int | None = None) -> tuple[np.ndarray, tuple[int, int], int, np.ndarray | None]:
    """As :func:`load_linear`, but in the camera's own colours, white balanced, and the 3 x 3 matrix that makes linear
    sRGB of them. Red and blue sit beside green (sensor layout, lens): they must be moved into place before the matrix
    mixes them. None for the matrix: LibRaw does not know this camera's, the pixels are sRGB already."""
    return _decode(path, max_edge, True)


_XYZ_OF_SRGB = np.array([[0.412453, 0.357580, 0.180423], [0.212671, 0.715160, 0.072169], [0.019334, 0.119193, 0.950227]])


def _srgb_matrix(raw) -> np.ndarray | None:
    """The matrix LibRaw itself would use (its order: the file's own, else its table)."""
    own = np.asarray(raw.color_matrix, float)[:3, :3]
    if own[0, 0] > 0.125:
        return own
    camera = np.asarray(raw.rgb_xyz_matrix, float)[:3] @ _XYZ_OF_SRGB
    white = camera.sum(axis=1, keepdims=True)
    if not (white > 1e-6).all() or abs(np.linalg.det(camera / white)) < 1e-6:
        return None
    return np.linalg.inv(camera / white)


def _decode(path: Path, max_edge: int | None, camera: bool) -> tuple[np.ndarray, tuple[int, int], int, np.ndarray | None]:
    import rawpy

    with rawpy.imread(str(path)) as raw:
        matrix = _srgb_matrix(raw) if camera else None
        s = raw.sizes
        w, h = _raw_frame(s)
        left, top = (s.iwidth - w) // 2, (s.iheight - h) // 2          # centred, see raw_crop_for
        rows = raw.raw_image_visible
        # LibRaw fills a cut file up with its last row and says nothing; rows that are all white are just white,
        # and a sensor can fill up a little below the level LibRaw calls white
        if np.array_equal(rows[-1], rows[-2]) and rows[-1].min() < WHITE * raw.white_level:
            raise ValueError("the end of the file is missing")
        reduce = max(1, math.ceil(max(w, h) / max_edge)) if max_edge else 1
        k = 1 if reduce % 2 or left % 2 or top % 2 else 2              # half size only where it hits the same pixels
        # adjust_maximum_thr=0: LibRaw else scales each photo by its own brightest pixel, up to a third more
        rgb = raw.postprocess(use_camera_wb=True, no_auto_bright=True, output_bps=16, gamma=(1, 1), user_flip=0,
                              half_size=k == 2, adjust_maximum_thr=0.0,
                              **({} if matrix is None else {"output_color": rawpy.ColorSpace.raw}))
    step, nh, nw = reduce // k, h // reduce, w // reduce
    rgb = rgb[top // k:, left // k:][:nh * step, :nw * step]
    if rgb.shape != (nh * step, nw * step, 3):
        raise ValueError(f"unexpected RAW pixels {rgb.shape} for a {w} x {h} photo")
    if step > 1:
        rgb = (rgb.reshape(nh, step, nw, step, 3).mean(axis=(1, 3), dtype=np.float32) + 0.5).astype(np.uint16)
    return rgb, (w, h), reduce, matrix


def load_rgb_preview(path: Path, width: int = 3000) -> Image.Image:
    if path.suffix.lower() in RAW_EXT:
        import rawpy

        with rawpy.imread(str(path)) as raw:
            rgb = raw.postprocess(use_camera_wb=True, half_size=True, user_flip=0)
        return fit_width(Image.fromarray(rgb), width)
    with open_image(path) as im:
        return rgb_scaled(im, width)
