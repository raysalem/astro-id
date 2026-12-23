Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: add-on mode keeps its folder setup and report in its own data folder

Goal: in Facet add-on mode, astro-id writes no `astro-id.json` and no `astro-id-report.csv` beside the user's photos; both go to a per-folder entry in astro-id's own data folder. Branch: `addon-data-home` (from `gui-path-addon4`@afa6398). Planner: Claude (Opus). Started 2026-12-05. Status: done 2026-12-05 (on branch, not pushed; waiting for the Facet-side browser recheck).

Owner decision (2026-12-05, card 7 = yes): add-on mode stops writing beside the photos. `astro-id serve --source local` and the CLI (`solve`, `label`, `session`) are unchanged and keep writing beside the photos.

## Big picture
1. Project: astro-id plate-solves night-sky photos; one mode runs as a Facet add-on (panel inside Facet).
2. Task: defect 7 of Facet's gate 3 (B-P14 entry): a Plate solve in add-on mode wrote `astro-id.json` in the photo folder and `<folder>-annotated/astro-id-report.csv` beside it. On a library of NAS originals that is a write into the originals' folders.
3. Touches: `astro_id/config.py` (folder setup lookup), `astro_id/session.py` (Save setup), `astro_id/cli.py` (`solve_files` report path, `write_results_files`), `astro_id/facet/serve.py` (add-on start, location save), panel help text, tests, docs.
4. Nearby: B-P14 (defect 7 left open there), docs/plans/2026-11-22-addon-mode-gate3-fixes.md (done). No open plan names these symbols.
5. Risk: the engine reads folder setup deep in `pipeline._frame_time` -> `config.resolve` -> `find_config`; a change that misses one reader would solve with a setup the panel does not show. Second risk: the switch leaking into standalone or CLI runs.

## Code read
Navigation: text search (no language server runs here).
- `astro_id/facet/serve.py` `finish_addon`: the one place an add-on App is built (`addon=True`, `addon_id`); `build` (standalone `facet serve`) and `sources/serve_local.py` (local folders) never go through it. So "add-on mode" = this process came up through `finish_addon`.
- `serve.py` `App.folder_config`, `App.save_config` -> `session.save_folder_config`, `App._save_site` (writes `astro-id.json` itself, `path.write_text`), `App.preview` -> `session.preview_one`, `App._run` -> `session.run_session` -> `config.stack_config`, `cli.solve_files` -> `pipeline.process` -> `_frame_time` -> `config.resolve`; `run_session` also reads the cull rule. Every reader goes through `config.find_config`; the writers are `save_folder_config` and `_save_site`.
- `cli.solve_files`: CSV rows are grouped by `overlay_dir or default_overlay_dir(f.parent)` and written as `od / CSV_NAME` (`pipeline.write_csv`, which makes the folder). `write_results_files` (`astro-id-results.json`) is called only by the CLI `solve` command, so add-on mode never writes it (CONTRACT.md says so too); it gets the same routing anyway, for safety.
- Labeled copies: the add-on panel never asks the solve for copies (no `labeled_copies.on`), and Export (step 6) writes `<folder>-annotated` copies only on the user's explicit request. Not in scope.
- `ledger.default_ledger_path`: `%LOCALAPPDATA%\astro-id\facet-ledger.sqlite` (or `--ledger` / `$ASTRO_ID_LEDGER`). The add-on's own data folder = the ledger's folder.
- The draft assumed the add-on wrote `astro-id-results.json`; it does not (above).

