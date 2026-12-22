"""0.12.19 (plan 2026-12-18-site-time). Owner 2026-12-18 on a folder of 6 cameras on 6 nights: "site info on side is
wrong, all photos show none" and "I don't trust the time offset: different dates and times, and same offset".
(A) a photo's own EXIF GPS is its site; the folder's site fills only photos without one. (B) a clock offset is for
one camera clock: the folder's ``clock_camera`` limits it to that camera; Auto fits only from the photos it applies
to and refuses a fit made in this PC's guessed zone. Tiny generated images in tmp folders only."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path

import pytest
from PIL import Image

from astro_id import config as cfgmod
from astro_id import pipeline
from astro_id.facet.serve import time_fit
from astro_id.facet.sync import facet_hints
from astro_id.imageio import camera_name, read_exif
from astro_id.steps import time_steps

from test_local_serve import _req, key, srv, tree  # noqa: F401  (fixtures)
from conftest import read_cfg


def _dms(v: float):
    v = abs(v)
    d = int(v)
    m = int((v - d) * 60)
    s = round(((v - d) * 60 - m) * 60, 2)
    return (Fraction(d), Fraction(m), Fraction(s).limit_denominator(100))


def photo(p: Path, *, make=None, model=None, when=None, gps=None, offset_time=None) -> Path:
    """A small JPEG with the EXIF the test names (camera, capture time, GPS [lat, lon, elev], OffsetTime)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    ex = Image.Exif()
    if make:
        ex[271] = make
    if model:
        ex[272] = model
    sub = {}
    if when:
        sub[36867] = when
    if offset_time:
        sub[36881] = offset_time
    if sub:
        ex[0x8769] = sub
    if gps:
        lat, lon, elev = gps
        ex[0x8825] = {0: b"\x02\x03\x00\x00", 1: "N" if lat >= 0 else "S", 2: _dms(lat), 3: "E" if lon >= 0 else "W",
                      4: _dms(lon), 5: 0, 6: Fraction(elev).limit_denominator(10)}
    Image.new("RGB", (64, 48), (10, 10, 30)).save(p, "JPEG", exif=ex.tobytes())
    return p


# --------------------------------------------------------------- camera name ---

def test_camera_name_one_name_for_make_and_model():
    assert camera_name("NIKON CORPORATION", "NIKON D5500") == "NIKON D5500"
    assert camera_name("Panasonic", "DC-G9") == "Panasonic DC-G9"
    assert camera_name("EASTMAN KODAK COMPANY", "KODAK EASYSHARE C183 Digital Camera") == "KODAK EASYSHARE C183 Digital Camera"
    assert camera_name("ZWO", "ZWO ASI533MC-Pro") == "ZWO ASI533MC-Pro"
    assert camera_name(None, "NX210") == "NX210"
    assert camera_name("SAMSUNG\x00", b"NX210\x00") == "SAMSUNG NX210"
    assert camera_name(None, None) is None
    assert cfgmod.same_camera("nikon  d5500", "NIKON D5500") and not cfgmod.same_camera(None, "NIKON D5500")


def test_read_exif_carries_the_camera(tmp_path):
    f = photo(tmp_path / "a.jpg", make="NIKON CORPORATION", model="NIKON D5500", when="2019:06:23 23:30:01")
    assert read_exif(f).camera == "NIKON D5500"
    assert read_exif(photo(tmp_path / "b.jpg")).camera is None


# ------------------------------------------------------------ (A) photo GPS ---

