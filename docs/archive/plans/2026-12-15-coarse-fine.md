Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Solve speed choice: full resolution, fast (decimated), coarse-to-fine

Status: done (reviewed), 2026-12-15; ships off by default (full stays the default).

The owner proposed: "decimate, plate solve crudely, then use a subset of the full image (with the best stars) to get
full alignment". Scope change from the owner: the speed method is a user choice with three options, not one default
for everyone: `solve_mode` = `full` (today's path, the default) | `fast` (plain binned detection, may lose accuracy)
| `coarse_fine` (the new method).

## Starting point (measured, plan 2026-12-15-parallel-solve)
- ASTAP is about 20 % of a frame's time; `stars.detect` (7 full-image passes: 4 for the solve, 3 for quality) most of
  the rest. Profile of two gold frames on this branch: frame 02 (22 Mpx) 60 s wall, detection 33.5 s (7 passes),
  quality 18.2 s (3 of them), ASTAP 22.4 s (14 attempts); frame 04 (14 Mpx) 32.5 s, detection 26.2 s, quality 13.2 s.
- Binning the detection that feeds the refit lost accuracy (frame 04 grade A to C, frame 06 unsolved): the coarse
  centroids fed the refit.

## Design
One setting, `solve_mode`, read like `solve_source`: CLI `--solve-mode`, the folder's `astro-id.json` (saved per
folder by the page, read in the workers through `config.resolve`), the standalone page and the Facet panel (Plate
solve step: a select with a one-line hint per choice), `SessionOptions.solve_mode`, and the golden harness
`--solve-mode`.

Engine (`solve.solve_image(..., mode=)`), new functions only; the `full` path is unchanged:
- `full`: today.
- `fast`: the work image is binned 2 x 2 more (on top of `REDUCE`) and the whole solve runs on it; the detections
  are scaled back. Only when the binned long edge keeps at least `CF_MIN_EDGE` px, else full. The measured loss on
  the gold frames goes in the help.
- `coarse_fine` (`solve.solve_coarse_fine`):
  1. Bin the work image `CF_BIN` x `CF_BIN` (mean, `solve.bin_image`); detect at the smoothing scales / `CF_BIN`
     (`stars.detect_bg`, which also returns the background map); ASTAP (the same attempts and ladder, on the binned
     work image) gives the first WCS.
  2. Score the scales on the coarse detections as the full path does (`CF_SCORE_SHARE` = 0.75); a crude full-frame
     TAN-SIP fit (`refit` on the coarse stars, corners included) per agreeing scale; the lowest-RMS fit of 20+ stars
     (the full path's rule) is kept, with its scale.
  3. Full resolution, that scale only (`stars.refine`): a window (half-size 1.5 star widths, plus 3 smoothing
     sigmas of margin) at each of the `CF_BRIGHT` = 200 brightest compact coarse blobs and at every Hipparcos star
     to V 7.5 (`CF_CAT_MAG`, the faintest the refit matches) that the crude fit puts in the frame. The windows are
     cut as one stack per batch, smoothed, thresholded with the whole image's smoothed noise (`stars.smoothed_noise`,
     25 sample tiles) above the coarse background, labelled and measured like `detect` (centroid, flux, peak,
     pixel count; bincount sums). A window whose centre blob touches its edge is measured again twice as large
     (3 times at most); a blob seen in two windows is kept once.
  4. The existing verification (`_verify`) on those stars, starting from the crude fit: `refit(warm=rms)` runs only
     the full-frame rounds (the start already holds the corners), match radius from the crude fit's RMS.
  5. `sol.det` (what identify, the decision trail, the limiting magnitude and stacking read) = the full-resolution
     stars plus the other coarse blobs mapped to full pixels (`CF_DOWNSTREAM` = "merged"; "full" runs one
     full-resolution pass at the chosen scale instead: measured 2-3 s slower per frame and 3 name changes on gold 08
     against 1, so "merged" is kept).
  Quality metrics and glow read the photo themselves and are unchanged in every mode.
- Fallback to the full path, from the start (so a fallback frame's result is the full result exactly): the binned
  long edge is under `CF_MIN_EDGE` (1500 px, so photos under 3000 px always run full); fewer than 30 coarse
  detections; ASTAP fails on the binned copy; no crude fit holds `CF_MIN_MATCH` = 20 stars; or the fine fit has
  fewer than 20 stars or is not grade A or B (`CF_ACCEPT`: a grade C fit is weak or wrong, measured on frame 07).
  The cost of a fallback is the coarse pass and the ASTAP run on the binned copy.

Rejected while building (measured on frame 04, 14 Mpx, defocused):
- Windows at every coarse blob (all detections refined): 30 000 windows on a noisy frame, slower than `detect`.
- Merged window regions with ndimage per region: 53-73 s against 14 s full (Python overhead per region).
- Refining every agreeing scale: as slow as the full path (the 12 px scale's windows cover half the frame).
- Starting the fine refit cold from ASTAP's WCS: the refit's bright-star round lost the crude fit's quality and
  the result swung from grade A (129 stars) to B (50) with small window changes.
- Reusing the binned copy's ASTAP solution on a fallback: frame 02 then got another fit error (6.04 against
  8.31 px), so a fallback was no longer the full result.

## Acceptance
All 9 gold frames and examples/, each mode against the full run: solved, grade, matched stars (stated tolerance),
fit error, centre, names at 65+, golden bands (none red). Wall time per frame, serial and with the default pool.

## Results (measured 2026-12-15)
Serial (`ASTRO_ID_WORKERS=1`, quality on, machine shared with other golden runs), every field against `full`;
the table and the trade-offs are in docs/REFERENCE.md "Solve speed". Summary:
- `coarse_fine` ran its own path on gold 03, 04, 08 (the other large frames 02, 06, 07 fell back; all frames under
  3000 px run full): solve 8.4 to 3.1 s, 12.8 to 7.0 s, 12.3 to 4.2 s; same grade, centre and fit error; stars
  275 to 263, 148 to 127, 1774 to 1784; names at 65+ the same except NGC 129 lost on 08. Fallbacks are the full
  result exactly, 5-22 s slower. 14 frames: 239 s against 218 s; golden (4 workers) 96 s against 76 s,
  1 red (02, also red in `full` and on label-priority: the history's best is from another branch) and 2 amber
  (06 as in `full`; 03 Aldebaran 1.1 px against 1.0).
- `fast`: 177 s against 218 s; gold 04, 06, 07 no longer solve, Venus lost on 03, M31 lost on 08; golden 6 red.
- Neither faster mode is lossless on the gold set; `full` stays the default (the owner's scope change: a choice,
  full first).

## Subtasks
| # | What | Owner |
|---|---|---|
| 1 | merge label-priority (i18n page); version 0.12.0, PAGE_VERSION 2026-12-15.3 | main session |
| 2 | engine: `stars.detect_boxes`, `stars.refine`, `solve` modes, fallback | main session |
| 3 | plumbing: config, CLI, session, serve, page + panel select, 9 i18n bundles, golden `--solve-mode` | main session |
| 4 | measurements: 3 modes x 9 gold frames + examples, serial and pool | main session |
| 5 | tests, docs (USAGE, REFERENCE, DETAILS row, CONTRACT if needed) | main session |
| 6 | review | dev-notes-reviewer |

## Review
- dev-notes-reviewer, pass, 2026-12-15, attempt 1, whole change: full path and fallback are the base behaviour by reading, solve_mode reaches the workers, docs match the code and the measured numbers, no private data; 3 non-blocking doc suggestions (refine docstring pad 3 sigmas, REFERENCE speed-up 1.8 to 2.9x, golden report keys) applied.
