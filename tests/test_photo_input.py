"""Photo files as they come: any size without touching Pillow's own limit (#7), 16-bit, 32-bit and float gray (#16),
and a portrait RAW in one pixel space (#9). Small generated files only."""
from __future__ import annotations

import struct
import subprocess
import sys
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from astro_id import glow, imageio
from astro_id import moon as M
from astro_id import quality
from astro_id.core.image import eight_bit, open_image
from astro_id.core.solve import solve_gray
from test_moon import synth


# ------------------------------------------------------------ Pillow's limit (#7) ---

def test_importing_astro_id_leaves_pillows_limit_alone():
    code = ("from PIL import Image; before = Image.MAX_IMAGE_PIXELS\n"
            "import astro_id.imageio, astro_id.pipeline, astro_id.moon, astro_id.sources.local, astro_id.core.api\n"
            "assert before and Image.MAX_IMAGE_PIXELS == before, Image.MAX_IMAGE_PIXELS")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.fixture
def tiny_limit(monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)     # 60 x 40 is then far over it
    return 100


def _png(path, size=(60, 40)):
    Image.new("RGB", size, (9, 9, 9)).save(path)
    return path


def test_an_oversized_photo_opens_everywhere_and_the_limit_stays(tmp_path, tiny_limit):
    p = _png(tmp_path / "big.png")
    with pytest.raises(Image.DecompressionBombError):
        Image.open(p)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with open_image(p) as im:
            assert im.size == (60, 40)
        assert imageio.read_exif(p).width == 60
        assert imageio.load_gray(p).shape == (40, 60)
        assert imageio.load_rgb_preview(p, 30).size == (30, 20)
        assert quality._load_full(p).shape == (40, 60)
        assert M.load_rgb(p)[0].shape == (40, 60, 3)
    assert Image.MAX_IMAGE_PIXELS == tiny_limit


def test_the_limit_is_back_after_a_file_that_cannot_be_opened(tmp_path, tiny_limit):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not a picture")
    for p in (bad, tmp_path / "missing.png"):
        with pytest.raises(OSError):
            open_image(p)
        assert Image.MAX_IMAGE_PIXELS == tiny_limit


def test_the_limit_is_back_after_many_threads(tmp_path, tiny_limit):
    p = _png(tmp_path / "big.png")
    gate = threading.Barrier(8)

    def work(_):
        gate.wait()
        for _ in range(40):
            with open_image(p) as im:
                assert im.size == (60, 40)
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(work, range(8)))
    assert Image.MAX_IMAGE_PIXELS == tiny_limit


# ------------------------------------------------------------ deep gray files (#16) ---

def _sky(w=360, h=240):
    """A faint sky with stars on the 0-255 scale."""
    a = np.random.default_rng(3).normal(20, 1.0, (h, w))
    yy, xx = np.mgrid[0:h, 0:w]
    for n, (x, y) in enumerate((x, y) for x in range(40, w - 30, 60) for y in range(40, h - 30, 55)):
        a += (90 + 6 * n) * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / 8.0)
    return np.clip(a, 0, 255)


def _save(path, a, kind):
    if kind == "I;16":
        Image.fromarray(np.round(a * 257).astype("<u2")).save(path)
    elif kind == "I;16B":                      # a big-endian TIFF, as a Mac program writes it
        h, w = a.shape
        px = np.round(a * 257).astype(">u2").tobytes()
        tags = [(256, 4, w), (257, 4, h), (258, 3, 16), (259, 3, 1), (262, 3, 1), (273, 4, 8), (277, 3, 1),
                (278, 4, h), (279, 4, len(px))]
        ifd = struct.pack(">H", len(tags)) + b"".join(
            struct.pack(">HHI", t, k, 1) + (struct.pack(">HH", v, 0) if k == 3 else struct.pack(">I", v))
            for t, k, v in tags) + struct.pack(">I", 0)
        path.write_bytes(b"MM\x00*" + struct.pack(">I", 8 + len(px)) + px + ifd)
    elif kind == "I":
        Image.fromarray(np.round(a * 257).astype(np.int32)).save(path)
    elif kind == "I32":
        Image.fromarray(np.round(a / a.max() * 2_000_000_000).astype(np.int32)).save(path)
    elif kind == "F1":
        Image.fromarray((a / 255).astype(np.float32)).save(path)
    else:
        Image.fromarray((a * 257).astype(np.float32)).save(path)
    with Image.open(path) as im:
        assert im.mode == {"I32": "I", "F1": "F", "F16": "F"}.get(kind, kind)
    return path


