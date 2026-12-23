Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: find the date from the planets when a photo has no time of its own (planet date)

Status: done 2026-12-15 (golden sweep: no red, 02 green); not pushed. Branch `planet-date` (from `round2-hunt2`, 0.9.0). Builder: Claude (Opus). Version 0.9.2
(0.9.1 is taken by branch `star-blob-marker`).

Owner report (2026-12-15): "02 has no annotations at all". Photo 02 of the gold set (Mars and Jupiter, 1.0 x 0.7 deg,
no EXIF at all) solves right (centre 0.03', field 1.3 %) but names nothing at any setting.

Owner direction: when a solved photo has no trustworthy time for itself, search the date: for each planet (and the
Moon) find the dates in a sensible range (1990-2040, coarse daily steps then refine to minutes) where it falls inside
the solved field; accept a date only when the planet(s) land on disc-like bright detections within max(3 fit errors,
2 PSF); two or more planets must land at the same instant; a single planet only when the landing is unambiguous. Name
those planets on the photo, report the date in the steps and as a plain note, and use that time for everything else on
the photo. Never override an EXIF time the sky agrees with; a folder/config time the sky contradicts is overridden for
that photo only. Fast (vectorized ephemeris, a few hundred ms; skipped without a disc-like bright source).

## Code read
`pipeline.process` (no EXIF time: `t_true = now()`, `fr["error"]`), `pipeline._frame_time`; `identify.identify`
(bodies loop, `cap`, `planet_best_fit`, `_planet_glow`, `_on_planet_source`, `solve_catalog_in_view`, `_zero_point`);
`steps.detect_step` (`DISC_RATIO`), `steps.time_steps`, `steps.build`; `session.folder_clock`; `config.FrameConfig`
(`time_source`, `time_override`); `imageio.load_gray`; `data.ephemeris`; CONTRACT.md `time_source` ("unknown values
are opaque strings").

## Triage and delta (debugging steps 1-2)
- Last good / first bad: no version ever named anything on 02 (gold note "photo has no date: known gap"). Delta between
  02 and frames that work (01, 03, 04): those carry EXIF DateTimeOriginal; 02 has no EXIF at all.
- Narrowed: `pipeline.process` sets `t_true = datetime.now()` when there is no EXIF time. On 2026-12-15 Mars and
  Jupiter are degrees away from RA 75, Dec 22, so neither is inside the 1-degree field; nothing else in the field is
  nameable (no named star to V 4.5, no deep-sky object). The owner's copy shows `time_source: config` only because
  the folder has `clock_offset: +00m`; the time used was still the PC clock.
- Evidence: the two brightest detections are huge disc-like blobs (Jupiter 736 884 px, Mars 326 346 px, psf 13.9 px).
  Jupiter's blob centroid is 83 px from the gold spot (its diffraction spikes and glare pull it); the saturated core
  (pixels at 0.9 of the blob's peak) is at (3193, 3046), 10 px from gold; Mars's core at (2256, 1098), 2 px from gold.
- Prototype (scratch, not in the repo): daily geocentric positions 1990-2040 for 7 planets take 0.4 s once per
  process; candidate days within the field radius + one day's motion, then hourly samples, put Jupiter 9 px and Mars
  24 px from their cores at 2024-08-14 04:00 UTC, the only instant both land.

## Hypotheses
- H1 the photo's time is missing and the PC clock is used: confirmed (above).
- H2 the field is too narrow for anything time-free to be named: confirmed (0 objects at any setting).
- H3 the solve is wrong: refuted (Astrometry.net agrees to 0.03').

## Design (rule recorded in DETAILS)
New module `astro_id/planetdate.py`, called from `pipeline.process` (no edits inside `identify.identify`, so the
star-marker and label-priority branches merge cleanly):
1. When: the frame solved, has no EXIF DateTimeOriginal, and either has no time at all, or only a time set for it
   (`--time` / Facet's date / the page's hint) at which no planet or the Moon lands on a disc-like source. A photo with
   an EXIF time is never searched (the +-14 h planet clock fit keeps handling camera zones).
2. Sources: disc-like bright detections (npix >= 5x the median of the 20 next by flux, as `steps.detect_step`; flux
   >= 5x the median of the 20 brightest others), at most 5, not on a matched star or a Hipparcos star to V 8. Each is
   re-centred on its saturated core from the photo (`load_gray` at half size, pixels >= 0.9 of the local peak,
   largest connected part). None: skipped (no cost).
3. Coarse: daily geocentric astrometric positions 1990-01-01..2040-01-01 for Mercury..Neptune (cached per process),
   and the Moon only when a site is known (geocentric Moon is up to 1 deg off); candidate days where the body is within
   the field radius + its daily motion of the field centre.
4. Refine: hourly over candidate days (topocentric with a site), local minima of the pixel distance to each source;
   minima within the tolerance + half an hour's motion are refined on a 1-minute grid over +-90 min. A landing is a
   run of minutes within the tolerance max(3 fit errors, 2 PSF) (Moon: plus a third of its disc radius).
5. Accept: (a) two or more bodies on different sources with overlapping landings: the instant minimising the worst
   distance/tolerance; all such pairs must fall within one day of each other, else ambiguous. (b) Otherwise one
   landing in total over all bodies, sources and passes, with the brightness (matched stars' zero point) within the
   planet-fit bounds (1.5 brighter, 5 fainter); two or more landings: ambiguous, nothing named. Both: every other
   body brighter than V 2 inside the frame at that instant must sit on a detection within the tolerance or on a
   bright blob, else rejected.
6. Use: identify runs at the found time with `time_source` "sky"; the bodies that fixed the date are placed on their
   cores (`placed: photo`) and lifted from the unconfirmed-clock cap like an applied clock fit (no-site cap stays).
   Frame: `true_time` = found time, `time_source` "sky", new field `date_fit` (bodies, time, uncertainty, sources,
   candidates, reason), a plain warning ("date found from Mars and Jupiter: 2024-08-14 ~04:10 UTC"), a `time` step
   instead of "No photo time in EXIF". `session.folder_clock` leaves "sky" frames out (their time is not the folder's
   clock). A rejected search leaves the frame as before plus a step saying why.

## Subtasks
| # | Subtask | Files / symbols | Agent | Status |
|---|---|---|---|---|
| 1 | Date search module | `astro_id/planetdate.py`: `disc_sources`, `refine_cores`, `search_date`, `lands_at`, `DateFit`, `place_bodies` | builder | done |
| 2 | Pipeline, steps, folder clock | `pipeline.process`, `steps.build`/`date_step`, `session.folder_clock` | builder | done |
| 3 | Tests | `tests/test_planet_date.py`: synthetic two-planet field with no time; single ambiguous planet unnamed; EXIF time kept; no disc source skipped | builder | done |
| 4 | Docs and version | DETAILS row, ISSUES B-G8, CONTRACT `time_source` "sky" and `date_fit`, REFERENCE/USAGE note, 0.9.2 in `__init__`, pyproject, uv.lock | builder | done |
| 5 | Regressions | golden sweep on 9 frames, examples, pytest, node tests, check_docs, dev-notes check | builder | done |
| 6 | Review | whole change | dev-notes-reviewer | done |

Not touched: `astro_id/export.py`, `astro_id/facet/static/`, star markers in `identify.py` (other branches).

## Log
- 1-2: `planetdate.py` + pipeline/steps/session glue. On 02: date 2024-08-14 03:51 UTC (+/- 11 min), Mars core (2257.4,
  1097.2) and Jupiter core (3193.7, 3036.1), 3.9 and 4.1 px from their predictions at that time; 0.22 s search after
  the 0.4 s per-process table; 0.7 s in the pipeline the first time (table + image load).
- Narrowing the coarse days to those whose track passes near a source took a 40-degree single-disc case from 2.3 s to
  0.18 s.
- 3: tests/test_planet_date.py, 7 tests; 12 after review attempt 1.
- 5: golden sweep (9 photos, 12 settings): 0 red, 1 amber (06 Hyades, unchanged known gap); 02 amber to green, Mars 1.3 px
  and Jupiter 2.3 px from gold. 05 (no EXIF): no disc-like source, skipped. 07 (no EXIF): 2 disc-like non-planet blobs,
  4 single-planet dates, ambiguous, nothing named. Examples: `tests/check_examples.py` passes (every example has an
  EXIF time: no search).

## Review
- dev-notes-reviewer, changes needed, 2026-12-15, attempt 1: search and acceptance logic sound, docs true; tests missing for
  `pipeline._date_fit`, `steps.build` with a date, `refine_cores` on an image, the brightness check and the two-date
  ambiguity; the bright-planet test did not assert its reason; the +-90 min refine clipped the uncertainty on wide fields.
  Fixed: 5 tests added (12 in all), the reason asserted, the refine window is now +-max(90 min, time to cross twice the
  tolerance) up to +-1 day, and the clock-fit step on a dated frame reads time source "sky".
- Builder re-check after attempt 1 (findings were tests and one window size, no logic change): 02 unchanged (2024-08-14
  03:51 UTC), the new tests pass, full suite re-run.
