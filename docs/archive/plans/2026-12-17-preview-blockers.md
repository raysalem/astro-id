Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: preview blockers B-E6 (no photo time stays unconfirmed) and B-L2 solved-count half

Status: done 2026-12-17, review passed, pending the owner's test (no push). Branch `preview-blockers` (from 6caa11b, 0.12.11), worktree `astro-id-blockers`. Planner and executor: Claude (Opus, subagent briefed by the owner's session). Version 0.12.12, PAGE_VERSION 2026-12-17.6.

Brief: fix two bugs before the 0.13 preview. Never push, merge or open a PR.

## Big picture
1. Project: astro-id engine (`astro_id/pipeline.py`, `identify.py`, `steps.py`) and the standalone server (`astro_id/sources/local.py`, `astro_id/facet/serve.py`).
2. Task: (1) B-E6: a photo with no time of its own, in a folder whose `astro-id.json` states a `clock_offset`, is treated as having a confirmed time (PC clock). (2) B-L2 second half: the recents line says "solved 9 of 9" while step 3 says "6 / 9 solved" for the same folder.
3. Touches: `pipeline.process`, `identify.identify` (planet-fit overrule condition), `steps.time_steps` / `steps.build` (wording), `sources/local.py` (solved count), `serve.App.recent`, tests, version files, docs.
4. Unchanged: photos with an EXIF time or a set time; the planet date search (`planetdate`); the Facet (non-standalone) panel; the page's own step 3 count.
5. Nearby: `astro-id-integrate` and port 5011 are not touched.

## Code read (what is there today)
### B-E6
- `config.resolve`: `time_source` = "facet" with `--time`, else "config" when the folder file has `clock_offset` (the standalone page always saves one, `+0m`), else "exif".
- `pipeline.process`: with no EXIF time and no accepted planet date, `t_true = datetime.now()` but `time_source = fc.time_source` ("config") goes to `identify`, with `clock_default = (config and no override and offset 0)`.
- `identify`: `trust_horizon` needs "config"/"facet" (so the PC clock is trusted for horizon drops); `cap = EXIF_TIME_CAP` only when not "config"/"facet" (so bodies at the PC clock are not capped at candidate); planet-fit overrule allowed for "exif" or `clock_default`.
- `steps.time_steps`: the no-time step says "not capped, because the folder states a clock offset" when "config"; `steps.build` passes `fc.time_source` to `correct_steps`.
- ISSUES' proposed fix (pass "clock" to identify when there is no photo time) is right: "clock" is neither "config" nor "facet", so the cap applies and the horizon check is off. Also needed: the planet-fit overrule must accept "clock" (a PC clock is no more confirmed than an EXIF one: with no folder file the same photo got "exif" and could be overruled), and the steps wording.

### B-L2 solved count
- Recents (`serve.App.recent`) and the subfolder list (`LocalSource.subfolders`) count `_sidecars_beside_photos(folder)`: every `<photo>.astro-id.json` beside an existing file, whatever it holds.
- Step 3 (`index.html` `drawSolveBadge` / `rowInfo`): a photo is solved when the current run says so or, after a load, when `p.sky` is set; `p.sky` comes from `serve._saved_sky`, i.e. the sidecar (through the store index) holds an `astro-id` sky-label payload.
- A photo that did not solve is saved too: its sidecar holds only the status tag `plate-solve failed` (`sync.desired_tags`), and `sync.annotation_payload` gives it no payload. So recents counted the 3 failed photos as solved (9 of 9), step 3 did not (6 / 9). Also `_sidecars_beside_photos` counts sidecars beside photos a load does not list (a RAW of a RAW+JPG pair).

## Found while reading (changes the draft)
- B-L2: a failed photo is never written in standalone (`_row_saver`, R01), so "label file without sky labels" is not what made 9 of 9: the dev copies hold 9 label files with sky labels. The gap is a re-solve where a photo fails while an earlier solve's labels stay beside it: step 3 shows the run's row word, recents counted the file. So the count also leaves out photos whose latest solve failed (`App._failed_last`).

## Decision
- B-E6: when there is no photo time and no accepted planet date, `pipeline.process` passes `time_source="clock"` to `identify` (and no `clock_default`). `identify` treats "clock" as unconfirmed: cap 64 on the Sun, Moon and planets, no horizon drops, a clear planet fit may overrule it (as "exif"). Steps say "capped at candidate" for every no-time photo, and `correct_steps` gets "clock".
- B-L2: one definition, "solved" = the photo's sidecar holds astro-id's sky labels (the `astro-id` annotation payload, written only for a solved frame). It is what step 3's `p.sky` already uses. Recents and the subfolder list count it over the photos a load lists (`select_inputs`), through the store index when there is one (re-read only when a sidecar's stamp changed), else by reading the sidecar. Not "from the current settings": a changed time or site is shown separately (R2-03 note), and a stale solve is still a solve.

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | B-E6 engine: "clock" to identify; overrule accepts "clock"; steps wording; regression test | `pipeline.process`, `identify.identify`, `steps.time_steps`, `steps.build`, `tests/test_steps.py` or new | Claude | none | done | whole change |
| 2 | B-L2: `solved_beside_photos(folder, store)` in `sources/local.py`; recents and subfolders use it; tests | `sources/local.py`, `serve.App.recent`, `tests/test_round2_standalone.py` | Claude | none | done | whole change |
| 3 | Version 0.12.12 / PAGE_VERSION 2026-12-17.6; DETAILS row; ISSUES B-E6 and B-L2 closed with evidence | version files, docs | Claude | 1-2 | done | whole change |
| 4 | pytest, 4 node suites, check_docs, golden on a copy (`golden-blk`) | none | Claude | 1-3 | done | whole change |

## Results
- New tests fail on the old code and pass now: `tests/test_no_time_clock.py` 5 (old: 3 of 25 objects dropped by the horizon at a PC clock 60 days off with +0m and a site, Moon 34 vs 43, step "not capped"); `test_B_L2_*` 3 (old counts: 4 for 1 label file with sky labels; recents and subfolder 3 vs step 3's 2 after a re-solve with one failure).
- pytest: 919 passed, 4 skipped (591 s; the add-on port test did not time out this time). Node: bridge 45, panel 55, panel-local 78, i18n 12, all pass. check_docs 0 problems; dev-notes check 0 errors (7 old line-limit warnings). No new UI strings.
- Golden on a copy (`golden-blk`): 0 red, 2 amber (05 Betelgeuse pos 8.1 vs best 7.8; 06 Hyades open gap), the baseline. Gold 02 (no own time) green: its date comes from the planets, so B-E6 does not touch it.
- Open for the owner: a photo whose latest solve failed keeps an earlier solve's labels in its label file (its viewer can draw them while step 3 says "not solved"); Facet mode removes them, standalone does not write a failed photo.

## Review of the whole change
- Reviewer (dev-notes-reviewer), pass, 2026-12-17, attempt 1, whole change: B-E6 "clock" source and B-L2 shared solved count correct (identify has one caller; keys consistent on Windows; step 3 and the server use the same payload test); tests fail on the old code; docs and version consistent; 56 targeted tests pass, dev-notes check 0 errors. Suggestions taken: a DETAILS gotcha on the kept run being trusted until the next run and on the cost of `api/recent`. Not taken: caching the failed set by run-file mtime (not needed at night-folder scale); a server-versus-page agreement test in node (the Python test mirrors `rowInfo` / `drawSolveBadge` and says so).
