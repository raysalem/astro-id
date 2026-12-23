Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: viewer side panel tabs and minimize

Status: done 2026-12-18 pending the owner's test (no push). Branch `viewer-tabs` (worktree `astro-id-vtabs`, from 0.12.16 b61f39a). Planner and executor: Claude (Opus, owner-briefed subagent). Never pushed or merged without the owner.

Owner's words (2026-12-18): "missed minimize side bar when viewing, and the location, time, plate and export label, solver notes, as tabs to pick from".

## Big picture
1. Project: the standalone viewer (`#sv`) in `astro_id/facet/static/index.html` (0.12.15 side panel, plan 2026-12-18-viewer-panel).
2. Task: (1) a chevron on the side panel minimizes it to a ~28 px strip (expand chevron + tab letters); the header button and P share the state, remembered; (2) the panel becomes six tabs, one shown at a time, remembered, keyboard reachable: Labels, Location, Time, Plate, Export, Notes; (3) phone width: the panel stacks under the photo, the tab bar scrolls, minimize leaves the tab bar.
3. Touches: `index.html` (markup `#vSide`, CSS, `setPanel`, new `setTab`/`tabKey`, `drawPhotoTabs` (Location, Time, Plate), `drawVExport`/`exportOne`, `pollExport`, `drawCalibration`, `#vDebugBtn`, the viewer keydown), `i18n/en.json`, `docs/i18n-pending.md`, version files, GUIDE 4, DETAILS, Node tests, pytest page tests.
4. Nearby: `astro-id-integrate` (port 5011) is the owner's preview; not touched. No server change: every tab reads what the page already has (saved calibration with its steps, the debug tiers, the photo list, the folder setups, the step 2 Auto row, the Export options).
5. Risk: arrow keys on a tab must not also flip the photo (the viewer's keydown); a second Export state (the tab's ticks must drive the step 6 ticks, no copy); the strip width at 28 px; labels laid out for the new width.

## Code read
Navigation: text search (no language server here).
- `setPanel(on, keep)` toggled `.viewer.nopanel`, flipped `#vPanelBtn`, kept `astro-id.viewer.panel`, redrew labels. P in the document keydown. `$("vDebugBtn").onclick` opened the panel and `#vCal` (a folded details).
- `infoLines` / `plateAcc` / `raHm` / `decDm` / `whenText` give the info box; the calibration's `steps` carry the time step (`exif_raw`, `offset_applied`, `time_source`, `true_time`) and the site step (`site_set`, `lat`, `lon`, `elev_m`), the detect step `image` [w, h] (scale = field width / image width).
- Sky check per photo: `planet_fit` (`delta_min`, `uncertainty_min`, `body`, `clear`), `best_fit_delta_min` (the Moon), time source `sky` (dated from planets); the folder's Auto row text (`#autoInfo`, from `timeFit`).
- Export: `exportOpts()` reads `#exLines`/`#exScores`/`#exLegend`; `api/export {paths, view, options}` with one path works as is; `pollExport` writes `#exportinfo`.
- Storage: `AstroI18n.loadPref/savePref` (standalone only).

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | Tabs markup (tablist/tab/tabpanel), `setTab`, arrows/Home/End, remembered; viewer keydown leaves handled arrows alone | `#vTabs`, `setTab`, `tabKey`, keydown | Claude | none | done | whole-change review |
| 2 | Minimize: chevron `#vMin` on the panel, `.viewer.vmini` strip (28 px: chevron + tab letters), header button + P same state; a tab letter expands | `setPanel`, CSS | Claude | 1 | done | whole-change review |
| 3 | Location, Time, Plate tabs from the saved calibration; Solve again + result line move to Plate; Change in step 1 / step 2 links | `locLines`, `timeLines`, `plateLines`, `drawPhotoTabs` | Claude | 1 | done | whole-change review |
| 4 | Export tab: ticks that drive the step 6 ticks, Export this photo (api/export, one path), result line, More in step 6 | `#vExLines` etc., `exportOne`, `drawVExport`, `pollExport` | Claude | 1 | done | whole-change review |
| 5 | Notes tab: Solver notes (not folded), Copy; the header link selects it (expands when minimized); empty message | `#vCal`, `#vDebugBtn` | Claude | 1 | done | whole-change review |
| 6 | Phone width: stacked, tab bar scrolls, minimized = tab bar | CSS @media | Claude | 2 | done | whole-change review |
| 7 | Strings (en only + pending), version 0.12.17 / PAGE_VERSION 2026-12-18.4, GUIDE 4, DETAILS, tests | | Claude | 1-6 | done | whole-change review |

## Results
- Tests: Node bridge 45, panel 67, panel-local 79, i18n 13; pytest test_facet_addon + test_local_serve + test_help_text 106 passed; docs check 0 problems; dev-notes check 0 errors.
- Photo 06 (gui-tester, served 0.12.17): Location "Site no site set / Source none"; Time "Camera says 2017-01-30 22:04 / Your offset -9h41m → time used 2017-01-30 12:23 UTC-08:00 · photo + folder offset / Sky check nothing in this photo pins the time."; Plate "weak but checked / 17 / 0.98 px / RA 4h 14m · Dec +21° 52′ / 19.7° × 14.2° / 17″ per pixel". 02 Time: dated from Mars and Jupiter ±11 min; 07: assumed this computer's clock.
- GUI (gui-tester, 1480 and 390, folder sky tests, 02/06/07): all 8 checks pass (minimize by chevron, header button and P, remembered after F5; each tab; arrows/Home/End without a photo flip; step links; Export this photo wrote one copy, folder deleted after; Solver notes link expands and selects Notes; no overflow, no console errors; settings restored). Its one layout note (the six tabs wrapped to two rows in the 250 px panel at 1480) is fixed (11 px tabs, 3 px sides) and rechecked: one row at 1480 and 390. Screenshots under the run's temp folder astro-gui-0.12.17.
- The "Folder: …" part of Sky check shows only when step 2's Auto row has a fit (a folder's last run); the GUI run used a fresh database, so it did not show.

## Open for the owner and the next dev
- Tab names are 11 px (to fit one row in the 250 px panel); the owner's taste call.
- The info box on a phone-width photo still covers the top of the photo (0.12.15 note); I hides it.
- gui-tester side note (not this change): a tab that closed without releasing the folder hold leaves a new tab with 409 on api/local/at until it loads the folder itself.

## Review of the whole change
- Reviewer (Claude, dev-notes-reviewer, independent), pass, 2026-12-18, attempt 1, whole change: tabs, minimize, Export reuses step 6 state, keyboard and notes correct; node 45/67/79/13 and pytest 63 pass, dev-notes check 0 errors; 7 non-blocking suggestions.
- Handled: Export this photo marks itself busy before the call (a double click sends one export; tested) and keeps a refusal line while its photo is shown; step 6's ticks redraw the Export tab's mirror; an empty folder offset reads "none"; the tablist says aria-orientation vertical on the minimized strip; the `vtab.not_solved` pending line says what it is.
- Left as is: the header Solve again's result line sits in the Plate tab (it is also said under the photo in `#vNote`); generic "side panel tab: …" notes in i18n-pending.
