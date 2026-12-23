Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: viewer panel (one label list, hide panel, info on photo, solver notes)

Status: done 2026-12-18 pending the owner's test (no push). Branch `viewer-panel` (worktree `astro-id-viewer`, from 0.12.14). Planner and executor: Claude (Opus, owner-briefed subagent). Never pushed or merged without the owner.

Owner's words (2026-12-18):
- "combine groups and priority into one group, able to click and pick priority. keep text as 'Label priority Drag to reorder'. let the side panel disappear"
- "also overlay location/time/plate and so on, during viewing" / "[let it hide] too"
- "also debug notes go the side panel too. can call it solver notes"
- "also able to resolve a single photo / see photo 07 notes"
- "so we should have plating accuracy at the top then a confidence scroll bar for annotation"
- step 2 Auto row on folder sky tests: "this makes no sense again: '0 min ±117, from Jupiter on 1 photo That matches your correction. Applied and saved. Plate solve again so the Moon and planets use it. How'"

## Big picture
1. Project: astro-id standalone viewer (`#sv`) and the Facet panel step 5 (`#s5`), both in `astro_id/facet/static/index.html`.
2. Task: (1) one "Label priority" list whose rows carry the show/hide tick (viewer and Facet panel); (2) a Hide panel / Show panel button and the P key; (3) an info box on the photo (time, location, plate, solve check, camera) with an "Info on photo" tick and the I key; (4) Debug notes move into the side panel and are called Solver notes.
3. Touches: `index.html` (markup, CSS, prio code, `drawGroups`, `drawSky`, viewer keys, `drawCalibration`), `static/i18n/en.json`, `docs/i18n-pending.md`, Node tests, version files, GUIDE, DEBUG-WITH-AI, DETAILS.
4. Nearby: `astro-id-integrate` (port 5011) is the owner's preview; not touched. No server field is added: the box reads the saved calibration, the server's debug tiers and the photo list.
5. Risk: a checkbox inside a draggable row (click must toggle, not drag); the side panel's width for the solver notes; the box must stay out of Export (it is HTML over the photo, not in the SVG).

