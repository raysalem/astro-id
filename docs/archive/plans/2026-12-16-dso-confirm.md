Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: a deep-sky object the photo confirms is scored on that confirmation, not on the solve grade alone

Goal: M81 and M82 on gold 09 (a 1.5 deg telephoto field, plainly visible) score about 100, not 75. Branch:
`dso-confirm` (worktree off `integrate` 0.12.3 @ d726ed1). Planner: Claude (subagent for the owner). Started
2026-12-16. Status: done 2026-12-16.

Owner, 2026-12-16, on gold 09: "hard to imagine m81 and m82 are not 100% confident"; then "point is m82 and m81 are
huge objects in this sky and quite obvious what they are". ISSUES B-G9.

## Big picture
1. Project: astro-id names what a sky photo shows, each with a 0-100 confidence (`confidence.combine`:
   100 x solve quality x position x detectability x margin).
2. Task: the solve-quality factor of deep-sky objects (`identify.identify` DSO loop). Today it is the grade alone
   (`GRADE_QUALITY` A 1.0, B 0.92, C 0.75). Gold 09 solves grade C because a 1.5 deg field holds only 7 catalog
   stars (narrow-field rule), not because the fit is doubtful (rms 0.77 px).
3. Touches: `astro_id/confidence.py` (pure rule), `astro_id/identify.py` (footprint measure, pair check, lift),
   `astro_id/glow.py` (footprint on the star-free image), `astro_id/data.py` (OpenNGC minor axis and position
   angle), `astro_id/steps.py` (decision-trail line), CONTRACT (new optional object field), docs, tests, version
   0.12.4.
4. Nearby: B-G3 (a confirmed constellation lifts grade C to B), B-G7 (a named star on its own disc), B-E5 and B-G2
   (`_dso_seen`, `_glow_seen`).
5. Risk: a false object lifted above 65 (a galaxy name on a star cloud, glare or a halo). Guards below; the gold
   sweep reports every object crossing 65 or 80.

## Code read
Navigation: text search (no language server for Python here).
- `identify.identify` DSO loop: `p = position_certainty(err, max(r_px, psf))`, `seen = _dso_seen or _glow_seen`
  sets detectability 1, quality is `q` from the grade. No per-object reason field exists; `Obj.placed` (planets)
  is the precedent for an optional explanatory field in `as_dict`.
- `_dso_seen` (narrow fields or zero-point limit): a non-star detection centred within reach, size 3x a star's
  pixels and 2-100 % of the disc, no star on it. `_glow_seen`: star-free excess >= 5 sigma, only for objects
  brighter than V 6 (so M81 V 6.9 and M82 V 8.3 are seen by `_dso_seen`, not the glow).
- `glow.Glow`: binned (about one PSF a pixel), median-filtered star-free image; `_ring` gives the annulus median and
  sigma. No shape is measured anywhere yet; `Detections` carry no moments.
- `data.parse_openngc` keeps `MajAx` as `size_arcmin` and drops `MinAx` and `PosAng`.
- Probe on 09 (scratch, outside the repo): footprint at 5 sigma over the annulus, connected part at the centre
  within 1.5 r: M81 a = 305 px vs catalog radius 310, b/a 0.53 vs 0.52, axis 22.0 deg vs 23.6 deg in the image;
  M82 a = 143 vs 157, b/a 0.46 vs 0.46, axis 117.7 vs 114.7; glow excess 145 and 137 sigma. Measured centroids
  give the M81-M82 separation 1053.6 px vs 1056.4 predicted, the position angle within 0.3 deg.

## Rule (B-G9)
A deep-sky object gets a confirmed solve quality, never below the grade's, only when all of these hold:
- Frame sanity: solved with a grade, the fit rms at most one PSF, and the star-free image measured.
- Seen: `_dso_seen` or `_glow_seen` already true (unchanged; nothing unseen is lifted).
- Footprint: the glow's connected footprint at DSO_FOOT_Z (5) sigma above the annulus, nearest the predicted
  centre within 1.5 radii, has its centroid within the seen reach (max(3 fit errors, 2 PSF, 0.2 radius)), a
  semi-major axis 0.6 to 1.4 of the catalog radius, a peak excess of at least DSO_PLAIN_Z (10) sigma, and does
  not touch the edge of the measured window (an object bigger than its catalog size, a Milky Way patch).

Levels:
1. Footprint matches: grade-B quality at most (the photo shows a patch of the right size where the fit puts it;
   that confirms the fit locally as 4 figure stars do for B-G3).
2. Grade A when either
   a. Pair: another footprint-matched object at least 10 PSF away has a measured centroid offset that matches
      the predicted offset within max(2 PSF, 2 % of the separation) (separation and position angle together); or
   b. Big and shaped alone: catalog diameter at least 10 % of the frame's short side, and the catalog gives a
      minor axis: when elongated (b/a <= 0.7) the measured b/a within 0.15 of it and the long axis within 15 deg
      of the catalog position angle projected into the image; when round (b/a > 0.7) the measured b/a >= 0.6.
Thresholds: 0.6-1.4 size, 0.15 ratio and 15 deg are 3-5x the errors measured on 09 (4 %, 0.01, 3 deg) yet far
tighter than a chance blob (axis angle uniform over 180 deg: 1 in 6 inside 15 deg, and also the right ratio and
size). 2 % of the separation: 6x 09's 0.3 %. The B cap for a single small object follows B-G3.

The reason is kept in a new optional object field `confirmed` ("pair" | "shape" | "seen") and one decision-trail
line in the `correct` stage.

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | Triage and narrow: measure 09, baseline every DSO on gold 01-09 | scratch probe (outside the repo) | Claude | none | done | |
| 2 | Rule + tests | `confidence.dso_quality`, `tests/test_dso_confirm.py` | Claude | 1 | done | |
| 3 | Engine: footprint, pair, lift, field, trail | `glow.Glow.footprint`, `data.DSO`, `identify._dso_confirm`, `steps.confirm_step` | Claude | 2 | done | |
| 4 | Docs, version 0.12.4, full tests, golden sweep | DETAILS, ISSUES, CONTRACT, version files | Claude | 3 | done | |
| 5 | Independent review | | dev-notes-reviewer | 4 | done | dev-notes-reviewer, pass, 2026-12-16, attempt 1 (suggestions taken: PA unit test, weakest-A note in DETAILS; the B-G8 index row was missing on the base) |

## Decisions
- Reuse `_dso_seen`/`_glow_seen` as the gate rather than a new detector: the lift never widens what counts as seen.
- Footprint on the star-free glow image, not the detection blob: blobs carry no shape and split or merge with stars.

## Results (2026-12-16)
Before (0.12.3) and after on the nine gold photos, every deep-sky object whose confidence moved (all others equal):
| Photo | Object | Before | After | Reason |
|---|---|---|---|---|
| 06 | M45 Pleiades | 75 | 100 | shape (big, round) |
| 07 | IC 4604 rho Oph Nebula | 75 | 92 | seen (grade B) |
| 09 | M81 | 75 | 100 | pair |
| 09 | M82 | 75 | 100 | pair |
No object crosses 65; the four above cross 80 upwards, all gold objects (06 must, 07 should, 09 must). Golden sweep:
0 red, 2 amber (05 Betelgeuse pos 8.1 vs 7.8; 06 Hyades open gap), as on 0.12.3.
