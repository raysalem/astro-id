"""The per-frame decision trail (``steps``) and the folder clock suggestion (``folder_clock``), owner 2026-12-14.

Synthetic only: the planet-fit frame of test_planet_time (Jupiter, a photo clock 10 h late) and hand-made frame
results for the folder clock."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest

from astro_id import identify as I
from astro_id import steps as S
from astro_id.config import FrameConfig, Site
from astro_id.imageio import ExifInfo
from astro_id.session import folder_clock
from tests.test_planet_time import CLOCK_OFF, T_REAL, _frame


def _fc(site=None, time_source="exif", tz_set=False):
    return FrameConfig(timedelta(0), 15.0, None, site, time_source, None, timezone_set=tz_set)


def _exif(t_local: datetime, utc_offset=None):
    return ExifInfo(t_local.replace(tzinfo=None), 300.0, None, 1500, 1500, 2.0, utc_offset=utc_offset)


def _trail(sol):
    sol.trail += [
        {"kind": "astap", "label": "ladder", "fov": 30.0, "database": "w08", "radius_deg": 180, "downsample": None,
         "tolerance": None, "image": [1400, 1400], "elapsed_s": 0.8, "result": "no solution"},
        {"kind": "astap", "label": "ladder", "fov": 1.5, "database": "d50", "radius_deg": 180, "downsample": None,
         "tolerance": None, "image": [1400, 1400], "elapsed_s": 1.1, "result": "solved"}]
    sol.lim_method = "catalog stars detected"
    sol.lim_mag = 9.0


def test_steps_tell_the_story_in_order_with_the_numbers_behind_it():
    sol, (jx, jy) = _frame()
    _trail(sol)
    t_photo = T_REAL + CLOCK_OFF
    ident = I.identify(sol, t_photo, 15.0, None, "exif")
    steps = S.build(sol, _exif(t_photo, t_photo.utcoffset()), _fc(), t_photo, ident, 65)
    stages = [s["stage"] for s in steps]
    assert stages[0] == "detect" and stages[-1] == "limit" and len(steps) <= S.MAX_STEPS
    assert all(set(s) == {"text", "stage", "data"} and s["stage"] in S.STAGES for s in steps)
    # stages come in the engine's order
    rank = {st: i for i, st in enumerate(("detect", "solve", "time", "site", "correct", "limit"))}
    assert [rank[s] for s in stages] == sorted(rank[s] for s in stages)
    by = {s["text"]: s for s in steps}
    tried = next(s for s in steps if s["text"].startswith("Tried 1 field sizes"))
    assert tried["data"]["attempts"][0][:3] == ["ladder", 30.0, "w08"]
    solved = next(s for s in steps if "ASTAP solved it" in s["text"])
    assert solved["data"]["fov"] == 1.5 and solved["data"]["database"] == "d50"
    assert any(s["text"].startswith("Accepted: grade B") for s in steps)
    time_s = next(s for s in steps if s["stage"] == "time")
    assert time_s["data"]["zone_source"] == "from the EXIF offset" and time_s["data"]["exif_raw"]
    assert any(s["stage"] == "site" and s["data"]["site_set"] is False for s in steps)
    fix = next(s for s in steps if s["stage"] == "correct" and s["data"].get("body") == "Jupiter")
    assert fix["data"]["applied"] and fix["data"]["clear"] and fix["data"]["guard"] is None
    assert fix["data"]["src"] == [pytest.approx(jx, abs=0.1), pytest.approx(jy, abs=0.1)]
    assert fix["data"]["delta_min"] == pytest.approx(-600, abs=30)
    assert "clock about -10.0 h" in fix["text"] and "placed Jupiter on its disc" in fix["text"]
    assert steps[-1]["data"]["lim_method"] == "catalog stars detected"
    blob = json.dumps(steps)
    assert len(blob) < 4096 and "\\\\" not in blob and ":/" not in blob  # small, no paths
    assert by  # every text is unique enough to key on


def test_an_ambiguous_fit_names_the_guard_that_failed():
    sol, _ = _frame(rival=True)
    t_photo = T_REAL + CLOCK_OFF
    ident = I.identify(sol, t_photo, 15.0, None, "exif")
    assert ident.planet_fit.guard == "a rival source in the radius"
    fix = next(s for s in S.correct_steps(ident, t_photo, "exif") if s["data"].get("body") == "Jupiter")
    assert "ambiguous (a rival source in the radius), warning only" in fix["text"] and not fix["data"]["applied"]


def test_a_set_clock_is_named_as_the_reason_for_not_placing():
    sol, _ = _frame()
    t_photo = T_REAL + CLOCK_OFF
    ident = I.identify(sol, t_photo, 15.0, None, "config")
    fix = next(s for s in S.correct_steps(ident, t_photo, "config") if s["data"].get("body") == "Jupiter")
    assert "clock was set by the user" in fix["text"]


def test_an_unsolved_frame_ends_with_the_reason_and_many_attempts_are_capped():
    sol, _ = _frame()
    sol.trail += [{"kind": "astap", "label": "ladder", "fov": float(f), "database": "d50", "elapsed_s": 0.5,
                   "result": "no solution"} for f in range(1, 31)]
    steps = S.build(sol, _exif(T_REAL), _fc(), None, None, 65, "no plate solution")
    assert steps[-1] == {"text": "Not solved: no plate solution", "stage": "solve",
                         "data": {"error": "no plate solution"}}
    tried = steps[1]
    assert len(tried["data"]["attempts"]) == S.MAX_ATTEMPTS and tried["data"]["more"] == 30 - S.MAX_ATTEMPTS
    assert len(json.dumps(steps)) < 4096


def test_site_and_missing_time_steps():
    on = S.site_step(_fc(site=Site(32.71, -117.0)))
    assert on["data"]["site_set"] and on["data"]["lat"] == 32.71
    no_time = S.time_steps(_fc(), ExifInfo(None, None, None, 10, 10, None), None)
    assert no_time[0]["stage"] == "limit" and "No photo time" in no_time[0]["text"]


# ---------------------------------------------------------------- folder clock


def _fr(name, planet=None, moon=None, solver="astap", time_source="exif", clear=True, unc=20.0, body="Jupiter"):
    pf = None if planet is None else {"body": body, "delta_min": planet, "uncertainty_min": unc, "clear": clear}
    return {"file": f"/x/{name}", "solved": True, "solver": solver, "time_source": time_source,
            "planet_fit": pf, "best_fit_delta_min": moon}


def test_folder_clock_combines_planets_and_the_moon():
    res = [_fr("a.jpg", planet=-582), _fr("b.jpg", planet=-600), _fr("c.jpg", planet=-590),
           _fr("d.jpg", moon=-583.0), _fr("e.jpg", moon=-585.0)]
    fc = folder_clock(res)
    assert fc["delta_min"] == pytest.approx(-584, abs=3) and fc["n"] == 5 and fc["estimates"] == 5
    assert 0 < fc["uncertainty_min"] < 10 and fc["sources"] == {"Jupiter": 3, "Moon": 2}
    assert fc["text"].startswith("the photos' clock looks -9.7 h") and "from 5 photos: Jupiter in 3, Moon in 2" in fc["text"]
    assert fc["rejected"] == [] and fc["files"] == ["a.jpg", "b.jpg", "c.jpg", "d.jpg", "e.jpg"]


def test_one_bad_fit_does_not_drag_the_folder_value():
    good = [_fr(f"{i}.jpg", planet=-600 + d) for i, d in enumerate((-8, -3, 0, 4, 9))]
    base = folder_clock(good)["delta_min"]
    fc = folder_clock(good + [_fr("bad.jpg", planet=+420, unc=5.0)])  # confident and wrong
    assert fc["delta_min"] == pytest.approx(base, abs=0.5)
    assert fc["rejected"] == [{"file": "bad.jpg", "body": "Jupiter", "delta_min": 420.0}] and fc["n"] == 5


def test_folder_clock_skips_ambiguous_fits_copies_and_set_times():
    assert folder_clock([]) is None
    assert folder_clock([_fr("a.jpg", planet=-600, clear=False)]) is None
    assert folder_clock([_fr("a.jpg", moon=-30.0, solver="stack-copy")]) is None
    assert folder_clock([_fr("a.jpg", moon=-30.0, time_source="facet")]) is None
    one = folder_clock([_fr("a.jpg", moon=-30.0)])
    assert one["delta_min"] == -30.0 and one["n"] == 1 and "from 1 photo:" in one["text"]


def test_owner_2026_12_14_auto_suggests_the_folder_clock_from_a_planet():
    """0.8.0: Auto (2. Time) takes the folder clock when a bright planet pins it: 3 photos agree on about -9.7 h,
    a fourth confident wrong fit is rejected, and the suggestion is the offset used plus that delta."""
    from astro_id.facet.serve import time_fit

    def fr(name, d, u=60.0):
        return {"file": name, "solved": True, "solver": "astap", "time_source": "exif",
                "planet_fit": {"body": "Jupiter", "clear": True, "delta_min": d, "uncertainty_min": u}}
    res = {f"/n/{i}.jpg": fr(f"{i}.jpg", d) for i, d in enumerate((-580.0, -585.0, -575.0))}
    res["/n/bad.jpg"] = fr("bad.jpg", 240.0, 5.0)
    tf = time_fit(res, "+00m")
    assert tf["pinned_by"] == "Jupiter" and tf["frames"] == 3
    assert abs(tf["delta_min"] + 580) < 5 and tf["offset"] == "-9h40m"
    assert [r["file"] for r in tf["rejected"]] == ["bad.jpg"]
    assert "clock looks" in tf["text"]


def test_one_photo_is_unconfirmed_and_never_claims_a_tight_clock():
    one = folder_clock([_fr("a.jpg", moon=-30.0)])
    assert one["confident"] is False and one["uncertainty_min"] >= 5.0
    assert one["text"].endswith("(from 1 photo: Moon in 1, unconfirmed)")
    jup = folder_clock([_fr("a.jpg", planet=-600, unc=117.0)])
    assert jup["uncertainty_min"] >= 117.0 and not jup["confident"]
    two = folder_clock([_fr("a.jpg", moon=-30.0), _fr("b.jpg", moon=-31.0)])
    assert two["confident"] is True and "unconfirmed" not in two["text"] and two["uncertainty_min"] >= 5.0
