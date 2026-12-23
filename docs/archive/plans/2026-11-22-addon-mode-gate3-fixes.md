Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Add-on mode, gate 3 fixes (B-P14)

Status: **built on branch gui-path-addon (from gui-path 0004225); waiting for the owner's test.** Not pushed. Page 2026-11-22.3.

## Goal
Fix the astro-id defects of the Facet-side gate 3 run of the panel in add-on mode (2026-11-22). Defect 7 (add-on mode writes `astro-id.json` and the report CSV beside the photos) is not touched: it waits for the owner's decision.

## Steps and owners
| # | Defect | Change | Owner |
|---|---|---|---|
| 13 | False "Facet is older than Astro needs" | `requirements.facet_assessment`: a missing `facet_api` is unknown (None), only a reported number below `MIN_FACET_API` is too old; `check` shows a WARN row; `mcp_client` docstring corrected | builder (Sonnet) |
| 10 | "Review, then Save to Facet." after a save | add-on mode sets `saveClean` after Save and says "Saved N photo(s) to Facet." | builder |
| 9 | "Load Album #6" before the album list arrives | `B.albumWhat`; "Load this album", disabled until named; a placeholder is never sent or kept (`restoredLoad` heals an old one) | builder |
| 11 | 6 px sideways scroll at 390 px | wrapping CSS: cells wrap anywhere, the Objects button wraps, `min-width:0` on the step boxes | builder |
| 12 | Traceback per client hang-up on `/health` | `keeper.QuietServerMixin` drops ConnectionAbortedError, ConnectionResetError and BrokenPipeError quietly (debug line); used by the add-on server and the keeper's fallback server | builder |
| 8 | Panel white in a dark Facet | bridge accepts `theme` in the context or a `{type:"theme"}` message; `data-theme` on the root; tokens have `[data-theme=dark|light]` overrides that beat `prefers-color-scheme`; documented in CONTRACT.md | builder |

## Tests
pytest: `tests/test_requirements.py` (unknown vs too old), `tests/test_facet_addon.py::test_a_client_that_hangs_up_leaves_no_traceback`. Node: `tests/js/bridge.test.js` (theme, `albumWhat`, `restoredLoad`), `tests/js/panel.test.js` (B-P14 rows). The sideways scroll and the dark panel need a browser run in Facet (gate 3 rerun on the Facet side).

## Notes
- CONTRACT.md bridge paragraph now names the optional `theme` field and the `{type:"theme"}` message.
- Defect 11's tests are CSS-text checks only; the browser check is the Facet-side gate 3 rerun.

## Review
- Claude reviewer (Sonnet), changes needed, 2026-11-22, attempt 1: numeric album names blanked, placeholder label persisted, mixin too broad. Fixed in the next commit.

A reviewer that did not write the change reviews the whole change before any PR.

Claude reviewer (Sonnet), pass, 2026-11-22, attempt 2, all four attempt-1 findings fixed (numeric names kept, healLoad stops placeholder sends, hang-up filter narrowed, plan updated); node 126 and facet_addon 41 pass; browser checks (11, 8) left to the Facet gate 3 rerun.
Left as follow-ups (old saved state only, not blocking): redraw the status line after fillAlbums heals a label; heal in the standalone albums path too; a short message when Reload waits for album names.

## Follow-up, 2026-11-22 (branch gui-path-addon2): fix 11 refined after the Facet rerun
- The Facet rerun on b80887b passed 9-13, but `th, td { overflow-wrap:anywhere }` broke headers and short values mid-word ("Solve/d", "12 object ta/gs"). Now cells wrap only at spaces; only `td.fname` may break anywhere.
- Gate 3 spec g caught a second regression of fix 11: `main { max-width:100% }` overrode the 1100 px content column, so at 2950 the column was 2950 wide (D8). Now `main { max-width:min(1100px, 100%) }`.
- Checked: node 126 pass; gate 3 spec g pass, 45 probe states clean (1180/1480/2950/390/dark); 390 results screenshot shows whole headers.
- Claude reviewer (Sonnet), pass, 2026-11-22, attempt 3, th/td wrap at spaces only, td.fname breaks anywhere, main 1100 px column restored; node 126 pass; long unbroken user values (site names, sidecar text) could still widen a table but html/body clip it, no sideways scroll.

## Follow-up 2, 2026-11-22 (branch gui-path-addon3)
- The Facet recheck of gui-path-addon2 passed word breaks and the 1100 px column, but at 390 the Results table ran 6 px past its card (17 at 375, 25 at 360): `td.fname` is nowrap, so the one-line file name set the table's minimum width.
- Fix: at 420 px or narrower, `td.fname` wraps (anywhere); wider frames keep the one-line name with an ellipsis.
- New check in gate 3 spec g (`tablesFit`): solved and saved states at 293, 311, 360, 375, 390, 420; every open table fits its step card and the page never scrolls sideways. It fails on the old CSS (16 to 29 px over at 293/311) and passes on the fix.
- Not done (nice to have, from the Facet recheck): rebalance the Culling columns at the desktop panel (file name 61 px, Reasons 226 px).
- Claude reviewer (Sonnet), pass, 2026-11-22, attempt 4, td.fname wraps at 420 px and below with the same specificity and later source order, ellipsis kept at 421+; tablesFit spec is sound in scope, view reset and assertion order; node 126 pass, Playwright not run by the reviewer.

## Follow-up 3, 2026-11-22 (branch gui-path-addon4), from the Facet recheck of addon3
- Facet's desktop side panel is a 379 px frame at every host width from 480 up, so the 420 px rule wrapped file names on the desktop. The owner-side decision (Facet session): the desktop keeps one-line names. The breakpoint is now 340 px (phone frames 311/299/287).
- Culling Rule table (pre-existing): 285 px wide at phone frames, because a threshold label and its number box stayed on one line; 5 to 17 px past the panel. At 340 px or narrower each label now sits above its box.
- Gate 3 spec g `tablesFit` now runs at 287, 299, 311, 340, 341, 360, 379, 390 and 420, and once more with every step open (Culling and its Rule). Without the Rule fix it fails (12 to 36 px over at 287 to 311); with it, it passes; 45 probe states clean.
- Claude reviewer (Sonnet), pass, 2026-11-22, attempt 5, breakpoint 340 px with correct specificity and order, Rule labels stack over boxes, 341-420 keeps one-line names and fits by estimate (about 300 px needed at 379); spec open-all does not touch step 07; node 126 pass; Facet-side recheck at 379 px recommended.