def test_a_photo_with_its_own_gps_uses_it_and_says_so(srv):
    """The owner's 03 (GPS, no folder site) solved with no site and the Location tab said none. Now its own GPS is its
    position in the photo list (gps_source "photo"), the hint the solve gets, with its elevation (no lookup); a photo
    without GPS keeps the folder's site."""
    url, app, (lib, *_rest) = srv
    g = photo(lib / "night" / "g.jpg", make="NIKON CORPORATION", model="NIKON D300", when="2012:04:11 21:53:52",
              gps=(47.621641, 6.896791, 365.0))
    n = photo(lib / "night" / "n.jpg", make="NIKON CORPORATION", model="NIKON D5500", when="2019:06:23 23:30:01")
    (lib / "night" / "astro-id.json").write_text(json.dumps({"site": {"lat": 32.7, "lon": -117.0}}), encoding="utf-8")
    rows = {r["filename"]: r for r in _req(url + "api/photos", {"path_prefix": str(lib / "night")})["photos"]}
    rg, rn = rows["g.jpg"], rows["n.jpg"]
    assert rg["gps_source"] == "photo" and rg["gps"] == pytest.approx([47.621641, 6.896791], abs=1e-5)
    assert rg["photo_gps"][2] == pytest.approx(365.0) and rg["camera"] == "NIKON D300"
    assert rn["gps_source"] == "folder-config" and rn["gps"] == [32.7, -117.0] and rn["camera"] == "NIKON D5500"
    h = facet_hints(src_row(app, g))
    assert h["site"].startswith("47.62") and h["site"].endswith(",365.0")
    assert facet_hints(src_row(app, n))["site"] == "32.700000,-117.000000"
    # a photo's GPS without an altitude: 0 m, never the online lookup (the position stays on this computer)
    assert facet_hints({"gps_latitude": 47.5, "gps_longitude": 6.8, "photo_gps": [47.5, 6.8]})["site"] == "47.500000,6.800000,0"
    assert facet_hints({"gps_latitude": 32.7, "gps_longitude": -117.0})["site"] == "32.700000,-117.000000"   # Facet rows: as before
    # the session resolves the photo's own site first ("photo"), with the zone it implies
    from astro_id.session import preview_one
    opts = app.session_opts({}, [key(g), key(n)])
    pg, pn = preview_one(app.local(key(g)), opts), preview_one(app.local(key(n)), opts)
    assert pg["site_source"] == "photo" and pg["timezone"] == "Europe/Paris" and pg["true_time"].endswith("+02:00")
    assert pn["site"]["lat"] == 32.7


def src_row(app, p: Path) -> dict:
    return app.client._row(p)


# -------------------------------------------------- (B) the per-camera offset ---

def _fc(tmp_path, cfg: dict):
    (tmp_path / "astro-id.json").write_text(json.dumps(cfg), encoding="utf-8")
    return cfgmod.resolve(tmp_path, None, None, None)


def test_the_folder_offset_applies_only_to_its_camera(tmp_path):
    fc = _fc(tmp_path, {"clock_offset": "-9h41m", "clock_camera": "NIKON D5500"})
    assert fc.clock_camera == "NIKON D5500" and fc.offset == timedelta(hours=-9, minutes=-41)
    same = pipeline._clock_for_camera(fc, "nikon d5500", True)
    assert same.offset == fc.offset and same.time_source == "config" and same.clock_note == "camera_match"
    other = pipeline._clock_for_camera(fc, "NIKON D300", True)
    assert other.offset == timedelta(0) and other.time_source == "exif" and other.clock_note == "other_camera"
    unknown = pipeline._clock_for_camera(fc, None, True)   # Fable: a wrong shift is silent, a held body is visible
    assert unknown.offset == timedelta(0) and unknown.clock_note == "camera_unknown"
    assert pipeline._clock_for_camera(fc, "NIKON D300", False) is fc            # no photo time: nothing to shift
    # review 2026-12-18: a zero offset shifts nothing, so a For camera choice alone never holds other cameras' bodies
    for zero in ("+00m", ""):
        z = _fc(tmp_path, {"clock_offset": zero, "clock_camera": "NIKON D5500"})
        assert pipeline._clock_for_camera(z, "NIKON D300", True) is z and z.time_source == "config"
    every = _fc(tmp_path, {"clock_offset": "+5m"})                              # no clock_camera: every photo, as before
    assert pipeline._clock_for_camera(every, "NIKON D300", True) is every


def test_frame_time_and_steps_say_whether_the_offset_applied(tmp_path):
    (tmp_path / "astro-id.json").write_text(json.dumps({"clock_offset": "-9h41m", "clock_camera": "NIKON D5500"}),
                                            encoding="utf-8")
    other = photo(tmp_path / "o.jpg", make="NIKON CORPORATION", model="NIKON D300", when="2012:04:11 21:53:52",
                  offset_time="+02:00")
    mine = photo(tmp_path / "m.jpg", make="NIKON CORPORATION", model="NIKON D5500", when="2019:06:23 23:30:01")
    fr = pipeline.empty_frame(other)
    fc, exif, t = pipeline._frame_time(other, fr, None, None, None, None, None, None)
    assert t.isoformat() == "2012-04-11T21:53:52+02:00" and fr["time_source"] == "exif"
    assert fr["clock"] == {"camera": "NIKON D300", "clock_camera": "NIKON D5500", "note": "other_camera"}
    assert any("is for NIKON D5500 and this photo is from NIKON D300" in w for w in fr["warnings"])
    assert not fr.get("zone_guess")                                     # its zone is in the file
    d = time_steps(fc, exif, t)[0]["data"]
    assert d["camera"] == "NIKON D300" and d["clock_note"] == "other_camera" and d["offset_applied"] == "+00m"
    fr2 = pipeline.empty_frame(mine)
    fc2, exif2, t2 = pipeline._frame_time(mine, fr2, None, None, None, None, None, None)
    assert fr2["time_source"] == "config" and fr2["clock"]["note"] == "camera_match"
    assert t2.replace(tzinfo=None) == datetime(2019, 6, 23, 13, 49, 1)
    assert fr2["zone_guess"] is True                                    # no zone in the file, none set, no site
    d2 = time_steps(fc2, exif2, t2)[0]["data"]
    assert d2["offset_applied"] == "-9h41m" and d2["clock_camera"] == "NIKON D5500"
    assert "(for NIKON D5500)" in time_steps(fc2, exif2, t2)[0]["text"]


