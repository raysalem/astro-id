"""EXIF DateTime (306) is when the file was last changed, not when the photo was taken (#15): it is used, but never as
a confirmed time, and a folder's clock correction does not apply to it."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from PIL import Image

from astro_id import capture, photoinfo, pipeline, session, steps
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
    assert cap["confirmed"] is False and cap["correction_s"] is None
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


def test_it_is_never_shown_or_kept_as_the_cameras_time(night):
    p = shot(night / "edited.jpg")
    assert capture.finish(frame(p)[0])["camera_time"] is None
    assert session.preview_one(str(p), session.SessionOptions())["camera_time"] is None


def test_the_photo_list_says_so(night, monkeypatch, tmp_path_factory):
    from astro_id.sources.local import LocalSource

    monkeypatch.setenv("ASTRO_ID_DATA", str(tmp_path_factory.mktemp("data")))
    a, b = shot(night / "edited.jpg"), shot(night / "taken.jpg", taken=True)
    src = LocalSource()
    src.allow_root(str(night))
    rows = [src.photo(str(p)) for p in (a, b, a)]       # the third answer comes from the cache
    assert [r["edit_time"] for r in rows] == [True, False, True]


def solved(source="exif", note="edit_time", **over):
    return {"solved": True, "solver": "astap", "grade": "A", "stars": 99, "time_source": source, "clock": {"note": note},
            "true_time": "2026-08-12T23:00:00-07:00", "time_tolerance_min": 15, "warnings": [],
            "objects": [{"name": "Orion", "kind": "constellation", "confidence": 90}],
            "steps": [{"stage": "time", "text": "t", "data": {"time_source": source, "clock_note": note}}], **over}


@pytest.mark.parametrize("applied", [True, False])
def test_a_planet_that_fits_another_time_says_nothing_about_the_clock(applied):
    pf = {"body": "Jupiter", "delta_min": 2880.0, "uncertainty_min": 20, "clear": True, "outside": True, "applied": applied}
    said = steps.explain(solved(planet_fit=pf))
    assert said["cause_code"] == "edit_time" and "last changed" in said["cause"]
    text = json.dumps(said) + pipeline.planet_fit_warning("Jupiter", 2880.0, applied, edited=True)
    assert "clock" not in text and "offset" not in text


@pytest.mark.parametrize("edited", [True, False])
def test_the_moon_does_not_judge_it_either(edited):
    t = datetime.fromisoformat("2026-08-12T23:00:00-07:00")
    ident = SimpleNamespace(best_fit_time=t + timedelta(minutes=95), time_flag="best_fit_outside_tolerance", sky=None, objects=[])
    [s] = steps.correct_steps(ident, t, "exif", edited)
    assert ("photo time" in s["text"]) is not edited and ("last changed" in s["text"]) is edited
    assert (s["data"].get("time_flag") is None) is edited


def test_the_saved_notes_carry_the_mark():
    from astro_id.facet.sync import calibration

    assert calibration(solved(steps=[]))["edit_time"] is True and "edit_time" not in calibration(solved("sky"))
    assert capture.is_edit_time(calibration(solved(steps=[])))


def test_a_date_from_the_sky_or_the_user_is_a_real_time():
    for source in ("sky", "facet", "config"):
        fr = solved(source)
        assert not capture.is_edit_time(fr) and "2026-08-12" in capture.time_line(fr)
        assert steps.explain(fr)["cause_code"] != "edit_time"
    assert not capture.is_edit_time(solved(note=None, steps=[]))
    cal = solved()
    del cal["clock"]                                       # what is saved beside the photo has the steps only
    assert capture.is_edit_time(cal) and "2026" not in capture.time_line(cal)


@pytest.mark.parametrize("taken", [True, False])
def test_a_labeled_stack_copy_does_not_show_it_either(night, monkeypatch, taken):
    from astro_id import stack

    drawn = []
    p = shot(night / "copy.jpg", taken=taken)
    m = SimpleNamespace(inverse=lambda x, y: (x, y), apply=lambda x, y: (x, y), rms_px=1.0, pairs=40, offset_deg=0.1)
    from astropy.wcs import WCS
    w = WCS(naxis=2)
    w.wcs.ctype, w.wcs.crpix, w.wcs.crval, w.wcs.cdelt = ["RA---TAN", "DEC--TAN"], [16, 12], [80, 5], [-0.1, 0.1]
    sol = SimpleNamespace(wcs=w, width=32, height=24, solver="astap", grade="A")
    monkeypatch.setattr(stack, "map_objects", lambda *a: [])
    monkeypatch.setattr(pipeline, "_quality", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "draw_overlay", lambda path, out, width, objs, legend, **k: drawn.append(legend))
    rep = {"file": str(night / "a.jpg"), "grade": "A", "fov_deg": [3.2, 2.4]}
    fr, _ = pipeline.process_copy(p, rep, sol, SimpleNamespace(objects=[]), m, None, None, None, night / "out", True)
    assert fr["solved"], fr["error"]
    shown = json.dumps([drawn, fr["annotations"]["legend"]])
    assert ("2024-06" in shown) is taken, shown
    assert capture.is_edit_time({**fr, "clock": None}) is not taken


@pytest.mark.parametrize("taken", [True, False])
def test_the_planet_date_search_may_overrule_it(night, monkeypatch, taken):
    from astro_id import planetdate

    seen = []
    monkeypatch.setattr(planetdate, "run", lambda *a: seen.append(a[-1]))
    fr, fc, exif, t = frame(shot(night / "p.jpg", taken=taken))
    assert pipeline._date_fit(night / "p.jpg", None, None, None, fc, exif, t, fr) is None
    assert seen == [taken]