## Design
- `config.py` gains a process-wide data home: `set_data_home(path | None)`, `data_home()`, `home_dir(folder)` = `<home>/folders/<folder name>-<12 hex of sha256(normcase(resolved folder))>`, `config_target(folder)` (where a setup is written) and `report_dir(folder)` (where the report goes; None without a home).
- `find_config(folder)` reads the home entry first; if there is none it still returns the `astro-id.json` beside the photos (read only: nothing writes it in add-on mode).
- `save_folder_config` and `App._save_site` write to `config_target(folder)`; with a home they merge over what `find_config` returned (so an existing file beside the photos seeds the new entry) and leave the old file untouched. Each home entry gets a `folder.txt` with the photo folder's path, so a person can tell which folder it belongs to.
- `cli.solve_files` / `write_results_files`: with a home, the report (and results file) for a photo folder goes to `report_dir(folder)` instead of the overlay folder.
- `finish_addon` calls `set_data_home(<ledger folder>)`; nothing else sets it. A process is one mode, so a process-wide switch is accurate; tests reset it in an autouse fixture.

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | Data home in config: lookup, target, report dir | `astro_id/config.py` `set_data_home`, `data_home`, `home_dir`, `config_target`, `report_dir`, `find_config` | Claude (Opus) | none | done | dev-notes-reviewer, pass, 2026-12-05, attempt 1 (whole change) |
| 2 | Writers use it | `astro_id/session.py::save_folder_config`, `astro_id/facet/serve.py::App._save_site`, `astro_id/cli.py::solve_files`, `write_results_files` | Claude (Opus) | 1 | done | dev-notes-reviewer, pass, 2026-12-05, attempt 1 (whole change) |
| 3 | Add-on start sets it | `astro_id/facet/serve.py::finish_addon` | Claude (Opus) | 1 | done | dev-notes-reviewer, pass, 2026-12-05, attempt 1 (whole change) |
| 4 | Tests | `tests/conftest.py` (reset), `tests/test_facet_addon.py` (folder unchanged byte for byte after setup, location and a real `run_session` with a stub engine; old file read; standalone/CLI still write beside), existing add-on tests updated | Claude (Opus) | 1-3 | done | dev-notes-reviewer, pass, 2026-12-05, attempt 1 (whole change) |
| 5 | Docs and help | panel help "Where setup is kept", `docs/REFERENCE.md`, `CONTRACT.md`, `docs/DETAILS.md`, `docs/ISSUES.md` (defect 7 closed), `docs/TODO.md` | Claude (Opus) | 1-4 | done | dev-notes-reviewer, pass, 2026-12-05, attempt 1 (whole change) |

Test approach: the "unchanged folder" test snapshots names, sizes and bytes of the photo folder and its parent (where `<folder>-annotated` would appear) before and after Save setup, Location confirm and a solve through `run_session` with `solve_files` writing a real CSV via a stubbed `process`; then asserts the home entry has both files. A twin test runs the same calls with no data home (standalone and CLI paths) and asserts the files appear beside the photos.

## Decisions
- Where: the ledger's folder (`%LOCALAPPDATA%\astro-id\` by default; follows `--ledger` / `$ASTRO_ID_LEDGER`), so tests and copies that point the ledger elsewhere keep everything together.
- One entry per photo folder, keyed by a hash of the resolved path plus the folder name for people: two libraries that see the same folder share its setup, as they did with the file beside the photos.
- An existing `astro-id.json` beside the photos is still honoured, read only, when the home has no entry: setups saved before this change keep working. Once the add-on saves a setup for that folder, the home entry wins.
- Also in this change: page version 2026-12-05.1 (Help text "Where setup is kept"), package 0.2.3.
- Process-wide switch, not a parameter through `pipeline.process`: the add-on is its own process, and threading a path through the engine's positional signatures would touch every caller for one mode.
- `facet serve` without `--addon` (Facet standalone page) is not changed: the decision names add-on mode only.

## Review of the whole change
- dev-notes-reviewer, pass, 2026-12-05, attempt 1, whole change: every setup reader and writer and the report go through `config.*`; standalone and CLI unchanged; the tests prove the photo folder byte-for-byte unchanged and fail without the fix; docs accurate and public-safe. Non-blocking suggestions applied: B-P15 item 6 names the `api/solve` labeled-copies / `overlay_dir` path; test spacing and line width.

## Open for the next dev
- Browser recheck on the Facet side (docs/TODO.md): gate 3 Plate solve, Save setup and Save location without the NAS guard; the photo folder listing must not change.
- Not changed, by the decision's scope: `facet serve` without `--addon` and Export's labeled copies still write near the photos. If the owner wants the Facet standalone page to match, it is one call (`config.set_data_home`) in `serve.build` for a Facet source.
- Data-home entries are never cleaned up; a folder that moved gets a new entry (its old setup is not carried over).
