Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: tiered debug notes (what happened, steps, fine details)

Status: done 2026-12-17, pending the owner's test (no push). Branch `debug-tiers` (from `integrate` at 73c01c8, 0.12.6), worktree `astro-id-debugtiers`. Planner and executor: Claude (Opus, owner-briefed subagent). Version 0.12.8 (0.12.7 is taken by the `grades` branch), PAGE_VERSION 2026-12-17.2.

Owner (Ray, 2026-12-17), on the viewer's "Copy debug info" blob and Debug notes: "the debug should be tiered, easy to read, more detail, then fine details". Two reviews (Fable, Gemini) of a 0.9.0 blob for photo 02 agreed on the design below.

## Big picture
1. Project: astro-id engine (`astro_id/steps.py`, `pipeline.py`, `session.py`), the panel server (`facet/serve.py`, `facet/sync.py`) and the viewer (`facet/static/index.html`).
2. Task: every frame carries a plain tier 1 (verdict, summary, cause, next step, solve check), its steps carry a level (ok, note, problem), and the copied blob and the viewer's Debug notes show three tiers: What happened, Steps, Fine details.
3. Unchanged: identification, scores, tags, the existing `calibration` keys and shape (`sync.calibration`, `drawCalibration`), the planet date search. Golden bands stay 0 red / 2 amber.
4. Nearby: `astro-id-grades` (another agent) relabels the solve grade "Solve check" in the Debug notes table and removes it from the list. This change keeps that table (moved under Fine details) and names its own tier 1 line `solve_check`; the two meet in `drawCalibration` and in `en.json` `debug.*` keys.

