Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: per-photo decision trail (`steps`) and a folder clock suggestion (`folder_clock`)

Status: done 2026-12-14. Branch `round2-hunt2`. Builder: Claude (Opus).

Owner asks (2026-12-14):
- A. "I found 2 bright stars, then did plating, then A, then B, then C ... location was off or time was off, and I corrected"; then "these need to be debuggable". Each frame gets `steps`, an ordered list of at most ~12 objects `{"text", "stage", "data"}`. `stage` is one of detect, solve, time, site, correct or limit. `data` holds the exact numbers behind the sentence, so the JSON alone replays the decision. Under ~4 KB a frame, public-safe (no paths). The same lines go to the CLI log at INFO.
- B. Photos of one folder share a date and site, so the clock evidence of every frame (planet fits, Moon best-fit times) is combined into one weighted folder offset with an uncertainty and a count, robust to one bad fit. The solve's done summary returns it as `folder_clock`.

## Code read
- `pipeline.process` / `_frame_time` (frame assembly, warnings, INFO log).
- `solve.solve_with_astap`, `run_astap`, `pick_database`, `narrow_field_check`, `solve_image`; `Solution.attempts` are strings, and test doubles replace `solve_with_astap` with `lambda *a`.
- `identify.planet_best_fit` (`clear` guards), `PlanetFit`, `moon_best_fit_time` (1 min grid, no error estimate).
- `session.time_summary` and `run_session` (the done event).
- `facet/serve.time_fit`: the existing folder clock, the median of the frames' Moon `best_fit_delta_min`. The folder's earlier day-scale offset came from this. `folder_clock` reuses its idea (centre on the frames' own fits) and adds planet fits, weights and outlier rejection.

## Approach
- A: `Solution.trail` (structured records) next to the existing strings. `solve_with_astap` takes it as an optional 7th positional argument, so the existing doubles keep working. ASTAP attempts record fov, database, radius, downsample, tolerance, image size, elapsed_s and result. The narrow check records its counts. `lim_method` names how the limit was set. `PlanetFit` gains `pred_x`, `pred_y` and `guard` (the first `clear` guard that failed). A new module `astro_id/steps.py` builds the list: failed attempts are grouped into one step with a capped list.
- B: `session.folder_clock(results)`. Estimates come from clear planet fits (their own uncertainty) and Moon best fits (`MOON_FIT_UNCERTAINTY_MIN`). Stack copies, ambiguous planet fits and photos with a set time are left out. Centre = the plain median (a weighted median let one confident wrong fit set it). An estimate further than max(3 sigma, 3 x the scaled MAD, FOLDER_CLOCK_FLOOR_MIN) from the centre is rejected. Value = inverse-variance mean of the rest; uncertainty = max(formal, scatter / sqrt(n), FOLDER_CLOCK_FLOOR_MIN, the smallest kept fit's own); `confident` needs 2 photos (review attempt 1). Added to the done event as `folder_clock` (null without evidence).

## Subtasks
| # | Subtask | Files / symbols | Agent | Status |
|---|---|---|---|---|
| 1 | Structured solve and fit records | `solve.py`: `Solution.trail`, `lim_method`, `solve_with_astap`, `narrow_field_check`; `identify.py`: `PlanetFit.pred_x/pred_y/guard` | builder | done |
| 2 | `steps` builder, frame field, INFO log | `astro_id/steps.py`, `pipeline.process`, `empty_frame`, CONTRACT.md, contract stub | builder | done |
| 3 | `folder_clock` | `session.folder_clock`, `run_session` done event | builder | done |
| 4 | Synthetic tests, DETAILS rows | `tests/test_steps.py`, docs/DETAILS.md | builder | done |

Not in scope: the stopped-run summary in `facet/serve.py` (`_finish_stopped`) and the viewer, which are owned by the coordinator. `folder_clock` flows into `job.done` through `run_session` for a finished run.

## Review
Self-review only (no separate reviewer run yet). Nine test photos: 6-8 steps a frame, 1.4-2.8 KB; full suite 785 passed + the results-file test after `folder_clock` left `--json` (it must equal the results file).
- Reviewer, changes needed, 2026-12-14, attempt 1: extended-detection boost had no wide-frame or star-cloud/halo guard; folder_clock gave one photo a near-zero uncertainty.
- Reviewer, changes needed, 2026-12-14, attempt 2: code fixes accepted; DEBUG-WITH-AI.md had 4 claims the code did not back (fixed by lead: Milky Way row, daytime skip, false_rate, viewer slider).
- Reviewer, pass, 2026-12-14, attempt 3: DEBUG-WITH-AI.md matches the code; DSO boost and folder-clock fixes accepted at attempt 2.
