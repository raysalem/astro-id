"""0.12.16, plan 2026-12-18-confidence-split. Owner 2026-12-18: "look at image 06, how is Aldebaran confidence 92,
something does not make sense"; "we are mixing two things: plating accuracy vs object identification by a human eye,
or sufficient pixels and/or light pollution". Rule: Solve check = how accurate the plate is; confidence = how visible
the object is in this photo. Plate accuracy (grade, fit error, clock) is never multiplied into an object's confidence.
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from astro_id import confidence as C
from astro_id import identify as I

from test_narrow_dso import T_PHOTO, _frame


def _ident(grade, time_source="exif"):
    sol, _ = _frame(galaxies=True)
    sol.grade = grade
    return {o.name: o for o in I.identify(sol, T_PHOTO, 15.0, None, time_source).objects}


def test_the_grade_is_not_in_any_object_confidence():
    """The same frame graded A, B or C: every object reads the same visibility; only the Solve check differs."""
    a, b, c = _ident("A"), _ident("B"), _ident("C")
    assert a and {n: o.confidence for n, o in a.items()} == {n: o.confidence for n, o in c.items()}
    assert {n: o.confidence for n, o in a.items()} == {n: o.confidence for n, o in b.items()}


def test_a_solve_without_a_grade_names_nothing():
    assert all(o.confidence == 0 for o in _ident(None).values())


def test_position_error_is_reported_beside_not_inside():
    objs = _ident("C")
    placed = [o for o in objs.values() if o.x is not None and o.kind != "asterism"]
    assert placed and all(o.position_err_px is not None and o.position_err_px >= 0 for o in placed)
    d = placed[0].as_dict()
    assert "position_err_px" in d and d["confidence"] == placed[0].confidence


def test_held_body_keeps_its_visibility_but_is_not_taggable():
    o = I.Obj("Jupiter", "planet", 100, 10.0, 10.0, level=I.TP.LEVEL_BODY, held="clock", position_err_px=3.04)
    d = o.as_dict()
    assert d["confidence"] == 100 and d["tier"] == "high"     # tier is visibility only
    assert d["held"] == "clock" and d["taggable"] is False and d["position_err_px"] == 3.0
    o.held = None
    assert o.as_dict()["taggable"] is True and "held" not in o.as_dict()


class _Det(SimpleNamespace):
    def __len__(self):
        return len(self.x)


def _sol(points, w=2000, h=1500, matched=None):
    pts = np.asarray(points, float).reshape(-1, 2)
    mx = pts if matched is None else np.asarray(matched, float).reshape(-1, 2)
    return SimpleNamespace(det=_Det(x=pts[:, 0], y=pts[:, 1]), match_xy=mx, width=w, height=h)


def test_any_detection_reach():
    s = _sol([(100, 100), (500, 500)])
    assert I._any_detection(s, 110, 100, 15)
    assert not I._any_detection(s, 300, 300, 15)


def test_predicted_only_never_reads_high():
    assert C.combine(C.detectability(1.0, 8.0), 1.0, detected=False) == C.PREDICTED_CAP < C.HIGH
    assert C.combine(C.detectability(1.0, 8.0), 1.0, detected=True) == 100


# ---------------------------------------------------------------- bodies (review attempt 1)
def _body_frame(disc: bool):
    """A 1 deg frame centred on Jupiter at the test time, with or without a disc-like detection on it."""
    from test_planet_date import T_REAL, _frame, _sky
    jup = _sky("jupiter barycenter")
    sol, _ = _frame(centre=jup, discs=[jup] if disc else [])
    return sol, T_REAL


def test_a_bright_planet_with_nothing_near_its_spot_reads_0():
    """The Paranal guard: a bright body the photo does not show anywhere near its spot is not visible (0), not 50."""
    sol, t = _body_frame(False)
    jup = next(o for o in I.identify(sol, t, 15.0, None, "config").objects if o.name == "Jupiter")
    assert jup.confidence == 0 and jup.held is None


def test_a_planet_on_its_own_disc_reads_100_and_is_held_only_on_an_unconfirmed_clock():
    sol, t = _body_frame(True)
    conf = {o.name: o for o in I.identify(sol, t, 15.0, None, "config").objects}
    assert conf["Jupiter"].confidence == 100 and conf["Jupiter"].held is None
    exif = {o.name: o for o in I.identify(sol, t, 15.0, None, "exif").objects}
    # B-G4: on its own source, so the photo itself lifts the hold
    assert exif["Jupiter"].confidence == 100 and exif["Jupiter"].held is None


def test_the_date_fit_never_names_on_a_solve_without_a_grade():
    from astro_id import planetdate as P
    sol, t = _body_frame(True)
    sol.grade = None
    ident = I.identify(sol, t, 15.0, None, "exif")
    fit = P.DateFit(True, "ok", time=t, bodies=["Jupiter"], xy=[(750.0, 500.0)])
    P.place_bodies(ident, fit, sol, None)
    assert all(o.confidence == 0 for o in ident.objects)


# ---------------------------------------------------------------- consumers of held
def _held_and_plain():
    held = I.Obj("Jupiter", "planet", 100, 100.0, 50.0, level=I.TP.LEVEL_BODY, held="clock", position_err_px=2.0)
    plain = I.Obj("Mars", "planet", 100, 300.0, 50.0, level=I.TP.LEVEL_BODY, position_err_px=1.0)
    return held, plain


def test_annotations_carry_held_and_export_draws_it_as_a_candidate():
    from astro_id import export as E
    from astro_id.annotations import build_annotations
    held, plain = _held_and_plain()
    items = {it["label"]: it for it in build_annotations([held, plain], SimpleNamespace(), 1000, 800, "l")["items"]}
    assert items["Jupiter"]["held"] == "clock" and "held" not in items["Mars"]
    big = lambda t: (40, 12)   # noqa: E731
    marks, _ = E.layout_items(list(items.values()), 1.0, (1000, 800), 12, big, big,
                              lambda it, upper=False: it["label"], marker_floor=2)
    cols = {round(m[0]): m[3] for m in marks}
    assert cols[100] == E.COLORS["candidate"] and cols[300] == E.COLORS["high"]


def test_overlay_draws_a_held_body_as_a_candidate():
    from astro_id import overlay as O
    held, plain = _held_and_plain()
    big = lambda t: (40, 12)   # noqa: E731
    marks, _ = O.layout([held, plain], 1.0, (1000, 800), 12, big, big)
    cols = {round(m[0]): m[2] if len(m) == 4 else m[3] for m in marks}
    assert cols[100] == O.COLORS["candidate"] and cols[300] == O.COLORS["high"]


def test_steps_do_not_count_a_held_body_as_named():
    from astro_id import steps as S
    held, plain = _held_and_plain()
    d = {"solved": True, "grade": "A", "objects": [held.as_dict(), plain.as_dict()], "steps": []}
    assert S.explain(d)["verdict"] == "named"
    d["objects"] = [held.as_dict()]
    assert S.explain(d)["verdict"] != "named"


def test_csv_row_and_stack_copy_carry_plate_accuracy():
    from astro_id import pipeline as PL
    from astro_id.stack import StackMatch, map_objects
    held, plain = _held_and_plain()
    fr = {k: None for k in ("true_time", "time_source", "time_tolerance_min", "best_fit_time", "time_flag", "solved",
                            "solver", "grade", "stars", "rms_px", "center_ra_deg", "center_dec_deg", "stack_of",
                            "error")}
    fr["file"] = "x.jpg"
    row = PL._row(fr, held, None)
    assert row["held"] == "clock" and row["taggable"] is False and row["position_err_px"] == 2.0
    assert set(PL.CSV_FIELDS) >= {"position_err_px", "held"}
    m = StackMatch(np.array([[1.0, 0.0], [0.0, 1.0], [5.0, 0.0]]), 5.0, 0.0, 0.0, 1.0, 20, 1.0, 1.5, 1.0)
    out = {o.name: o for o in map_objects([held, plain], m, 1000, 800)}
    assert out["Mars"].position_err_px == np.hypot(1.0, 1.5) and out["Jupiter"].held == "clock"
