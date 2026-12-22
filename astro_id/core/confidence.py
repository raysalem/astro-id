"""Confidence math. Everything here is pure and unit-tested.

THE RULE (owner, 2026-12-18: "we are mixing two things: plating accuracy vs object identification by a human eye,
or sufficient pixels and/or light pollution"): Solve check = how accurate the plate is; confidence = how visible
the object is in this photo. Never multiply plate accuracy into an object's confidence.

- Plate accuracy (not in this number): the per-photo Solve check (grade A/B/C, stars matched, fit error, chance-match
  odds), each object's ``position_err_px`` (how far its label may sit from it), and a body's ``held`` (its name rests
  on a clock that is not confirmed, so it is not tagged).
- Visibility (this number): confidence = 100 x detectability x margin, capped at 100, and at PREDICTED_CAP when the
  photo does not detect the object at its spot (predicted only). Detectability: 1 when detected at its spot, else
  the limiting-magnitude logistic. Margin: frame edge, horizon (only with a confirmed time and site).
"""
from __future__ import annotations

import math

HIGH = 80
LIKELY = 65
PREDICTED_CAP = 79  # visibility: an object the photo does not detect at its spot is "likely" at best, never "high"
HORIZON_MARGIN_DEG = 3.0

PLATE_GRADES = ("A", "B", "C")  # a solve without one of these grades names nothing (every object 0)


def tier(conf: int) -> str:
    if conf >= HIGH:
        return "high"
    if conf >= LIKELY:
        return "likely"
    return "candidate"


def detectability(mag_eff: float, lim_mag: float | None, softness: float = 0.6) -> float:
    """Logistic in (limiting magnitude - effective magnitude): 0.5 at the limit, ~0.84 one softness brighter."""
    if lim_mag is None:
        lim_mag = 6.0
    z = (lim_mag - mag_eff) / softness
    if z > 30:
        return 1.0
    if z < -30:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


EXTENDED_PENALTY = 1.5  # an extended object must be this much brighter than the point-source limit


def extended_mag(mag: float, size_arcmin: float, psf_arcmin: float) -> float:
    """Effective point-source magnitude for an extended object: light spread over a larger area is harder
    to see. Grows 2.5 mag per decade of size beyond the PSF (between total and surface brightness), plus a
    fixed EXTENDED_PENALTY because a diffuse patch needs more contrast than a star."""
    ratio = max(1.0, size_arcmin / max(psf_arcmin, 1e-3))
    return mag + 2.5 * math.log10(ratio) + EXTENDED_PENALTY


def frame_margin(fraction_inside: float) -> float:
    """1 when the object is wholly in frame; falls linearly to 0.4 when only its center is."""
    f = min(max(fraction_inside, 0.0), 1.0)
    return 0.4 + 0.6 * f


def horizon_margin(min_alt_deg: float | None) -> float:
    """Worst-case altitude over the time window. >= 3 deg: 1. 0..3 deg: 0.6..1. Below horizon: 0.4."""
    if min_alt_deg is None:
        return 1.0
    if min_alt_deg >= HORIZON_MARGIN_DEG:
        return 1.0
    if min_alt_deg < 0:
        return 0.4
    return 0.6 + 0.4 * (min_alt_deg / HORIZON_MARGIN_DEG)


def combine(detect: float, margin: float, detected: bool = True, cap: int | None = None) -> int:
    """Visibility 0-100: detectability x margin. ``detected`` False (the photo does not show the object at its spot,
    only the catalogue and the plate put it there): at most PREDICTED_CAP."""
    c = 100.0 * detect * margin
    c = int(round(min(100.0, max(0.0, c))))
    if not detected:
        c = min(c, PREDICTED_CAP)
    if cap is not None:
        c = min(c, cap)
    return c


CONSTELLATION_COVER = 0.65  # a figure with this share of its stars in the frame counts as fully covered
CONSTELLATION_MIN_IN = 3  # ... judged on its stars in the frame only from this many on (fewer: share of all)
CONSTELLATION_CONFIRM = 4  # ... and this many figure stars seen on bright sources confirm the figure (B-G3)


def constellation_confidence(matched: int, total: int, in_frame: int | None = None) -> int:
    """Visibility of a figure: ``matched`` of its ``total`` stars are seen. Without ``in_frame`` (or with fewer than
    CONSTELLATION_MIN_IN in the frame): the share of all figure stars, so a figure at the edge stays low. With it
    (B-G3, Taurus on a Hyades-Pleiades frame): the share of the stars in the frame that are seen, times how much of the
    figure the frame covers (full from CONSTELLATION_COVER of its stars, falling with the square below that, so a
    figure half in the frame stays a candidate). The plate's grade is not in it (2026-12-18)."""
    if total <= 0:
        return 0
    if in_frame is None or in_frame < CONSTELLATION_MIN_IN:
        return combine(matched / total, 1.0)
    cover = min(1.0, in_frame / (CONSTELLATION_COVER * total)) ** 2  # squared: half a figure stays under 65
    return combine(min(1.0, matched / in_frame), cover)


