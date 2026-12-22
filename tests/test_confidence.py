import pytest

from astro_id import confidence as C


@pytest.mark.parametrize("conf,tier", [(100, "high"), (80, "high"), (79, "likely"), (65, "likely"),
                                       (64, "candidate"), (0, "candidate")])
def test_tier_boundaries(conf, tier):
    assert C.tier(conf) == tier


def test_combine_is_visibility_only_and_clamped():
    """2026-12-18 owner: "we are mixing two things: plating accuracy vs object identification by a human eye".
    confidence = 100 x detectability x margin; no grade, no position factor."""
    assert C.combine(1, 1) == 100
    assert C.combine(0.9, 0.9) == 81
    assert C.combine(1.2, 1) == 100
    assert C.combine(1, 1, cap=50) == 50
    assert not hasattr(C, "solve_quality") and not hasattr(C, "GRADE_QUALITY")
    assert not hasattr(C, "position_certainty")


def test_predicted_only_is_likely_at_best():
    """Not detected at its spot (only the catalogue and the plate put it there): never "high"."""
    assert C.combine(1, 1, detected=False) == C.PREDICTED_CAP
    assert C.tier(C.combine(1, 1, detected=False)) == "likely"
    assert C.combine(0.5, 1, detected=False) == 50


def test_plate_grades():
    assert C.PLATE_GRADES == ("A", "B", "C")


def test_detectability_logistic():
    assert C.detectability(8.0, 8.0) == pytest.approx(0.5)
    assert C.detectability(2.0, 8.0) > 0.99
    assert C.detectability(12.0, 8.0) < 0.01
    assert C.detectability(5.0, 8.0) > C.detectability(6.0, 8.0)


def test_extended_objects_need_more_light():
    assert C.extended_mag(6.0, 1.0, 3.0) == pytest.approx(6.0 + C.EXTENDED_PENALTY)
    assert C.extended_mag(6.0, 300.0, 3.0) == pytest.approx(6.0 + 2.5 * 2 + C.EXTENDED_PENALTY)


def test_margins():
    assert C.frame_margin(1.0) == 1.0 and C.frame_margin(0.0) == 0.4
    assert C.horizon_margin(None) == 1.0
    assert C.horizon_margin(10) == 1.0
    assert C.horizon_margin(3.0) == 1.0
    assert C.horizon_margin(1.5) == pytest.approx(0.8)
    assert C.horizon_margin(0.0) == pytest.approx(0.6)
    assert C.horizon_margin(-2) == 0.4


def test_constellation_confidence_is_fraction_matched():
    assert C.constellation_confidence(7, 7) == 100
    assert C.constellation_confidence(3, 6) == 50
    assert C.constellation_confidence(6, 6) == 100  # the plate's grade is not in it
    assert C.constellation_confidence(0, 0) == 0


def test_full_score_crosses_tiers_as_expected():
    # bright, clear of horizon -> high
    hi = C.combine(C.detectability(3, 8), C.horizon_margin(30))
    # the same object 1 deg above the horizon in the worst case of the window -> drops a tier
    low = C.combine(C.detectability(3, 8), C.horizon_margin(1))
    assert C.tier(hi) == "high" and C.tier(low) == "likely"


def test_dso_confirmed_is_evidence_only():
    assert C.dso_confirmed(False, True, True) is None
    assert C.dso_confirmed(True, True, False) == "pair"
    assert C.dso_confirmed(True, False, True) == "shape"
    assert C.dso_confirmed(True, False, False) == "seen"
