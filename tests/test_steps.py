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
    assert all(set(s) == {"text", "stage", "data", "level"} and s["stage"] in S.STAGES and s["level"] in S.LEVELS
               for s in steps)
    # stages come in the engine's order
    rank = {st: i for i, st in enumerate(("detect", "solve", "time", "site", "correct", "limit"))}
    assert [rank[s] for s in stages] == sorted(rank[s] for s in stages)
    by = {s["text"]: s for s in steps}
    tried = next(s for s in steps if s["text"].startswith("Tried 1 field size ("))
    assert tried["data"]["attempts"][0][:3] == ["ladder", 30.0, "w08"]
    solved = next(s for s in steps if "the stars matched in" in s["text"])
    assert solved["data"]["fov"] == 1.5 and solved["data"]["database"] == "d50"
    assert any(s["text"].startswith("Accepted the match, grade B (trustworthy") for s in steps)
    time_s = next(s for s in steps if s["stage"] == "time")
    assert time_s["data"]["zone_source"] == "from the camera's EXIF offset" and time_s["data"]["exif_raw"]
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
    assert "the time was set by you" in fix["text"]


def test_an_unsolved_frame_ends_with_the_reason_and_many_attempts_are_capped():
    sol, _ = _frame()
    sol.trail += [{"kind": "astap", "label": "ladder", "fov": float(f), "database": "d50", "elapsed_s": 0.5,
                   "result": "no solution"} for f in range(1, 31)]
    steps = S.build(sol, _exif(T_REAL), _fc(), None, None, 65, "no plate solution")
    assert steps[-1] == {"text": "Not solved: no plate solution", "stage": "solve",
                         "data": {"error": "no plate solution"}, "level": "problem"}
    tried = steps[1]
    assert tried["level"] == "problem" and "no match at any of them" in tried["text"]
    assert len(tried["data"]["attempts"]) == S.MAX_ATTEMPTS and tried["data"]["more"] == 30 - S.MAX_ATTEMPTS
    assert len(json.dumps(steps)) < 4096


def test_site_and_missing_time_steps():
    on = S.site_step(_fc(site=Site(32.71, -117.0)))
    assert on["data"]["site_set"] and on["data"]["lat"] == 32.71
    no_time = S.time_steps(_fc(), ExifInfo(None, None, None, 10, 10, None), None)
    assert no_time[0]["stage"] == "time" and "No photo time" in no_time[0]["text"]   # 0.12.8: was limit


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


# ---------------------------------------------------------------- tiers (0.12.8)
# owner 2026-12-17: "the debug should be tiered, easy to read, more detail, then fine details"

def _old_no_time_cal():
    """A 0.9.0-style saved calibration: a narrow field with two discs, no photo time, a folder offset (+0m)."""
    attempts = [["stars/fov%g" % f, f, "d50", 0.5, "no solution"] for f in (60, 42, 30, 21, 15, 10.5, 7.4)]
    return {
        "solver": "astap", "solve_source": "jpg", "grade": "C", "stars": 3, "rms_px": 8.31, "fov_deg": [1, 0.7],
        "center_ra_deg": 74.975, "center_dec_deg": 22.162, "time_source": "config", "time_tolerance_min": 15,
        "steps": [
            {"text": "Found 4674 sources (star size about 13.9 px); brightest is a disc-like source at (3126, 2991)",
             "stage": "detect", "data": {"sources": 4674, "psf_px": 13.9, "focal_mm": None, "disc_like": True}},
            {"text": "Tried 7 field sizes (60, 42 ... deg; 0 = blind) on D50: no solution", "stage": "solve",
             "data": {"radius_deg": 180, "attempts": attempts, "more": 0}},
            {"text": "Tried a 0 deg field on D50 (center-auto): ASTAP solved it in 6.5 s", "stage": "solve",
             "data": {"label": "center-auto", "fov": 0, "result": "solved"}},
            {"text": "Accepted: grade C, checked by the narrow-field rule", "stage": "solve",
             "data": {"solver": "astap", "grade": "C", "stars": 3, "rms_px": 8.31, "fov_deg": [1.01, 0.68],
                      "narrow": {"matched": 3, "n11": 3, "false_rate": 0.00000192, "accepted": True}}},
            {"text": "No photo time in EXIF: Sun, Moon and planets use the current clock and are capped at candidate",
             "stage": "limit", "data": {"time_source": "config"}},
            {"text": "No site: ...", "stage": "site", "data": {"site_set": False}},
            {"text": "Named 0 of 0 objects at 65+; faintest stars about V 11.5", "stage": "limit",
             "data": {"named": 0, "objects": 0, "min_confidence": 65, "lim_mag": 11.53}}],
        "warnings": ["no EXIF DateTimeOriginal: Sun, Moon and planets were computed for the current clock time",
                     "no site (position): Sun, Moon and planets are computed from the geocentre",
                     "narrow field: the plate solution was checked against only 3 catalog stars (grade C)",
                     "something no step says"]}


