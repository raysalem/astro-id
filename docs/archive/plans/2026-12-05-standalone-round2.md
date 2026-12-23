Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: standalone round 2 (one folder, one workspace, a photo viewer)

Goal: build the owner-approved round-2 brief and storyboard for `astro-id serve --source local`. Branch: `standalone-round2` (from gui-path-addon4 afa6398). Planner and builder: Claude (Opus). Started 2026-12-05. Status: in review (resumed 2026-12-05 on the coordinator's order: bug-hunt findings test-first, the address and badge decisions, gate 3 j/k/l/n).

Owner approval: round 2 approved 2026-12-05 (brief `standalone-round2.md` sections 2 and 5, storyboard 2026-12-05 with its own choices). Owner rule 2026-12-05: "astro-id is not an organizer, Facet is the organizer! it only works on one folder at a time."

## Big picture
1. Project: astro-id plate-solves night-sky photos; the standalone panel works on folders on disk.
2. Task: the standalone panel's second design round. Add-on mode (inside Facet) must not change in behaviour.
3. Touches: `astro_id/facet/static/index.html` (standalone branches only), `astro_id/facet/serve.py` (standalone-only routes and per-row save), `astro_id/export.py` (screen layout from the shared collision pass), `astro_id/sources/local.py` (bigger previews), tests, docs.
4. Nearby: card 7 on branch `addon-data-home` (add-on mode stops writing beside photos); merged before the final review if it has commits. B-P12 (album location) goes away with albums.
5. Risk: the page is shared with add-on mode; every change is gated on `LOCAL` / `app.grants`.

## Code read
Navigation: text search (no language server for this HTML/Python mix).
- `index.html` `loaded()`: picks the next step from site and `f.clock_offset == null` (the "2. Time: not set yet" stop); `drawTime` badge reads `timeSet`.
- `index.html` steps: s3 Plate solve, s4 Results (with tick boxes, save slider, Save, Undo), s5 Facet-only sky labels, s6 Export (renumbered 5 by `localWords`), s7 Culling.
- `serve.py App._run`: solve only; results come at the end (`run_session` returns them). `photo_event` carries the frame result when `include_results` is set, so a standalone wrapper can save each photo as it finishes without touching the engine.
- `serve.py App.thumb`: size capped at 640; `LocalSource.thumbnail` `THUMB_MAX` 640.
- `export.layout_items`: the shared label collision pass (scale `s`, font size `fs`, measures); export's `render` draws from it.
- `session_opts`: an empty offset is `None` (the folder's saved value then applies in the engine); `parse_offset("0")` fails, `"+00m"` parses.
- Docs disagree with code: none found so far.

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | Server: per-row save while solving (standalone), Stop, a saved-labels summary per photo in the listing, `api/local/view` (screen layout from `export.layout_items`), bigger previews, recent entries say how many are solved | `serve.py` (`_run`, `photo_row`, `local_view`, `thumb`, `recent`, `stop`), `export.screen_layout`, `local.THUMB_MAX`, `tests/test_local_serve.py`, `tests/test_export_screen.py` | builder (Opus) | none | done | see Review |
| 2 | Page: no albums; steps 1 Location, 2 Time (with JPG/RAW), 3 Plate solve (results table, saved per row, Undo for the folder), 4 Export, Culling; time offset defaults to 0; viewer card (labels, groups, slider, stick figures, scores, arrows, Esc, Back to the list, F5 keeps the photo); Previous runs "Open" | `index.html` standalone branches | builder (Opus) | 1 | done | see Review |
| 3 | Help "Folders" rewrite; README, USAGE, AGENTS brief ("not a photo organizer"); DETAILS decisions | docs | builder (Opus) | 2 | done | see Review |
| 4 | Tests: Node panel tests for the new standalone behaviour and an add-on regression check; gate 3 spec `j-round2` (acceptance checks) and the f to i specs brought in line | `tests/js/panel-local.test.js`, `tests/live/standalone-gui/*` | builder (Opus) | 2 | done | see Review |

| 5 | Bug-hunt findings (26, `gui-tests/2026-12-05-bug-hunt`): a failing test per id first (15 server ones shown failing on afa6398), then the fix; list in ISSUES B-P16 | `serve.py`, `local.py`, `localstore.py`, `index.html`, `bridge.js`, `tests/test_round2_standalone.py`, Node tests | builder (Opus) | 1, 2 | done | see Review |
| 6 | Owner 2026-12-05: the address is the bare port (HttpOnly SameSite=Strict cookie on a typed visit, kept across restarts, Host and Origin checks kept); the badge "astro-id 0.3.0 (2026-12-05)", commit in Help | `serve.py` `make_handler`, `panel_secret`; `bridge.js` `versionLabel`, `makeApi`; `__init__.py`; `pyproject.toml` | builder (Opus) | 1 | done | see Review |
| 7 | Gate 3: j (real shape), k (profile ladder, `tools/make_profile.py`), l (owner sheet), n (lifecycle); f to i moved to the round-2 rules; a to e and `run.py` retired | `tests/live/standalone-gui/*`, `tools/make_profile.py` | builder (Opus) | 2, 6 | done | see Review |
| 8 | Hand-over: a Mission Control "Under work" variant on the round-2 checkout and a copy of example data; TEST.md says open http://localhost/dev | Mission Control `devhub.json` (via its CLI), private dev-notes | builder (Opus) | 7 | open | |

## Decisions
- One folder at a time (owner rule 2026-12-05): Previous runs reopens one folder; no album, grid or library view in standalone. Album routes stay in the server for older pages but the page shows no album control.
- Saved per row: in standalone the solve saves each solved photo as it finishes (object tags at the folder's saved confidence cut, default 65). Failed frames are not written (as the old default ticks). The save slider and Save button are gone in standalone; add-on mode keeps them.
- Time offset defaults to 0: an empty offset in standalone is sent as `+00m`, so the engine never falls back to a value the user cleared, and the folder records "clock right". A folder's own `clock_offset` is loaded as is; nothing is carried from another folder.
- Viewer labels: the server lays the labels out at the displayed size with the export's collision pass (`export.layout_items`), so the viewer and Export place names the same way; the page only draws them (SVG over the image).
- Stop: ends the run after the photo being solved; photos already done stay saved.
- Previous runs "Open" opens the folder from what is saved beside its photos (rows of step 3, no new solve). Browse and the typed path open the next setup step (known folder: Plate solve).

## Review of the whole change
- Attempt 1 (26b83a1), dev-notes-reviewer: changes needed. Write Origin checked the host but not the port (SameSite=Strict counts other localhost ports as same-site); G01 and X01 had no test named by id; stale test count in TESTING.md. Fixed in 4e07164.
- Attempt 2 (4e07164), dev-notes-reviewer: pass. Node 140 pass; pytest 144 (serve, round 2, sidecar, add-on) pass; check_docs 0 problems; dev-notes check 0 errors (D4 length warnings only).
- Full pytest: 724 pass, 4 skip (3 ASTAP tests failed once under memory pressure from parallel runs, then passed alone: 43/43). Gate 3: f, g, h, i, j, k, l, n pass (k on 2026-12-05 before the F5-memory change; n rerun with n5). These runs were before the last server changes (F5 memory, subfolder count); the full rerun is recorded in the follow-up plan [2026-12-05-round2-hunt2](2026-12-05-round2-hunt2.md).
- Bug-hunt-2 fixes (54d8cfc), dev-notes-reviewer attempt 1: changes needed (the R2-01 rule was missing from DETAILS); fixed in 7ed97f5; attempt 2: pass.

## Open for the next dev
- Bug hunt 2: continued in [2026-12-05-round2-hunt2](2026-12-05-round2-hunt2.md) (owner defaults taken for R2-05 and R2-02); what stays open is in ISSUES B-P17.
- Spec m (add-on mode on a Facet copy on a free port) is not built; add-on mode is covered by pytest and the Node panel tests only.
- The real File Explorer window is not driven by the gate (closed by hand on 2026-12-05, row 7b).
