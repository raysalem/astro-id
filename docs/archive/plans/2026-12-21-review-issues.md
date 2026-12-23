Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: the open GitHub issues (#3 to #17)

Goal: fix the 15 issues opened on 2026-12-21. Branch: `github-issues` (from `dev` with `shared-core` merged, 6c7a915). Planner: Claude. Started 2026-12-21. Status: done, waiting for the owner's test. Not pushed.

## Big picture
1. Project: astro-id, plate solving and naming of sky photos.
2. Task: 12 bugs and 3 requests from an independent review of 0.13.3 and from the first program that uses it as a library.
3. Touches: `core/` (solve, image, data, api), photo input, time rules, drawing, the Moon, the command line, the Facet lifeline.
4. Nearby: `2026-12-21-shared-core.md` (merged first, owner 2026-12-21), B-T1 (add-on tests leave processes).
5. Risk: a changed result on photos that solve today. The examples and the gold photos must keep their results.

## Code read
Navigation: text search. The issues name 0.13.3 files; after the shared core most of that code is in `astro_id/core/`.
A program that patches `solve.run_astap` calls it with the old arguments: new ones are passed only when they are used.

## Subtasks (owner: Claude)
| # | Issue | Change | Status | Review |
|---|---|---|---|---|
| 1 | #7, #16 | `core.image.open_image` (size limit lifted only while opening), `eight_bit` for 16-bit, 32-bit and float files | done | pass |
| 2 | #9, #11 | coordinates are the stored pixels; RAW decoded unrotated; drawn copies, the payload for Facet and the Moon's "up" are turned | done | pass |
| 3 | #15 | a time from EXIF tag 306 is unconfirmed | done | pass |
| 4 | #3, #10 | working address first; checked, uniquely named downloads; a damaged file is fetched again | done | pass |
| 5 | #5, #13 | `ASTRO_ID_OFFLINE` / `--offline`; the library uploads only when asked | done | pass |
| 6 | #4, #6, #8, #12 | time limit, cancel, start position, bytes; black photos stop early; chance test on wide fields; plain temp path and exit codes | done | pass |
| 7 | #14 | the worker watches its keeper | done | pass |
| 8 | #17 | `--site -33.8,151` | done | pass |

## Decisions
- #8: a chance test and no cap on the fit error. Measured on 5 example and 9 gold photos: 53 random plates that passed before score 10^-2.7 at best; correct plates score 10^-5.8 to 10^-300. A correct gold plate has a fit error of 9.5 px, inside the 8 to 20 px of the wrong ones, so a cap would cost a correct result. Limit: 10^-5.
- #6: on a photo whose brightest 0.1 % stay below level 20, a source must rise 7 times the pixel noise. A fixed level alone (first version) let noise of sigma 2 and more through at camera size (review, 2026-12-21); a noise estimate over the whole frame called a dark field full of stars noise. Noise above sigma 5 still reaches ASTAP: such a frame is not dark.
- #11: a coordinate is a stored pixel (EXIF Orientation not applied), as the solver and the panel already use it. Pictures made for looking at are turned with their labels, and so is the payload for Facet, which shows photos upright (found while checking this plan; the first version wrongly said Facet uses stored pixels).
- #4: a stopped solve is an unsolved `Solution` with a reason, never an exception, like every other failure.

## Review of the whole change
- Attempt 1 (2026-12-21, two independent reviewers): changes needed. Edit time still used as the camera's time on the page (#15), cached thumbnails of portrait RAW files (#9), noisy black frames (#6), time limit during an upload (#4). All fixed, with tests. The chance limit keeps its small margin (10^-5 against 10^-5.8): a right plate just below it goes on to the narrow-field check.
- Attempt 2 (2026-12-21): changes needed. `App.photo_row` dropped `edit_time`, so the page never saw it (#15): fixed, tested over HTTP. The dark-photo rule was not in DETAILS: added. Black frames with noise cut off below zero can still reach ASTAP: kept as a known limit (DETAILS, Gotchas).
- Attempt 3 (2026-12-21, cf3b09b): pass.
- Page test (2026-12-21, cff150a, headless browser, 7 photos): all steps pass. It found the edit time shown as the photo's time in the list, the viewer header, the info line and the label legend, and a "clock is wrong" banner for it: fixed (#15).

- Attempt 4 (2026-12-21, 9d027e6): changes needed. A planet fit still blamed the camera clock, a sky-dated photo contradicted itself, labeled and stack copies and the sort still used the edit time. Plan changed: one rule (`capture.is_edit_time`) instead of a check in each place; all readers of a frame's time were listed and moved to it.

- Attempt 5 (2026-12-21, 671a7ac): changes needed. The Moon fit and the fine details still judged the clock by an edit time. Now such a frame gets no `time_flag` and no `best_fit_delta_min` at the source, and its saved notes carry `edit_time`, which the page reads.

- Attempt 6 (2026-12-21, 124c4e8): one line. The Time tab's sky check still compared a planet fit with the edit time: fixed; it was the last reader of `planet_fit` in the page. Page test on 124c4e8: 10 of 10 checks pass.
- Attempt 7 (2026-12-21, 0158b12): pass, for the last line and for the whole change.

## Open for the next dev
- Seen in the page test, older than this change: "photos from 2 nights" counts nights from the uncorrected camera clock; "open in another tab" stays up after the tab works again; a black photo shows three different star counts (list, Solver notes, Culling); a solve that ran out of memory is explained as "did not match the catalogue".
- Only one Hipparcos address works (Harvard); the original at CDS answers 404 since 2026-12.
- Run the test suite in at most three parts with `OPENBLAS_NUM_THREADS=2`: ten at once used up the memory and the disk of a 64 GB PC.