def test_an_old_sidecar_with_config_and_no_time_reads_as_the_clock_and_says_solve_again():
    cal = _old_no_time_cal()
    assert S.time_source_of(cal) == "clock"
    t1 = S.explain(cal, "0.12.8")
    assert t1["verdict"] == "solved_nothing_named" and t1["cause_code"] == "no_time"
    assert "no capture time" in t1["cause"] and "Solve this photo again" in t1["next_step"]
    assert t1["solve_trust"] == "weak_but_checked" and "1 in 520,000" in t1["solve_check"]
    # made by this version: the real next step, not "solve again"
    t2 = S.explain(cal | {"made_by": "0.12.8"}, "0.12.8")
    assert t2["next_step"] == S.SET_TIME   # old notes: where the bodies were is unknown, so the time may matter
    assert "this photo's real time" not in t2["next_step"]


def _clock_named(bodies, fov=(20.0, 13.0)):
    """A solved photo with no capture time that names things (like folder photo 07), with these bodies."""
    return {"solved": True, "grade": "C", "stars": 15, "rms_px": 2.88, "time_source": "clock", "fov_deg": list(fov),
            "assumed_time": "2026-12-18T05:00:00+00:00", "made_by": "0.12.15",
            "steps": [{"stage": "limit", "text": "Named 9", "data": {"named": 9, "objects": 12, "min_confidence": 65,
                                                                  "bodies_considered": bodies}}]}


def test_no_time_next_step_only_asks_for_the_time_when_the_photo_shows_a_body():
    """0.12.15 owner (photo 07): no "If it shows the Moon or a planet, set this photo's real time" when the photo shows
    none; the time is set per folder and one photo is solved again from the viewer. With no photo time the bodies sit
    where the current clock puts them, so only a named body, or one in the field at confidence 50+, counts."""
    seven = {"Sun": "in the field, confidence 17: below 65, not named",
             "Mercury": "in the field, confidence 15: below 65, not named",
             "Venus": "not in the field at the assumed time (40 deg away)"}
    t1 = S.explain(_clock_named(seven))
    assert t1["cause_code"] == "no_time" and t1["next_step"] == "Nothing to do for the time."
    assert "shows no Sun, Moon or planet" in t1["cause"] and "real time" not in t1["next_step"]
    assert "weak but checked" in t1["solve_check"] and "15 stars matched, fit error 2.88 px" in t1["solve_check"]
    jup = seven | {"Jupiter": "named, confidence 72"}
    t2 = S.explain(_clock_named(jup))
    assert t2["next_step"] == S.SET_TIME and "Set for this photo" in t2["next_step"]
    assert "Solve again" in t2["next_step"] and "Jupiter shows in the photo" in t2["cause"]
    assert S.bodies_shown(seven) == [] and S.bodies_shown(jup) == ["Jupiter"]
    assert S.bodies_shown({"Moon": "in the field, confidence 55: below 65, not named",
                           "Mars": "in the field but left out (below the horizon or not seen)"}) == ["Moon"]
    # nothing named and no body shown: nothing to do for the time either
    t3 = S.explain(_clock_named(seven) | {"steps": [{"stage": "limit", "text": "Named 0", "data": {
        "named": 0, "objects": 0, "min_confidence": 65, "bodies_considered": seven}}]})
    assert t3["cause_code"] == "no_time" and t3["next_step"].startswith("Nothing to do for the time")


def test_the_blob_has_three_tiers_plain_keys_and_no_repeats():
    blob = S.debug_info(_old_no_time_cal(), "0.12.8", "a.jpg")
    assert list(blob) == ["about", "version", "photo", "what_happened", "steps", "fine_details"]
    assert "what_happened" in blob["about"] and blob["about"].count(". ") <= 3
    w = blob["what_happened"]
    assert {"verdict", "summary", "cause", "next_step", "solve_check"} <= set(w)
    assert all(set(s) == {"stage", "level", "text"} and s["level"] in S.LEVELS for s in blob["steps"])
    no_time = next(s for s in blob["steps"] if s["text"].startswith("No photo time"))
    assert no_time["stage"] == "time" and no_time["level"] == "problem"
    ladder = next(s for s in blob["steps"] if s["text"].startswith("Tried 7"))
    assert ladder["level"] == "note"    # failing sizes before a solve is normal searching
    fine = blob["fine_details"]
    assert fine["solve"]["stars_matched"] == 3 and fine["solve"]["fit_error_px"] == 8.31
    assert fine["solve"]["field_deg"] == [1.01, 0.68] and "fov_deg" not in json.dumps(fine)   # one rounding
    assert fine["time"]["time_source"] == "clock"
    assert fine["step_data"][-1]["faintest_star_mag"] == 11.53
    assert len(fine["step_data"][1]["attempts"]) == 7   # the full attempts list lives in tier 3
    text = json.dumps(blob)
    assert "null" not in text and '"more"' not in text and '"stars":' not in text and "rms_px" not in text
    assert fine["other_notes"] == ["something no step says"]   # warnings a step already says are dropped
    assert len(text.encode()) <= S.BLOB_MAX


