Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: galaxies on narrow fields score 0 (limiting magnitude and "seen" deep-sky objects)

Status: done 2026-12-14 (commit below). Branch `round2-hunt2`. Builder: Claude (Opus).

Owner ask (2026-12-14): "why does M81 and M82 have nothing identified?" A ~1.5 deg telephoto frame solves at grade C through the narrow-field check (B-E4) and finds M81 and M82, but both score 0. Cause: `solve.limiting_mag` needs 20 catalog stars, so `lim_mag` stays None on narrow fields and `confidence.detectability` assumes V 6; with `extended_mag` a 27' galaxy then counts as far too faint to be seen. A deep-sky object never counts as "seen" from a detection, as stars and planets do.

## Code read
`solve.py`: `limiting_mag`, `solve_image` (narrow path returns before `lim_mag` is set), `narrow_field_check`; `identify.py`: deep-sky block in `identify`, `_star_seen`, `bright_sources`; `confidence.py`: `detectability`, `extended_mag`; `stars.Detections` (`npix`, `flux`).

## Approach (standard: photometric zero point; "seen" as for stars and planets)
- `lim_mag` fallback when `limiting_mag` has too few catalog stars: the flux-magnitude zero point of the matched catalog stars applied to the faint end of the detections (`limiting_mag_from_zero_point`). Only fills a None, so frames that have a limit today are unchanged.
- A deep-sky object whose centre sits on an extended detection (not a matched star, larger than the frame's matched stars) counts as seen: detectability 1, as for a matched star. No detection there: unchanged, nothing invented.

## Subtasks
| # | Subtask | Files / symbols | Agent | Status |
|---|---|---|---|---|
| 1 | Zero-point limiting magnitude | `solve.py`: `limiting_mag_from_zero_point`, `solve_image` | builder | done |
| 2 | Deep-sky "seen" from an extended detection | `identify.py`: `_dso_seen`, deep-sky block | builder | done |
| 3 | Synthetic tests; 9 photos and examples before/after; DETAILS row | `tests/test_narrow_dso.py`, docs/DETAILS.md | builder | done |

## Review
Self-review only (no separate reviewer run yet). Nine test photos: no name at 65+ lost or lowered; galaxy pair 0/0 -> 75/75. Examples check passes.
- Reviewer, changes needed, 2026-12-14, attempt 1: extended-detection boost had no wide-frame or star-cloud/halo guard; folder_clock gave one photo a near-zero uncertainty.
- Reviewer, changes needed, 2026-12-14, attempt 2: code fixes accepted; DEBUG-WITH-AI.md had 4 claims the code did not back (fixed by lead: Milky Way row, daytime skip, false_rate, viewer slider).
- Reviewer, pass, 2026-12-14, attempt 3: DEBUG-WITH-AI.md matches the code; DSO boost and folder-clock fixes accepted at attempt 2.