## Code read
- `steps.build()` returns the steps; `pipeline.process` stores them as `fr["steps"]`; `sync.calibration` copies `CALIBRATION_KEYS` plus `warnings` into the sidecar payload; `serve` returns it from `api/local/view` (solved) and in the solve row (`row["calibration"]`, not solved); `drawCalibration` renders it and `debugInfo` copies `{about, version, photo, calibration}`.
- `time_source` "config" means two things: `config.resolve` sets it when a `clock_offset` is stated (the standalone page always saves `+0m`), and `pipeline._frame_time` stores it unchanged on a photo with no EXIF time, which then runs at the PC clock (`datetime.now()`). `session.preview_one` leaves it `None` with no EXIF time. Code is the truth: `identify` lifts the unconfirmed-clock cap and trusts the horizon for "config" even when the time is the PC clock, so the step text "capped at candidate" is wrong in that case (new ISSUES entry; engine left as is: the owner's "engine output must not change").
- Grades (`solve.grade_for`): A 100+ stars and fit error 1 px or less, B 30+ and 2 px, C otherwise (6+ stars), and C from the narrow-field rule (3+ catalogue stars to V 11 on detections, false-accept under 1 %).
- Sun, Moon and planets: `identify.PLANETS`, `body_positions`, `project`, `in_frame`.

## Design as built
- `time_source` gets a new value `"clock"`: no photo time (no EXIF, none set) and the PC clock was used. Set in `pipeline._frame_time` and `session.preview_one`. "config" now means only "EXIF time plus a stated clock offset". Readers accept old sidecars: "config" with no `true_time` is read as "clock". `identify` still receives `FrameConfig.time_source` (unchanged behaviour).
- New frame keys (also copied into `calibration`): `verdict` (`named` | `solved_nothing_named` | `not_solved` | `failed`), `summary`, `cause_code`, `cause`, `next_step`, `solve_trust` (`trustworthy` | `weak_but_checked` | `doubtful`), `solve_check`, `assumed_time`, `made_by` (engine version). Built by `steps.explain(fr)` from the frame dict only, so the server can explain an old sidecar too.
- Each step gets `level`; the no-time step moves to stage `time`; the failed-attempt ladder before a solve is marked normal; the final `limit` step carries `bodies_considered` (Sun, Moon, each planet: named, in the field below 65, or not in the field at the assumed time with its distance).
- `steps.debug_info(cal, version)` builds the blob: `about` (two sentences, read `what_happened` first), `what_happened`, `steps` (stage, level, text), `fine_details` (solve facts with renamed keys `stars_matched`, `fit_error_px`, `faintest_star_mag`, one `field_deg`, each step's data with nulls and `more: 0` dropped, the full attempts list, warnings that no step already says). Version-aware: notes from an older engine get "solve it again" as the next step when nothing was named. Kept under about 4 KB.
- The server adds `debug` (that blob) beside `calibration`; the viewer shows tier 1 open, Steps and Fine details as folds, and copies `debug` with the page version and the photo name.

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | `time_source` "clock" at the source, readers accept "config" | `pipeline._frame_time`, `session.preview_one`, `steps` | Claude | none | done | whole change |
| 2 | Levels, plain step text, bodies considered, tier 1 (`explain`), blob (`debug_info`) | `steps.py`, `pipeline.process`, `sync.CALIBRATION_KEYS` | Claude | 1 | done | whole change |
| 3 | Server `debug` beside `calibration` | `serve.py` view and solve row | Claude | 2 | done | whole change |
| 4 | Viewer three tiers, copy | `index.html` `drawCalibration`, `debugInfo`; `en.json`; `docs/i18n-pending.md` | Claude | 3 | done | whole change |
| 5 | Tests | `tests/test_steps.py`, Node panel tests | Claude | 1-4 | done | whole change |
| 6 | Docs: CONTRACT, ANNOTATIONS, DEBUG-WITH-AI, DETAILS decision, ISSUES, USAGE, version 0.12.8 | docs | Claude | 1-5 | done | whole change |
| 7 | Real photos: 9 gold frames + a non-sky image, golden bands | scratch copy | Claude | 1-6 | done | whole change |
| 8 | GUI check on :5014 with a fresh copy of the test data, 02, 06, 09 at 1480 and 390 px | gui-tester | gui-tester | 1-7 | done | gui-tester |
| 9 | Independent review | dev-notes-reviewer | reviewer | 1-8 | done | n/a |

## Results
- Golden (scratch copy of the 9 gold frames): 0 red, 2 amber (05 Betelgeuse position 8.1 vs best 7.8; 06 Hyades open gap), as before. Compact blob 3.7 to 4.7 KB; a non-sky image gives `not_solved` with the solver's own hint as the cause.
- pytest 909 passed, 4 skipped (after the review fixes); Node bridge 45, panel 55 (1 new tiers test), panel-local 74, i18n 12. check_docs 0 problems; dev-notes check 0 errors (7 old line-limit warnings).
- GUI (gui-tester, :5014 on a fresh copy of the test data, astro-id-0.12.8-b713fd3, sky tests re-solved, all sidecars `made_by` 0.12.8): 02, 06, 09 at 1480 and 390 px, light and dark: tier 1 open, Steps and Fine details folds, Copy debug info keys in order, version and photo right, no overflow, no console errors. Fixed after it: the `note` badge took the page's `.note` callout style (classes now `lv-ok`, `lv-note`, `lv-problem`); the Fine details "Field" row was empty for a `[w, h]` field (pre-existing); a space between badge and stage for copied text; "Nothing went wrong" says when the match is weak; the disc-like brightest source is no longer called "likely a planet". Left: the light-theme `note` orange is 4.45:1 on small text (theme colour `--review`, used across the page).
- Merge with `astro-id-grades`: expected conflicts only in the version files, PAGE_VERSION, `docs/i18n-pending.md` (both append a section) and the `drawCalibration(d.calibration...)` call in `drawLabels` (one line beside the grades branch's `vMeta` change). Its "Solve check" table row now sits in Fine details; tier 1 also says "Solve check: ..." in words. Settle the wording at merge.

## Review of the whole change
- Reviewer (Claude, dev-notes-reviewer), changes needed, 2026-12-17, attempt 1: a solved-then-crashed frame read as an empty field; old notes claimed no body was in the field without the data; an empty field was a `problem` step while tier 1 said nothing to fix. All three fixed with a test (`test_review_crash_after_solve_old_notes_without_bodies_and_an_empty_field`).
- Reviewer (Claude, dev-notes-reviewer), pass, 2026-12-17, attempt 2, whole change at 095fda6: crash after solve is failed, old notes say "could not be checked", empty field is a note; tests, Node and dev-notes check green. Not taken: a `doubtful` grade (neither A, B nor C, rare) also gets the "weak but checked" wording in the "nothing went wrong" cause.
- GUI recheck (gui-tester, astro-id-0.12.8-095fda6, 02, 06, 09 at 1480 and 390 light, 1480 dark): the badge, Field row, badge spacing, cause wording, overflow and copy checks pass; no console errors. After it: the weak-match cause says "(see the solve check)" instead of repeating "positions may be a little off". Not exercised: the red `problem` badge in a real photo (no such step in the test folder; covered by the Node test).