def test_unsolved_and_failed_frames_get_a_cause_and_a_next_step():
    none = S.explain({"solved": False, "error": "no plate solution",
                      "steps": [{"stage": "detect", "text": "Found no star-like sources", "data": {"sources": 0}},
                                {"stage": "solve", "text": "Not solved: no plate solution",
                                 "data": {"error": "no plate solution"}}]})
    assert none["verdict"] == "not_solved" and none["cause_code"] == "no_stars" and none["solve_trust"] is None
    many = S.explain({"solved": False, "error": "no plate solution",
                      "steps": [{"stage": "detect", "text": "Found 900", "data": {"sources": 900}}]})
    assert many["cause_code"] == "no_match" and "RAW" in many["next_step"]
    boom = S.explain({"solved": False, "error": "OSError: cannot identify image file", "steps": []})
    assert boom["verdict"] == "failed" and "cannot identify" in boom["cause"]


def test_the_last_step_names_each_body_and_why():
    sol, _ = _frame()
    _trail(sol)
    t_photo = T_REAL + CLOCK_OFF
    ident = I.identify(sol, t_photo, 15.0, None, "exif")
    steps = S.build(sol, _exif(t_photo, t_photo.utcoffset()), _fc(), t_photo, ident, 65)
    bodies = steps[-1]["data"]["bodies_considered"]
    assert set(bodies) == {n for n, *_ in I.PLANETS}
    assert bodies["Jupiter"].startswith("named") and bodies["Sun"].startswith("not in the field at the assumed time")
    fr = {"solved": True, "grade": sol.grade, "stars": 30, "rms_px": 1.0, "time_source": "exif",
          "true_time": t_photo.isoformat(), "steps": steps}
    t1 = S.explain(fr)
    assert t1["verdict"] == "named" and t1["cause_code"] == "clock_corrected" and t1["solve_trust"] == "trustworthy"


def test_no_photo_time_is_stored_as_clock_while_identify_keeps_the_folder_source(tmp_path):
    """0.12.8: "config" meant both "a clock offset is set" and (with no EXIF time) "the current clock"; the frame
    now says "clock". FrameConfig.time_source stays "config"; since 0.12.12 (B-E6) identify gets "clock" too
    (tests/test_no_time_clock.py)."""
    from PIL import Image

    from astro_id import pipeline
    from astro_id.session import SessionOptions, preview_one

    p = tmp_path / "a.jpg"
    Image.new("L", (32, 32)).save(p, "JPEG")
    (tmp_path / "astro-id.json").write_text(json.dumps({"clock_offset": "+0m"}))
    fr = pipeline.empty_frame(p)
    fc, exif, t_true = pipeline._frame_time(p, fr, None, None, None, None, None, None)
    assert fr["time_source"] == "clock" and fc.time_source == "config" and t_true is None
    assert preview_one(str(p), SessionOptions())["time_source"] == "clock"


def test_review_crash_after_solve_old_notes_without_bodies_and_an_empty_field():
    """dev-notes-reviewer 2026-12-17: a solved frame that then raised is `failed`; old notes do not claim where the
    bodies were; an empty field is a note in the steps, not a problem."""
    crash = S.explain({"solved": True, "grade": "B", "error": "RuntimeError: boom", "steps": [], "objects": []})
    assert crash["verdict"] == "failed" and "boom" in crash["cause"]
    clock_ok = S.explain({"solved": True, "grade": "B", "error": "no EXIF DateTimeOriginal: ...", "steps": [],
                          "objects": [], "time_source": "clock"})
    assert clock_ok["verdict"] == "solved_nothing_named"
    old = S.explain(_old_no_time_cal() | {"made_by": "0.12.8"})
    assert "could not be checked from these older notes" in old["cause"] and "no Sun, Moon or planet" not in old["cause"]
    empty = {"solved": True, "grade": "A", "time_source": "config", "true_time": "2026-01-01T00:00:00+00:00",
             "steps": [{"stage": "limit", "text": "Named 0 of 0", "data": {"named": 0, "objects": 0}}]}
    blob = S.debug_info(empty, "0.12.8")
    assert blob["what_happened"]["cause_code"] == "empty_field" and blob["steps"][-1]["level"] == "note"
