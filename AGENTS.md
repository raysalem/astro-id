# AGENTS.md

<!-- dev-notes:begin v1.8.0 -->
## Dev notes (plan, read, finalize, execute, review)
This repo follows dev-notes v1.8.0: https://github.com/raysalem/dev-notes/blob/v1.8.0/STANDARD.md. Nothing of the standard is copied here; read it there or in a local clone of that repo. The seven steps:
1. Plan (draft). Read this file, the open pull requests, and the Decisions and Gotchas in docs/DETAILS.md. Before you open any code, push a work branch and open a DRAFT pull request from .github/pull_request_template.md: its description is the draft plan (one PR per task).
2. Read the code the draft names, through the language server (text search where none runs). Code is the truth: where a doc disagrees with it, note it in the plan and fix the doc in step 5.
3. Finalize the plan in the PR description: real files and symbols, subtasks, and the agent that owns each. A design change waits for the owner's OK. No code edits before the plan is final.
4. Execute, on the PR's branch or in a worktree.
5. Update the docs in the same change: decisions and gotchas in docs/DETAILS.md; bugs and their debug record in GitHub Issues (template .github/ISSUE_TEMPLATE/bug.md); the plan's status in the PR description.
6. Review. A reviewer that did not write the change reviews each subtask before it is marked done, and the whole change before the PR is marked ready. Verdicts go in the PR description.
7. Iterate. Update the plan first, then the code; repeat 4 to 6 until the review passes. Then run the check from a clone of dev-notes beside this repo (no CI job runs it): `python ../dev-notes/tools/check.py --repo . --base origin/main`.

No GitHub remote: plans go in docs/plans/ and bugs in docs/ISSUES.md instead.

Handing work to a person: bump the version id (name-X.Y.Z-sha), read it off the running build and quote it first; run every test a machine can run, GUI included; the person gets at most three judgment calls. Review reports and PR texts open with a flow diagram.

Lessons paid for in real sessions, https://github.com/raysalem/dev-notes/blob/v1.8.0/guides/LESSONS.md: read part 1 before planning a feature, part 2 before any hand-off.

A draft PR on a work branch is allowed from step 1. Marking it ready, merging, and pushing to shared branches wait until the owner has tested and says so.
<!-- dev-notes:end -->

## Brief
astro-id plate-solves night-sky photos and names what is in them: constellations, Messier/NGC/IC objects, named stars, Sun, Moon and planets, each with a 0-100 confidence. `astro-id moon` names the maria, craters, ranges and Apollo sites on a Moon close-up.
It is for photographers who shoot the sky on a tripod and want to know what they caught, with or without the Facet photo library.
It runs ASTAP on each photo, refits the frame, and identifies objects against reference catalogs. It is not a telescope controller or a star-chart app. `astro_id/combine.py` stacks photos for other programs that ask it to; the app itself has no stacking step. It is not a photo organizer (Facet is); it works on one folder at a time.

| Part | Folder | Job |
|---|---|---|
| Core | `astro_id/core/` | the shared library: stars, solve, catalogues, identify, confidence, tags, labels, payload, drawing; imports nothing else of astro-id, no network (`astro_id/core/README.md`) |
| Engine | `astro_id/` | the application around the core: photo input, time and site, quality, cull, stacking, labeled copies; `label`, `check`, `session` commands |
| Moon | `astro_id/moon.py`, `moon_catalog.py` | `astro-id moon`: disc fit, phase, orientation, lunar names |
| Facet add-on | `astro_id/facet/` | self-updating keeper, panel server, save and undo over Facet's MCP/HTTP API |
| Photo sources | `astro_id/sources/` | photo-source protocol, local folders source and store, `astro-id serve` |
| Panel page | `astro_id/facet/static/` | the sandboxed Astro panel (HTML + bridge) |
| Facet plugin notes | `facet_plugin/` | the removed in-process plugin, kept as a notifier example |
| Tools | `tools/` | docs check; example, demo and Moon catalog builders |
| Tests | `tests/` | Python suites, Node panel/bridge tests, live scripts |
| Examples | `examples/` | five sky frames and four NASA Moon frames with expected results |
| Android app (experimental) | `android-app/`, `bridge/` | a phone client and its FastAPI bridge; not part of 1.0.0 (desktop only), its APK workflow runs only by hand |

Docs: decisions and gotchas in `docs/DETAILS.md`; bugs in `docs/archive/ISSUES.md`; plans in `docs/archive/plans/`; users start at `README.md` and `docs/GUIDE.md`; every option in `docs/REFERENCE.md`; interfaces in `CONTRACT.md` and `ANNOTATIONS.md`; suites and CI in `docs/TESTING.md`.

## Commands
Run from the repo root. Python 3.12, uv, Node 22.

| Do | Command |
|---|---|
| Install | `uv sync` (CI: `uv sync --frozen`) |
| Test (Python) | `uv run pytest -q` (add `-rs` to see what skipped) |
| Test (panel, Node) | `node --test tests/js/bridge.test.js`, `node --test tests/js/panel.test.js`, `node --test tests/js/panel-local.test.js` and `node --test tests/js/i18n.test.js` |
| Docs links and personal text | `uv run python tools/check_docs.py` |
| dev-notes check | `python ../dev-notes/tools/check.py --repo .` (clone https://github.com/raysalem/dev-notes beside this repo) |
| Requirements on this machine | `uv run astro-id check` |
| CI by hand | `gh workflow run ci.yml --ref <branch>` |

No linter or type checker is configured.

## Repo-specific rules
- The Facet add-on restarts itself when files in a checkout it runs from change: do all work in a branch or worktree, never in the checkout the owner runs.
- Keep this repo public-safe: no personal paths, private addresses, real library paths, photo file names or names in docs or tests. Example photos are not MIT (see `examples/README.md`).
- `astro_id/core/` never imports the rest of astro-id, never uses the network and does nothing at import (`tests/test_core_boundary.py`). `astro_id/solve.py`, `identify.py`, `data.py` and the like are old paths that forward to it: edit the core module, and import `astro_id.core.*` in new code.
- Every module belongs to a part with allowed imports: the table "Parts and what they may import" in docs/DETAILS.md, held by `tests/test_partition.py`.
- `astro_id/moon_catalog.py` is generated by `tools/make_moon_catalog.py`; do not edit it by hand.
- Two numbers, never multiplied (owner 2026-12-18): Solve check = how accurate the plate is; confidence = how visible the object is in this photo. Plate accuracy (grade, fit error, `position_err_px`, a body's clock `held`) never goes into an object's `confidence` (`astro_id/core/confidence.py`, docs/DETAILS.md).