KINDS = ["I;16", "I;16B", "I", "I32", "F1", "F16"]


@pytest.mark.parametrize("kind", KINDS)
def test_a_deep_gray_file_reads_like_its_8_bit_copy(tmp_path, kind):
    a = _sky()
    p, ref = _save(tmp_path / "deep.tif", a, kind), tmp_path / "ref.png"
    want = a / a.max() * 255 if kind == "I32" else a
    Image.fromarray(np.round(want).astype(np.uint8)).save(ref)
    near = dict(abs=1.0)
    assert np.abs(imageio.load_gray(p) - want).max() < 0.6
    assert np.abs(imageio.load_gray(p, 2) - imageio.load_gray(ref, 2)).max() < 2     # both round
    prev = np.asarray(imageio.load_rgb_preview(p, 360), dtype=float)
    assert prev.shape == (240, 360, 3) and np.abs(prev - want[..., None]).max() <= 1.0
    moon = M.load_rgb(p)[0]
    assert moon.shape == (240, 360, 3) and np.abs(moon - want[..., None]).max() <= 1.0
    assert np.abs(quality._load_full(p) - want).max() < 0.6
    q, qr = quality.frame_quality(p), quality.frame_quality(ref)
    assert q["detected"] == pytest.approx(qr["detected"], abs=2) and q["measured"] >= 10
    assert q["background"] == pytest.approx(qr["background"], **near)
    assert q["fwhm_px"] == pytest.approx(qr["fwhm_px"], rel=0.1)
    with open_image(p) as im:
        rgb = glow._core.rgb_pixels(im, 360, 3.0)
    assert np.abs(rgb - want[..., None]).max() < 0.6
    assert glow.measure(p, 360, 3.0) is not None


def test_an_8_bit_picture_is_not_touched_and_bad_floats_do_not_spread():
    im = Image.new("RGB", (4, 4), (1, 2, 3))
    assert eight_bit(im) is im
    a = np.full((4, 4), 0.5, dtype=np.float32)
    a[0, 0], a[1, 1] = np.nan, np.inf
    out = np.asarray(eight_bit(Image.fromarray(a)))
    assert out[0, 0] == 0 and out[1, 1] == 0 and out[2, 2] == pytest.approx(127.5)


def test_a_small_moon_is_drawn_as_bright_as_the_whole_picture_says(tmp_path):
    """The crop around a small Moon is scaled by the whole picture's range, not by the crop's own maximum."""
    a = synth(w=1500, h=1000, cx=400, cy=600, r=40.0, lit=90.0)[..., 0]
    a[20, 20:22] = 255.0                     # a light far outside the crop sets the range
    p = tmp_path / "moon.tif"
    Image.fromarray(np.round(a / 255 * 2_000_000_000).astype(np.int32)).save(p)
    res = M.analyse(p, north_angle=0.0)
    assert res.found and res.disc["r"] == pytest.approx(40, abs=2)
    res.annotations["items"] = []
    M.render(p, tmp_path / "out.jpg", res)
    with Image.open(tmp_path / "out.jpg") as im:
        k = im.size[0] / 300.0
        assert np.asarray(im.convert("L"))[int(150 * k), int(150 * k)] == pytest.approx(a[600, 400], abs=6)


# ------------------------------------------------------------ portrait RAW (#9) ---

W, H, STAR = 160, 96, (120, 24)      # stored size, a bright patch in the stored picture


