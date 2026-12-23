Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# GUI-path round 1: standalone panel gates and rule fixes

Status: **built, gated (gate 3 round 4 all green), reviewed (pass, attempt 2); waiting for the owner's test.** Not pushed.

## Goal
Run the new GUI gates on the standalone panel (the build waiting for the owner's test), turn the mechanical rows of the owner's test sheet into automated flows, fix the rule breaks the gates find, and cut the owner's sheet to at most 3 judgment cards.

## Steps and owners
| # | Subtask | Owner | Status |
|---|---|---|---|
| 1 | UI brief and storyboard for the main task (load, location, time, solve, results, save, reopen) | orchestrator (Opus) | done (kept with the private dev-notes) |
| 2 | Design pass on the storyboard, reduction only | Gemini Argon | done; the redesign items wait for the owner (below) |
| 3 | Gate 3: ui-probe kit in `tests/live/standalone-gui/helpers/`, the sheet as `f-ray-sheet`, storyboard probe `g`, dirty-profile pass `h`, main-task video `i`, runner `gate3.py` | gui-tester (Fable) | done, 61c32a3 |
| 4 | Gate 4: defect critic and design + flow critic on the screenshots | Gemini Neon | done |
| 5 | Fix the rule breaks (17 items + 2 from triage), each with a test | builder (Sonnet) | done, 02e16b0..c305064 |
| 6 | Gate 3 rerun | builder | round 3: f, g, h, i pass |
| 7 | Whole-change review | dev-notes-reviewer | attempt 1 changes needed (load number after reload, native dialog lock, B-P12 edge); attempt 2 pass at ce6f581; its one minor leftover fixed |

## Fixes (details in [ISSUES](../ISSUES.md) B-P12, B-P13 and [DETAILS](../../DETAILS.md))
- Album "Save location" no longer rewrites a folder's own site (B-P12).
- Standalone first paint is mode-neutral; per-load reset of the location box and its scope; old rows cleared on a new load; newest load wins in the page and on the server (`seq`).
- Time badge says "not set yet" when nothing is set; the horizon hint shows outside the folded step.
- Unsaved results warn before a reload (standalone only).
- Typed-path error wraps and sits under its field; no duplicate "About the loaded set" or bare "setup saved" line; header in the content column; results open with reserved rows (layout shift under 0.05).
- One filled button per state: Preview outline on an empty box, Save rests after a save, the top Previous run is primary when there is one; "Culling (low priority)" is "Culling".

## Not in this round (need the owner's OK: design changes)
- Merge Photos, Plate solve and Results into one workspace; save labels automatically on solve (Argon top 1).
- Location as one "Set location" action; keep Time folded by default (Argon 3, 4).
- A Stop control during the solve; phone layout of the results table; design-census spacing and type scale (tokens).
- Add-on mode gate run: in [TODO](../../TODO.md), for the Facet session.