## Code read
Navigation: text search (no language server here).
- `prioHtml(defs, view, note)` drew a header and an `<ol>` of drag rows; `drawGroups` drew the ticks into `#vGroups` (`data-vg`, Stick figures `#vLines` under Constellations, `starMagMenu` under Stars) with a delegated change listener; `drawSky` drew `#skyGroups` (`data-g`, `x.default` as the default tick) with per-input handlers. `prioDrag` ignored only buttons.
- Viewer keys: one `document` keydown listener (Esc, arrows; ignores INPUT/SELECT/TEXTAREA except Esc).
- Info data: `api/local/view` returns `calibration` (sync.CALIBRATION_KEYS: true_time, time_source, center_ra_deg, center_dec_deg, fov_deg, grade, solve_trust, assumed_time, steps with the site step's `site_set`, lat, lon) and `debug` (steps.debug_info: `fine_details.time.time_used` and `time_source`, with config-without-time read as clock; `what_happened.solve_trust`). The photo list carries `focal_mm`, `f`, `iso`, `exposure_s` (no camera model: that line shows the shot settings only). Site names come from the folder setup (`folders[*].site.name`), matched to the solve's site by position.
- Storage: `CAN_STORE` (standalone only), localStorage in try/catch like `AstroI18n.saveChoice`.

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | One list: ticks in the priority rows, legend "Label priority" + "Drag to reorder"; drag ignores input/select/label; dimmed unticked rows | `prioHtml`, `prioDrag`, `prioKey`, `prioRender`, `drawGroups`, `drawSky`, CSS `.prio` | Claude | none | done | whole-change review |
| 2 | Hide/Show panel button, P key, remembered | `#vPanelBtn`, `setPanel`, `.viewer.nopanel` | Claude | none | done | whole-change review |
| 3 | Info box on the photo, Info on photo tick, I key, remembered, default on | `#vInfo`, `infoLines`, `drawInfo`, `setInfo` | Claude | none | done | whole-change review |
| 4 | Solver notes in the side panel; header link opens the panel and the notes | `#vCal` moved, `#vDebugBtn` | Claude | 2 | done | whole-change review |
| 5 | Strings, pending list, version 0.12.15, docs, tests | en.json, i18n-pending, GUIDE, DEBUG-WITH-AI, DETAILS, tests | Claude | 1-4 | done | whole-change review |
| 6 | Solve again (one photo) in the header and Solver notes; the run joins the folder's run and keeps its sky fit | `resolveOne`, `resolveEnded`, `drawResolve`; serve `_keep_run`, `_merge_earlier_run` | Claude | 4 | done | whole-change review |
| 7 | No-time Next step: ask for the time only when the photo shows a body; "the folder's time (step 2 Time)" and Solve again | steps `bodies_shown`, `SET_TIME`, `explain` | Claude | none | done | whole-change review |
| 8 | Side panel order: Plate accuracy, "Show names with confidence ≥", ticks, Label priority, legend, Solver notes | markup `#vSide`, `plateAcc` | Claude | 1-4 | done | whole-change review |
| 9 | Step 2 Auto row: too loose / agrees / refine, units, the photo named, Use says what changed | `drawAuto`, `autoCase`, `tolText`, `autoWhere`, `autoApply` | Claude | none | done | whole-change review |
| 10 | B-E7 (found by the GUI check): a negative folder offset failed every solve | session `_solve_args` | Claude | none | done | whole-change review |

## Results
- Tests: Node bridge 45, panel 63, panel-local 78, i18n 13; pytest full suite 923 passed, 4 skipped (after the last fix); docs check 0 problems; dev-notes check 0 errors.
- Photo 07 (no photo time), new tier 1: Next step "Nothing to do for the time."; Solve check "weak but checked (15 stars matched, fit error 2.88 px; positions may be a little off)". 02 (dated from its planets) unchanged: "Set the site (step 1 Location) and solve again to lift the cap."
- GUI (gui-tester, 1480 and 390 px, folder sky tests): round 1 found Solve again failing on the folder's -9h41m offset (B-E7) and the result line wiped; round 2 confirmed both fixed and found the Auto row doubling; round 3 confirmed it and found the F5 gap (fixed, rechecked). Screenshots under the run's temp folder astro-gui-0.12.15.

## Open for the owner and the next dev
- No-time photos: a folder clock offset does not apply to a photo with no time of its own (B-E6), so "Set the folder's time (step 2 Time)" helps only through dating from the planets or, in Facet, the photo's date. The owner asked for this wording; it shows only when the photo shows a Sun, Moon or planet.
- The info box covers a fifth to a quarter of a phone-width photo (it wraps there) and can sit over labels (06, the Pleiades); I hides it. Owner's call whether it should be shorter or off by default on phones.
- With Stars above Messier on 06 at desktop width only two Pleiades names fit (placement), the M45 ring stays without a name.
- After Solve again the step 3 Done line can read "9 of 9 solved · 8 photos saved" while all rows say saved (the saved count reads the page's row state).

## Review of the whole change
- Reviewer (Claude, dev-notes-reviewer, independent), pass, 2026-12-18, attempt 1, whole change: JS and server logic, tests (199 JS, 117 pytest), docs, i18n bundles and the dev-notes check clean; 4 non-blocking notes. Handled: the plan lists items 6-10 and its results; DETAILS says where the clock warning is written. Left as is: a re-solved photo that names nothing replaces the result line under the photo with "failed" / "nothing named" (the line beside the button stays); a Solve again before any folder run has no earlier run to join (its counts cover one photo).
- After the review the GUI check (round 2) found the Auto row doubling the offset after Solve again (a time fit over joined results); fixed by keeping the folder's earlier fit, with a test (test_round2_standalone "solve again one photo ... keeps its sky fit"). Round 3 confirmed it and found F5 showing "none yet" in the Auto row: api/loaded (F5) did not send the folder's last run (older gap, the Open path did); it now does, with the same test, and a scripted recheck reads "The sky agrees with your time (Jupiter on 01-jupiter-moons.jpg)." after load and after F5, no Use, no console errors.
- Reviewer (Claude, dev-notes-reviewer, independent), pass, 2026-12-18, attempt 2, the fixes after attempt 1 (Solve again keeps the folder's sky fit when the photo pins no time; F5 restores the last run); 53 pytest and 141 JS tests. Its two notes (a stale comment in the solve job, one DETAILS line on resume after Stop) are done.
