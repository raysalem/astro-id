# Testing

1. Install uv, then `uv sync --frozen` (Python 3.12).
2. `uv run pytest -q -rs` runs the Python suite (734 pass and 4 skip on 2026-12-05); `-rs` lists what skipped and why.
3. `node --test tests/js/bridge.test.js`, `panel.test.js` and `panel-local.test.js` (under `tests/js/`) run the JS tests (Node 22 LTS).
4. Tests that need a Facet checkout (`facet_contract`) skip when none is found; the suite does not need ASTAP.
5. CI is `.github/workflows/ci.yml`, on push to main, pull requests and manual dispatch.
6. Job `tests` runs steps 1-3 on ubuntu-latest and windows-latest; on Linux it first runs `uv run python tools/check_docs.py`
   (every relative link, image and #anchor in the docs resolves; no personal paths).
7. Job `examples` (Linux) installs the ASTAP CLI and W08 database (checksum-pinned, cached), solves `examples/`,
   and runs `tests/check_examples.py` against `examples/expected.json` (solved, and every listed tag at confidence >= 80).
8. `examples` skips cleanly when `examples/expected.json` is absent.
9. Run the check locally as CI does: `uv run astro-id solve examples/ --json --no-fallback --overlay-dir <scratch> > solve.json`,
   then `uv run python tests/check_examples.py solve.json examples/expected.json`.
10. Trigger CI by hand: `gh workflow run ci.yml --ref <branch>`.
11. Rebuild the example set (the source photos are not in the repo): `uv run python tools/make_examples.py prep
    <source-folder>` (2400 px copies, EXIF stripped to what astro-id reads), solve as in step 9 with
    `--overlay-dir examples/annotated`, then `make_examples.py expected solve.json` (writes `expected.json` with each
    listed tag's `scores`) and `make_examples.py composites` (hero and gallery images). Then
    `uv run --with imageio-ffmpeg python tools/make_demo.py` rebuilds `docs/img/demo.mp4` and `demo.gif`.
12. The demo (`tools/make_demo.py`, one command above; needs ASTAP + W08, about a minute) solves frames 04 and 05 four
    times into `build/demo/` (site + offset, offset only, site only, neither), renders each scene with
    `astro_id.export.render` for the view the card beside it shows, and writes the numbers it used to
    `build/demo/numbers.json`. It stops if a run no longer matches a caption. `--reuse` skips the solves.
13. Label placement (`tests/test_labels.py`) runs on the real label inputs of the 5 sky and 4 Moon examples in
    `tests/fixtures/labels/`; after a change to detection or the examples, rebuild them with
    `uv run python tools/make_label_fixtures.py` (needs ASTAP + W08, like step 9).
15. Sky photos in the viewer (owner 2026-12-14, "why am I debugging this"): before any hand-off, `node tests/live/standalone-gui/sky-viewer-check.mjs <port> <shots dir> <folder>` with `astro-id serve <folder> --port <port>` on a folder of real sky photos (planets, clusters, galaxies; licensed photos stay out of the repo). It solves the folder in the page, opens every photo in the viewer, prints the names drawn and saves a screenshot; it fails when a photo whose results hold names at 65+ draws none. Look at every screenshot.
14. Standalone panel (`astro-id serve`): `tests/test_local_*.py`, `tests/test_source_contract.py` (one contract over both Facet clients and the local source) and `tests/js/panel-local.test.js` run in CI like the rest.
15. Live GUI gate (gate 3), not in CI: `uv run python tests/live/standalone-gui/gate3.py` drives the real panel in Chrome on copies of the example frames and runs specs f to o: f (the round-1 sheet, moved to the round-2 rules), g (storyboard frames and ui-probe at 1180/1480/2950/390/dark), h (dirty profile: F5, slow and out-of-order loads), i (the main task filmed), j (a real-shape tree, `fixtures/realshape.py`: subfolders, an Export folder, phone GPS, long names, labels readable at 390/1180/1480), k (the profile ladder: the state older builds left, made by those builds with `tools/make_profile.py`), l (the current owner sheet, `ASTRO_GATE3_SHEET`: every row done by machine first; a row with no step fails) and n (lifecycle: the bare-port address, F5 five times, a server restart, a solve rejoined after F5, two tabs) and o (bug hunt 2 on screen: Apply tag with the box off, a time change after and during a solve, viewer choices reset on a new load). Every server it starts points `ASTRO_ID_LOCAL_DB`, `ASTRO_ID_LOCAL_LEDGER` and `ASTRO_ID_LEDGER` at scratch. It is the release gate: run before a build is handed over or after a panel change; it needs Playwright, Chrome and ASTAP. The round-0 specs a to e and `run.py` were retired on 2026-12-05 (they asserted albums and Save, which the owner removed; their flows are covered by f to o). Spec m (add-on mode on a Facet copy) is not built yet. See its README for the command.
