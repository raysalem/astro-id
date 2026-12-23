Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Close the golden harness gaps (first run)

Status: 1-6 done 2026-12-15 (harness sweep: no red); reviewer pass, attempt 1 (notes taken into DETAILS gotchas; glow loads reduced). Measure: `tools/golden.py <gold dir> --settings sweep` (plan
2026-12-15-golden-reference). First run: 01 and 09 green, 04 red, the rest amber with open gaps.

## Done means
- the sweep has no red;
- the open gaps M42, Rosette, M45, M8, M20, M31, Taurus, Venus and Mars are found at the default setting (c65);
- no `must_not` named and no new unmatched names at c65;
- `uv run pytest -q` passes (bar the 4 known add-on restart-test timeouts), `tools/check_docs.py` clean;
- examples/ expected results and tests/annotation_golden checked, regenerated only for a stated reason.

## Subtasks (in order; the harness is re-run after each)
| # | Subtask | Files | Owner |
|---|---|---|---|
| 1 | Harness alias bug: an object never matches a constellation through a shared word ("Orion Nebula" lost "Nebula" to the generic rule and matched the Orion figure) | `tools/golden.py` (`same_kind`, `score_setting`), `tests/test_golden.py` | builder |
| 2 | Bright extended objects scored as invisible on wide fields: pixel evidence (extended light at the object's position against the local background) | `astro_id/identify.py` (deep-sky loop, `_dso_seen`, new glow measure), `astro_id/solve.py` (keep a small work image on `Solution`), tests | builder |
| 3 | Constellations missing (Taurus on 06, Scorpius and Sagittarius on 07) | `astro_id/identify.py` (constellation loop, `_star_seen`), `astro_id/confidence.py` | builder |
| 4 | Planets capped at candidate in a folder with no `astro-id.json` (Venus 03, Mars 04) | `astro_id/identify.py` (bodies, cap) | builder |
| 5 | 04 red on centre error in arcmin: judge in pixels / scale with the field; check the solve itself | `tools/golden.py` (`solve_metrics`, `judge_photo`), tests | builder |
| 6 | Antares on 07 (if time remains) | `astro_id/identify.py` | builder |

Not touched (another session): `astro_id/cli.py`, `astro_id/parallel.py`, `tests/test_parallel.py`, version files.
Bugs in `docs/ISSUES.md` (7-step entries), decisions in `docs/DETAILS.md`.

## Log
- 1: `same_kind` in `score_setting` (match and unmatched). 05 "misplaced 630 px" and 08 M31 "misplaced 422 px"
  (the Andromeda figure) are gone; nothing else changed.
- 2: `astro_id/glow.py` + `identify._glow_seen` (B-G2). 05, 06 (M45), 07 (M8, M20), 08 (M31) found at 65; no new name at 65
  (IC 4592 on 07 was, before the reduced loading). Plain clusters are type-gated (they glow 4-9 sigma as M8 does).
- 3: in-frame constellation share, squared coverage from 65 %, blob reach for figure stars (B-G3). Taurus 31 to 92.
  Scorpius and Sagittarius on 07 (`should`) stay under 50 (5 of 13 and 5 of 21 figure stars in frame).
- 4: the EXIF cap is lifted for a bright planet the photo shows (B-G4). Venus and Mars 64 to 79.
- 5: centre in pixels, max(3 px, 1 % of the larger side) (B-G5). 04 green; Astrometry.net's centre is the one off.
- 6: a named star on a bright blob is seen (B-G6). Antares 38 to 75 (and Alniyat 72).
- Examples: `tests/check_examples.py` passes; at 65 the Orion-rising frame gains Cetus, Eridanus and Perseus; expected.json unchanged (every listed tag still at 80+). tests/fixtures/annotation_golden.json
  unchanged (test_facet_golden passes).
