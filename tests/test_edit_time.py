"""EXIF DateTime (306) is when the file was last changed, not when the photo was taken (#15): it is used, but never as
a confirmed time, and a folder's clock correction does not apply to it."""
from __future__ import annotations

import json
from datetime import datetime
from types import SimpleNamespace

import pytest
from PIL import Image

from astro_id import capture, photoinfo, pipeline, session
from astro_id import moon as M
from astro_id.facet.serve import _fit_frames
from astro_id.imageio import read_exif
from astro_id.steps import time_steps

WALL = "2024:06:23 23:30:00"


def shot(p, *, taken=False):
    ex = Image.Exif()
    ex[306] = WALL
    if taken:
        ex[0x8769] = {36867: WALL}
    Image.new("RGB", (32, 24)).save(p, exif=ex)
    return p


@pytest.fixture
def night(tmp_path):
    (tmp_path / "astro-id.json").write_text(json.dumps({"clock_offset": "+1h", "timezone": "UTC"}), encoding="utf-8")
    return tmp_path


def frame(p, offset=None):
    fr: dict = {}
    fc, exif, t = pipeline._frame_time(p, fr, offset, None, None, None, None, None)
    return fr, fc, exif, t


def test_read_exif_says_which_time_it_is(tmp_path):
    a, b = read_exif(shot(tmp_path / "a.jpg")), read_exif(shot(tmp_path / "b.jpg", taken=True))
    assert a.datetime_original == b.datetime_original == datetime(2024, 6, 23, 23, 30)
    assert a.edit_time and not b.edit_time


@pytest.mark.parametrize("offset", [None, "+2h"])
def test_no_clock_correction_makes_it_confirmed(night, offset):
    fr, fc, exif, t = frame(shot(night / "edited.jpg"), offset)
    assert t.replace(tzinfo=None) == datetime(2024, 6, 23, 23, 30)
    assert fr["time_source"] == "exif" and fr["time_rule"] == "exif" and fr["clock"]["note"] == "edit_time"
    assert any("last changed" in w for w in fr["warnings"])
    cap = capture.finish(fr)
    assert cap["confirmed"] is False and cap["correction_s"] == 0
    assert "last changed" in json.dumps(time_steps(fc, exif, t))
    fr, _, _, t = frame(shot(night / "taken.jpg", taken=True), offset)      # a capture time is corrected as before
    assert t.hour == (0 if offset is None else 1) and capture.finish(fr)["confirmed"] is True


def test_the_photos_own_clock_offset_is_the_users_word(night):
    p = shot(night / "edited.jpg")
    photoinfo.photo_file(p).write_text('clock_offset = "-5m"\n', encoding="utf-8")
    fr, _, _, t = frame(p, "+2h")
    assert (t.hour, t.minute) == (23, 25) and capture.finish(fr)["confirmed"] is True


def test_the_session_preview_says_the_same(night):
    out = session.preview_one(str(shot(night / "edited.jpg")), session.SessionOptions())
    assert out["error"] is None and out["time_source"] == "exif" and out["offset"] is None
    assert out["true_time"].startswith("2024-06-23T23:30") and any("last changed" in w for w in out["warnings"])


def test_the_moon_command_holds_it_too(night):
    args = SimpleNamespace(site=None, time=None, timezone=None)
    t, _, confirmed = M._frame_time(shot(night / "edited.jpg"), args)
    assert confirmed is False and t.hour == 23
    t, _, confirmed = M._frame_time(shot(night / "taken.jpg", taken=True), args)
    assert confirmed is True and t.hour == 0


def test_auto_clock_fits_leave_it_out(night):
    def solved(name, taken):
        fr = frame(shot(night / name, taken=taken))[0]
        return {**fr, "solved": True, "solver": "astap", "best_fit_delta_min": 7.0}
    results = {"a": solved("a.jpg", False), "b": solved("b.jpg", True)}
    assert list(_fit_frames(results, None)[0]) == ["b"]
    assert session._one_camera(list(results.values())) == [results["b"]]
