Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: step 2 Time as a small table (camera, your correction, sky fine-tune, used)

Status: done 2026-12-16, pending the owner's test (no push). Branch `time-table` (from `integrate` at d726ed1, 0.12.3), worktree `astro-id-timetable`. Planner and executor: Claude (Opus, owner-briefed subagent). Version 0.12.5 (0.12.4 is taken by another branch), PAGE_VERSION 2026-12-16.3.

Owner (Ray, 2026-12-16), on step 2 "Time" after reading the offset help and the "Camera clock now / Compute offset" block: "what does this mean ... three ways: the camera time stamp, user correction and then your fine tune. either use offset, absolute time but not both! or create a little table showing all items".

## Big picture
1. Project: astro-id panel page (`astro_id/facet/static/index.html`), same page in standalone and in the Facet panel.
2. Task: step 2 shows one 4-row table for the folder's reference photo (first by camera time): Camera says, Your correction (one input, switch Real time / Offset), Sky fine-tune (Auto) with Use, Used. The camera-clock-now method moves behind a small link.
3. Touches: `index.html` (step 2 markup, step 2 script, help popup text), `bridge.js` (pure time helpers), `static/i18n/*.json` (9 bundles), version files, Node tests, docs.
4. Unchanged: engine, `astro-id.json` (`clock_offset` only; the switch position is page state, default Real time), Auto from `serve.time_fit` / `session.folder_clock`, every save path (`opts()`, `autosave`, `timeFieldsOk`, the `#offset` change listener).
5. Nearby: `astro-id-dsoconf` (another agent) and `integrate` (owner's test on :5011) are not touched.

## Code read
- `#offset` is the single source of `clock_offset`: `opts()`, `drawTime`, `drawSetupLine`, `timeFieldsOk`/`goodOffset` (T03), the `change` listener (R2-03 running-solve guard, "time changed" warning, `autosave`), `loaded()` fills it, `resetForLoad` clears it.
- `drawAuto` fills `#autoInfo`/`#autoRow`/`#autoApply` and `#belowHint` from `timeFit` (`serve.time_fit`: `offset` = base + delta, `delta_min`, `spread_min`, `tolerance_min`, `pinned_by` English, `files`, `sky_below`). `timeFit` is cleared when the offset changes after a solve.
- `camCompute` uses `B.offsetFromClocks(Date.now(), camNow)`; T04 guard.
- Photo rows carry `date_taken` (local source: EXIF `YYYY:MM:DD HH:MM:SS`; Facet: its own date, `date_manually_set` when typed in Facet, then the engine uses that time and ignores the offset).
- `format_offset` (Python) and `offsetFromClocks` (JS) write the same spelling; `offsetMinutes` reads `parse_offset` spellings.
- i18n test: every en key used, markup English equals en.json, all bundles same keys and placeholders.

## Rule as built
- Reference photo = the photo with the earliest camera time (`date_taken`, skipping `date_manually_set`), named under the table. Wall-clock arithmetic (no timezone), to the minute, as the engine adds the offset to the EXIF time before the timezone is applied.
- Real time mode: the datetime-local is editable; offset = real - camera (`B.offsetFromReal`), written into `#offset` and sent through its existing change path. Empty real time = offset empty (camera right). Offset mode: `#offset` editable as before; the real time is shown read-only (`B.realFromOffset`). No reference photo with a camera time: Real time is disabled and Offset is used.
- Auto row: fine-tune = Auto's offset minus the current correction, with ±spread, the bodies and the photo count; Use applies Auto's offset and tolerance (existing `autoApply`). None yet: "needs the Moon or a bright planet on its disc in a solved photo".
- Used = camera + correction (bold).
- "Don't know the real time? Read the camera's clock now" opens the existing camNow/Compute fields; Compute fills the offset and switches to Offset mode.

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | Time helpers | `bridge.js`: `cameraMinutes`, `formatOffsetMin`, `offsetFromReal`, `realFromOffset` (`offsetFromClocks` reuses the formatter) | Claude | none | done | whole change |
| 2 | Step 2 markup and script: table, switch, Auto row, camera-clock link; long help dropped | `index.html`: step 2 markup, `refPhoto`, `drawClock`, `setCorrMode`, `drawAuto`, `camCompute`, help popup | Claude | 1 | done | whole change |
| 3 | Strings: en.json only, listed in `docs/i18n-pending.md`; removed keys out of all 9 (owner mid-task: translate once per release) | `static/i18n/*.json`, `docs/i18n-pending.md`, `tests/js/i18n.test.js` | Claude | 2 | done | whole change |
| 4 | Node tests | `tests/js/panel.test.js` (6 "time table" tests), `panel-local.test.js` (markup test) | Claude | 1-3 | done | whole change |
| 5 | Version 0.12.5, PAGE_VERSION 2026-12-16.3; DETAILS decision; USAGE | version files, docs | Claude | 1-4 | done | whole change |
| 6 | GUI check on :5013 with a copy of the test data, 1480 and 390 px, en and ja | gui-tester | gui-tester | 1-5 | done | gui-tester |

## Change during the task
Owner (2026-12-16, mid-task): "don't worry about languages till we release, save that as a note, so we can do it once and ensure high quality." New and changed strings are in en.json only; `docs/i18n-pending.md` lists them; the i18n test allows a missing key in a non-English bundle only when listed there as new. `t()` already fell back to English (`entry()`), so no code change there. The 8 other bundles keep their old text for the 3 changed keys (listed as changed).

## Results
- Node: bridge 45, panel 54 (6 new "time table" tests), panel-local 74, i18n 12 (1 new pending test). pytest 886 passed, 4 skipped. check_docs 0 problems; dev-notes check 0 errors (7 old line-limit warnings).
- GUI (gui-tester, :5013 on a copy of the test data, astro-id-0.12.5-0888605): flows real time, offset, bad offset, camera clock, help pass at 1480 and 390 px in English and Japanese; no console errors. The fine-tune row was checked with a stubbed time fit (no full-size Moon photo with EXIF in the test data). Fixed after it: the Real time box (`datetime-local`) was not themed (white in dark mode, about 4 px taller); it now shares the text-input style.
- Left as is: with an unreadable offset typed, the read-only value and Used keep the last valid offset next to the red error (the T03 rule: the last valid value stands); at 390 px the step 2 badge cuts "Auto has a suggestion" (an older badge, the table row shows it).
- Open for the owner: "Solve from: JPG / RAW" sits between the intro sentence and the table (taste; not moved).

## Review of the whole change
- Reviewer (Claude, dev-notes-reviewer), pass, 2026-12-16, attempt 1, whole change: wall-clock arithmetic matches timeutil.format_offset; the #offset change path (R2-03 guard, goodOffset, autosave) and Facet mode are intact; removed i18n keys are gone from 9 bundles and not referenced; node suites 45/54/74/12 pass; dev-notes check 0 errors; check_docs 0 problems. Suggestions taken: a USAGE line on clearing the Real time box. Not taken: dropping the `typeof drawClock` guard in `drawTime` (the Node timePanel test evaluates drawTime alone).