def _dng(path, orientation=6):
    """A minimal uncompressed DNG: RGGB, one bright patch, turned by its Orientation tag."""
    px = np.full((H, W), 2000, dtype="<u2")
    px[STAR[1] - 10:STAR[1] + 10, STAR[0] - 10:STAR[0] + 10] = 40000
    data = px.tobytes()
    s = lambda *v: struct.pack(f"<{len(v)}H", *v)      # noqa: E731
    i = lambda *v: struct.pack(f"<{len(v)}I", *v)      # noqa: E731
    r = lambda *v: b"".join(struct.pack("<ii", round(x * 10000), 10000) for x in v)     # noqa: E731
    model = b"Test Cam\x00"
    tags = [(254, 4, i(0)), (256, 4, i(W)), (257, 4, i(H)), (258, 3, s(16)), (259, 3, s(1)), (262, 3, s(32803)),
            (271, 2, b"Test\x00"), (272, 2, model), (273, 4, None), (274, 3, s(orientation)), (277, 3, s(1)),
            (278, 4, i(H)), (279, 4, i(len(data))), (284, 3, s(1)), (33421, 3, s(2, 2)), (33422, 1, bytes([0, 1, 1, 2])),
            (50706, 1, bytes([1, 4, 0, 0])), (50707, 1, bytes([1, 1, 0, 0])), (50708, 2, model),
            (50714, 3, s(0)), (50717, 3, s(65535)), (50721, 10, r(1, 0, 0, 0, 1, 0, 0, 0, 1)),
            (50728, 5, r(1, 1, 1)), (50778, 3, s(21))]
    size = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 10: 8}
    extra_at = 8 + 2 + 12 * len(tags) + 4
    extra = b""
    fixed = []
    for t, k, v in tags:
        if v is not None and len(v) > 4:
            off, extra = extra_at + len(extra), extra + v + b"\x00" * (len(v) % 2)
            fixed.append((t, k, len(v) // size[k], i(off)))
        else:
            fixed.append((t, k, 1 if v is None else len(v) // size[k], v))
    start = extra_at + len(extra)
    body = b"".join(struct.pack("<HHI", t, k, n) + (i(start) if v is None else v.ljust(4, b"\x00"))
                    for t, k, n, v in fixed)
    path.write_bytes(b"II*\x00" + i(8) + s(len(tags)) + body + i(0) + extra + data)
    return path


class _FakeRaw:
    """rawpy as LibRaw behaves: sizes are the stored ones, postprocess turns by ``flip`` unless told not to."""
    sizes = SimpleNamespace(iwidth=W, iheight=H, flip=6, crop_width=0, crop_height=0)
    other = SimpleNamespace(focal_length=0.0)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def postprocess(self, half_size=False, output_bps=8, user_flip=None, **kw):
        top = 65535 if output_bps == 16 else 255
        a = np.full((H, W, 3), top // 30, dtype=np.uint16 if output_bps == 16 else np.uint8)
        a[STAR[1] - 10:STAR[1] + 10, STAR[0] - 10:STAR[0] + 10] = top * 6 // 10
        if half_size:
            a = a[::2, ::2]
        flip = self.sizes.flip if user_flip is None else user_flip
        return {0: a, 3: a[::-1, ::-1], 5: np.rot90(a), 6: np.rot90(a, -1)}[flip].copy()


@pytest.fixture(params=["dng", "fake"])
def portrait(request, tmp_path, monkeypatch):
    p = tmp_path / "p.dng"
    if request.param == "dng":
        return _dng(p)
    p.write_bytes(b"raw")
    monkeypatch.setitem(sys.modules, "rawpy", SimpleNamespace(imread=lambda path: _FakeRaw()))
    return p


def _peak(a):
    ys, xs = np.nonzero(a > (a.max() + np.median(a)) / 2)
    return xs.mean(), ys.mean()


def test_a_portrait_raw_has_one_pixel_space(portrait):
    ex = imageio.read_exif(portrait)
    assert (ex.width, ex.height, ex.orientation) == (W, H, 6)
    assert imageio.photo_orientation(portrait) == 6
    for reduce in (1, 2, 4):
        g = imageio.load_gray(portrait, reduce)
        assert g.shape == (H // reduce, W // reduce)
        assert np.multiply(_peak(g), reduce) == pytest.approx(STAR, abs=3)
    prev = np.asarray(imageio.load_rgb_preview(portrait)).mean(axis=2)
    assert prev.shape == (H // 2, W // 2) and np.multiply(_peak(prev), 2) == pytest.approx(STAR, abs=3)
    crop = imageio.load_gray(portrait, 1, crop=(80, 8, 64, 40))
    assert crop.shape == (40, 64) and _peak(crop) == pytest.approx((STAR[0] - 80, STAR[1] - 8), abs=3)


@pytest.mark.parametrize("libraw, focal", [(20.0, 20.0), (0.0, None)])
def test_focal_length_of_a_raw_that_pillow_cannot_open(tmp_path, monkeypatch, libraw, focal):
    p = tmp_path / "p.arw"
    p.write_bytes(b"raw")
    monkeypatch.setattr(_FakeRaw, "other", SimpleNamespace(focal_length=libraw))
    monkeypatch.setitem(sys.modules, "rawpy", SimpleNamespace(imread=lambda path: _FakeRaw()))
    assert imageio.read_exif(p).focal_mm == focal


def test_solve_gray_refuses_pixels_of_another_shape():
    ex = SimpleNamespace(width=W, height=H, focal_mm=None, focal35_mm=None)
    with pytest.raises(ValueError, match="rotated or cropped"):
        solve_gray(np.zeros((W, H), dtype=np.float32), ex, 1)
