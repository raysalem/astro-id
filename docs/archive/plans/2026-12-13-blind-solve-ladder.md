Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: photos without a usable focal length, processed frames and narrow fields do not solve (B-E4)

Status: done 2026-12-13 (review: see the end); not pushed. Branch `round2-hunt2`. Builder: Claude (Opus).

Owner ask (2026-12-13): 9 free-licence sky photos (web copies, EXIF often stripped) solve 2 of 9. Debug with the 7 steps, fix the engine, tests without those photos. Bug record: docs/ISSUES.md B-E4.

## Code read
`astro_id/solve.py`: `run_astap` (database pick), `astap_attempts` / `_astap_attempts` (`center-auto` is the only attempt without EXIF), `solve_with_astap`, `solve_image` (detect-scale scoring, `small_image_hint` gates), `_write_fits`; `stars.Detections.order_by_brightness`; `confidence.solve_quality` (grade None = confidence 0).

## Subtasks
| # | Subtask | Files / symbols | Agent | Status |
|---|---|---|---|---|
| 1 | Field-size ladder after the first attempts fail, database per guess (W08 from 20 deg, D50 below), on a star-list image rendered from the engine's own detections | `solve.py`: `fov_ladder`, `star_list_image`, `solve_with_astap` | builder | done |
| 2 | Narrow fields that Hipparcos cannot check: accept ASTAP's solution at grade C after a tight check against Hipparcos to V 11 | `solve.py`: `solve_image`, `narrow_field_check` | builder | done |
| 3 | "too few stars at this size" only when stars are actually few | `solve.py`: `solve_image`, `FEW_STARS` | builder | done |
| 4 | Tests (synthetic, no ASTAP needed for the ladder and message; end to end with ASTAP skipped without it); docs | `tests/test_blind_solve.py`, docs/ISSUES.md, docs/DETAILS.md | builder | done |

## Review
Claude reviewer, changes needed, 2026-12-13, attempt 1 (c42d809): F1 the narrow check accepted 0-2 catalog stars in view on ASTAP's word alone; F2 its chance guard was per star, not joint, and matched by flux not the clip-aware order; F3 the docs said solved frames never reach the ladder, false for no-EXIF frames; non-blocking: show a thin grade C in the frame warnings. Fixed in 19af1c2: at least 3 stars in view and matched, binomial false-accept bound 1 %, flux order kept with the reason (the clip-aware order matched 1 of 7 catalog stars on a processed telephoto frame, flux 7 of 7), docs say plainly that no-EXIF frames take the ladder first plus a regression test (same grade and matches as the blind path), and a "narrow field" warning.
- Claude reviewer, pass, 2026-12-13, attempt 2, narrow check needs 3 catalog stars with a joint binomial bound under 1%, no-EXIF-first now documented and tested, flux order justified; 76 tests passed, dev-notes check 0 errors
