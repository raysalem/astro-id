Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: one grade per place (cull grade only in Culling, solve check only in Debug notes), counts say their cut

Status: done 2026-12-17, pending the owner's test (no push). Branch `grade-labels` (from `integrate` at 73c01c8, 0.12.6), worktree `astro-id-grades`. Planner and executor: Claude (Opus, owner-briefed subagent). Version 0.12.7, PAGE_VERSION 2026-12-17.1.

Owner (Ray, 2026-12-17): "call grading cull grade and/or remove? i.e. 07 gets a C but 02 gets a C too. also for identification after plating, counts need to specify at what confidence. is it always 65?"

## Big picture
1. Project: astro-id panel page (`astro_id/facet/static/index.html`) and its server (`astro_id/facet/serve.py`), same page standalone and in Facet.
2. Task: two different A/B/C grades were both labelled "Grade". Show each in one place under its own name, and make the name counts say the confidence they count at.
3. Touches: `index.html` (step 3 rows, step 4 results, viewer meta, Debug notes, Log, Culling table, help), `serve.py` (`sky_summary`, default cut), `export.py` (info box), `static/i18n/*.json`, `docs/i18n-pending.md`, tests, version files, docs.
4. Unchanged: the engine and the annotation payload (its `legend` keeps "ASTAP grade A", ANNOTATIONS.md contract), `review_rows` API fields, culling rules, the viewer's own "Only names at confidence" slider (a display filter that already shows its value).
5. Nearby: `astro-id-integrate` (owner's test on :5011) is not touched.

## Code read (what is there today)
Two grades:
- **Solve grade** = frame `grade` (pipeline/steps: matched stars and fit; a narrow field gets C even when right). Shown in: step 3 rows while a run is live (`rowInfo` -> `row.grade` from `serve.review_rows`), step 4 results "Grade" column (`review_rows`), viewer meta (`calibration.grade`, `viewer.grade`), Debug notes row labelled `col.grade`, step 3 Log line (`log.photo` "grade {grade}"), Export's info box (payload `legend` "ASTAP grade A").
- **Quality (cull) grade** = payload `quality.grade` (`quality.grade()`: star size, elongation, star count). Shown in: step 3 rows after a reload (`p.sky.grade` from `sky_summary`), Culling table "Grade".
- So the step 3 "Grade" column showed the solve grade during a run and the quality grade after a reload, and the viewer showed the solve grade: this is ISSUES B-L2's grade half (viewer C vs list B on photo 06). Confirmed by code; closed by this change.

Counts (step 3 Stars / Constellations / Moon & planets / Deep sky / Names): `serve.sky_summary(payload, cut)` counts items with `score >= cut`. Callers: `_row_saver` (live run, `job.min_confidence` = step 4 slider value sent with the solve) and `_saved_sky` (reload, the folder's `astro-id.json` `min_confidence`, written by autosave when the step 4 slider changes).

### Answer to "is it always 65?"
No, but the page said so. The counts used the step 4 cut ("Save object tags at confidence >=", `min_confidence`) as it was when the run started, or as saved in the folder on reload; 65 only when nothing was set. But: (a) the column tooltips always said "at confidence 65+"; (b) moving the step 4 slider did not recount the rows already drawn, so live rows and reloaded rows could count at different cuts. Every 65 that touches counting:
- `serve.sky_summary`: default `cut=65` and `cut = 65 if cut is None` (folder with no `min_confidence`).
- `serve.Job.min_confidence = 65`; `int(... or 65)` in `api/session` options, job restore and run restore (also turns a cut of 0 into 65: a bug).
- `index.html` `#saveScore` default 65 (the step 4 slider); en.json `col.*_tip` "at confidence 65+" (5 keys).
- Not counting but related: `sync.SyncContext.min_confidence = 65`, CLI `--min-confidence` default 65 (CLI and facet CLI), `annotations.SCORE` default 65 (viewer slider), `confidence.LIKELY` / `export.LIKELY` 65 (tier colours and the "likely 65-79" key; a tier, not a cut).

## Decision (owner-briefed, see DETAILS)
1. Solve grade out of the list, results, viewer meta and Log. It stays only in Debug notes, labelled "Solve check" with matched stars and fit error. Export's info box drops "grade X" (export strips it from the legend line when drawing; the stored payload legend is unchanged, so no contract change); the viewer meta tooltip (legend) drops it the same way.
2. Quality grade is shown only in Culling, header "Cull grade". Not needed in the results list: the step 3 Grade column is removed. Help terms describe the cull grade only.
3. Counts recount on the page at the step 4 cut, live: `sky_summary` adds `cut` and `scores` (item scores by kind); the page counts `scores >= saveCut()` and falls back to `by_kind`. A note above the table says "Counts are names at confidence ≥ {n}, the cut saved with this folder (min_confidence in astro-id.json)." (first wording "(set in step 4)" changed after the GUI check: the step 3 list only shows in standalone, where the save slider's Results step is hidden); column tooltips carry {n}. Server-side default cut: one constant `DEFAULT_MIN_CONFIDENCE = 65`, read with `_confidence` so 0 stays 0.

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | Server: `sky_summary` `cut`+`scores`, no quality grade; `DEFAULT_MIN_CONFIDENCE`, `_cut()` for the `or 65` sites; export info box without grade (`legend_no_grade`) | `serve.py`, `export.py`, `annotations.py` | Claude | none | done | whole change |
| 2 | Page: drop Grade from step 3 rows, step 4 results, viewer meta, Log; Debug notes "Solve check"; Culling "Cull grade"; count note and tooltips at the step 4 cut, recount on slider input | `index.html`: `rowInfo`, `drawRows`, `SORT_KEYS`, `drawResults`, `drawViewer` meta, `drawCalibration`, log line, `#cull` head, `saveScore` oninput | Claude | 1 | done | whole change |
| 3 | Strings: en.json only; removed keys out of all 9; `docs/i18n-pending.md` | `static/i18n/*.json` | Claude | 2 | done | whole change |
| 4 | Tests: Node (no solve grade in list/viewer meta, Cull grade label, counts at the cut, 80 changes counts and header), Python (`sky_summary` scores/cut, default cut, 0 kept, export legend) | `tests/js/panel*.test.js`, `tests/test_local_serve.py`, export test | Claude | 1-3 | done | whole change |
| 5 | Version 0.12.7 / PAGE_VERSION 2026-12-17.1; DETAILS decision; ISSUES B-L2; USAGE/REFERENCE | docs, version files | Claude | 1-4 | done | whole change |
| 6 | GUI check on :5013 with a copy of the test data, 1480 and 390 px, English | gui-tester | gui-tester | 1-5 | done | gui-tester |

## Results
- Node: bridge 45, panel 54, panel-local 77 (3 new: "grade labels" x2, "count cut"), i18n 12. pytest 905 passed, 4 skipped (2 new in test_local_serve). check_docs 0 problems; dev-notes check 0 errors (7 old line-limit warnings).
- GUI (gui-tester, :5013 on a copy of the test data, astro-id-0.12.7-b0bd647, 1480/390 plus 1180, 2950 and dark): no Grade column in step 3 or step 4; note and header tooltips at 65 and 80; 80 lowers counts (02: 2 -> 0, 06: 13 -> 7, 07: 9 -> 2), back to 65 restores them; viewer meta and tooltip have no grade; Debug notes "Solve check"; Culling header "Cull grade" (filled table checked on another folder); help term "Cull grade"; columns aligned in every row variant; no console errors.
- Fixed after it: the note said "(set in step 4)" but standalone hides the Results step that holds the slider: reworded to name the folder's saved cut; the results skeleton row's colspan 6 -> 5; docs/FEATURES.md step 5 no longer lists grade (reviewer).
- Left as is (open for the owner): standalone has no visible control for the save cut (`min_confidence` in astro-id.json, 65); the engine's step text in Debug notes still says "grade C" (engine wording, decision trail, CONTRACT `steps`); Culling stays empty on a folder reopened from saved results and Re-cull answers "solve first" (older behaviour, not this change); the viewer meta counts at the viewer's own slider (75 in the test folder), not the save cut.

## Review of the whole change
- Reviewer (Claude, dev-notes-reviewer), changes needed, 2026-12-17, attempt 1, whole change: code, tests and checks pass (188 JS, 43 py, docs 0, dev-notes 0 errors); one finding, stale "grade" in docs/FEATURES.md:87. Fixed in the follow-up commit with the GUI findings (note wording, skeleton colspan).
- Reviewer (Claude, dev-notes-reviewer), pass, 2026-12-17, attempt 2, whole change: attempt 1's FEATURES finding fixed; the count note names the folder's saved cut, skeleton colspan 5, en.json and i18n-pending agree; node 89 pass, check_docs 0, dev-notes 0 errors. Suggestion taken: DETAILS says the slider is hidden in standalone. Not taken: rewording the note for the Facet panel (the step 3 list shows only in standalone).