def _fr(cam, delta, *, note=None, zone_guess=False, body="Jupiter", unc=20.0):
    fr = {"solved": True, "solver": "astap", "time_source": "config", "camera": cam, "file": f"/f/{cam}-{delta}.jpg",
          "planet_fit": {"clear": True, "delta_min": delta, "uncertainty_min": unc, "body": body}}
    if note:
        fr["clock"] = {"camera": cam, "clock_camera": "X", "note": note}
    if zone_guess:
        fr["zone_guess"] = True
    return fr


def test_auto_never_fits_one_camera_for_another():
    res = {"/f/a1.jpg": _fr("A", 30), "/f/a2.jpg": _fr("A", 32), "/f/b1.jpg": _fr("B", -581)}
    tf = time_fit(res, "+00m")
    assert tf["camera"] == "A" and tf["frames"] == 2 and tf["offset"] == "+31m"        # the camera with most fits
    tf = time_fit(res, "+00m", clock_camera="B")
    assert tf["camera"] == "B" and tf["frames"] == 1 and tf["offset"] == "-9h41m"
    # a frame the folder offset was not applied to is relative to no offset: never in the fit
    res2 = {"/f/a1.jpg": _fr("A", 30), "/f/b1.jpg": _fr("B", 5, note="other_camera")}
    tf = time_fit(res2, "-1h", clock_camera="A")
    assert tf["frames"] == 1 and tf["offset"] == "-30m"
    assert time_fit({"/f/b1.jpg": _fr("B", 5, note="other_camera")}, "-1h")["offset"] is None


def test_folder_clock_never_blends_cameras():
    """The CLI's "folder clock" and the run's ``folder_clock`` follow the same rule as Auto (review 2026-12-18)."""
    from astro_id.session import folder_clock
    fc = folder_clock([_fr("A", 30), _fr("A", 32), _fr("B", -581), _fr("C", 3, note="other_camera")])
    assert fc["n"] == 2 and fc["delta_min"] == pytest.approx(31, abs=0.5)
    assert folder_clock([_fr("B", 5, note="camera_unknown")]) is None
    assert folder_clock([_fr(None, 7)])["n"] == 1                       # frames with no camera name still fit


def test_auto_flags_a_fit_made_in_this_pcs_guessed_zone():
    """The owner's -9h41m: Jupiter on a photo with no zone (no site, none in the file) read in this PC's -07:00 zone."""
    tf = time_fit({"/f/01.jpg": _fr("NIKON D5500", -581, zone_guess=True, unc=116.8)}, "+00m")
    assert tf["zone_guess"] is True and tf["offset"] == "-9h41m"
    assert time_fit({"/f/01.jpg": _fr("NIKON D5500", 3)}, "+00m")["zone_guess"] is False


def test_save_config_keeps_and_clears_the_clock_camera(srv):
    url, app, (lib, *_rest) = srv
    a = photo(lib / "mix" / "a.jpg", make="NIKON CORPORATION", model="NIKON D5500", when="2019:06:23 23:30:01")
    _req(url + "api/photos", {"path_prefix": str(lib / "mix")})
    _req(url + "api/save-config", {"paths": [key(a)], "offset": "-5m", "clock_camera": "  NIKON  D5500 "})
    cfg = read_cfg(lib / "mix" / "astro-id.json")
    assert cfg["clock_camera"] == "NIKON D5500" and cfg["clock_offset"] == "-05m"
    assert app.folder_config(key(a))["clock_camera"] == "NIKON D5500"
    _req(url + "api/save-config", {"paths": [key(a)], "offset": "-5m"})            # not sent: kept
    assert read_cfg(lib / "mix" / "astro-id.json")["clock_camera"] == "NIKON D5500"
    _req(url + "api/save-config", {"paths": [key(a)], "offset": "-5m", "clock_camera": ""})   # all cameras: removed
    assert "clock_camera" not in read_cfg(lib / "mix" / "astro-id.json")