# B-G9: a deep-sky object the photo itself confirms. Its glow footprint (glow.Glow.footprint at DSO_FOOT_Z sigma)
# must sit within the seen reach, have a semi-major axis DSO_SIZE_MIN..DSO_SIZE_MAX of the catalogue radius, peak at
# DSO_PLAIN_Z sigma or more and not run off its window. The reason is reported ("pair": a second confirmed object
# whose measured offset matches the catalogue's; "shape": a big object, DSO_BIG_SHARE of the frame's short side, of
# the catalogue shape and orientation; "seen"). Since 2026-12-18 it is evidence only: a seen object is already
# detected (visibility 100 x margin); the grade lifts it used to give are gone with the grade.
DSO_FOOT_Z = 5.0  # sigma above the annulus that bounds the footprint
DSO_PLAIN_Z = 10.0  # peak excess for "plainly seen" (twice identify.GLOW_Z)
DSO_SIZE_MIN = 0.6  # measured semi-major axis / catalogue radius: 0.91 and 0.98 on gold 09
DSO_SIZE_MAX = 1.4
DSO_BIG_SHARE = 0.10  # catalogue diameter / the frame's short side for "big" (gold 09: M82 0.12, M81 0.24)
DSO_ROUND = 0.7  # catalogue minor/major above this: round, only roundness is checked
DSO_RATIO_TOL = 0.15  # measured b/a within this of the catalogue's (gold 09: 0.01)
DSO_ROUND_MIN = 0.6  # ... a round object must measure at least this b/a
DSO_ANGLE_TOL = 15.0  # long axis within this many degrees of the catalogue position angle (gold 09: 1.6 and 3.0)
DSO_PAIR_PSF = 2.0  # pair: measured offset within max(this many PSF, DSO_PAIR_SHARE of the separation) of the
DSO_PAIR_SHARE = 0.02  # ... predicted offset (gold 09: 0.3 %)
DSO_PAIR_MIN_PSF = 10.0  # ... and the two at least this many PSF apart (not one patch counted twice)


def dso_footprint_ok(offset_px: float, reach_px: float, a_px: float, r_px: float, peak_z: float,
                     clipped: bool) -> bool:
    """The footprint is the object's own: centred within the seen reach, of the catalogue size, plainly bright and
    wholly inside its window."""
    if clipped or r_px <= 0 or offset_px > reach_px or peak_z < DSO_PLAIN_Z:
        return False
    return DSO_SIZE_MIN <= a_px / r_px <= DSO_SIZE_MAX


def dso_shape_ok(a_px: float, b_px: float, angle_deg: float, cat_ratio: float | None,
                 cat_angle_deg: float | None) -> bool:
    """Measured shape matches the catalogue's: an elongated object (b/a <= DSO_ROUND) by axis ratio and long-axis
    angle in the image, a round one by being round. No catalogue minor axis: no shape evidence (False)."""
    if cat_ratio is None or a_px <= 0:
        return False
    ratio = b_px / a_px
    if cat_ratio > DSO_ROUND:
        return ratio >= DSO_ROUND_MIN
    if cat_angle_deg is None or abs(ratio - cat_ratio) > DSO_RATIO_TOL:
        return False
    da = abs(angle_deg - cat_angle_deg) % 180.0
    return min(da, 180.0 - da) <= DSO_ANGLE_TOL


def dso_pair_ok(meas: tuple[float, float], pred: tuple[float, float], psf_px: float) -> bool:
    """Two confirmed objects' measured offset (dx, dy) matches the predicted one: separation and position angle in
    one vector test."""
    sep = math.hypot(*pred)
    if sep < DSO_PAIR_MIN_PSF * psf_px or math.hypot(*meas) < DSO_PAIR_MIN_PSF * psf_px:
        return False
    return math.hypot(meas[0] - pred[0], meas[1] - pred[1]) <= max(DSO_PAIR_PSF * psf_px, DSO_PAIR_SHARE * sep)


def dso_confirmed(footprint: bool, pair: bool, big_shape: bool) -> str | None:
    """Why the photo confirms a seen deep-sky object (evidence only, 2026-12-18: it no longer changes a grade):
    "pair" (a second confirmed object at the catalogue offset), "shape" (big, of the catalogue shape), "seen" (its
    footprint alone); None without a matching footprint."""
    if not footprint:
        return None
    return "pair" if pair else "shape" if big_shape else "seen"
