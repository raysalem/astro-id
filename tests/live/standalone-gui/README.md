# tests/live/standalone-gui: the standalone panel in a real browser (gate 3)

## Brief
Playwright specs that drive `astro-id serve --source local` in Chrome, on COPIES of the example frames (never a real
library). Not part of the default pytest or CI run: they need Node 22, Chrome and ASTAP. The round-0 specs a to e and
their runner `run.py` were retired on 2026-12-05: they asserted albums and Save, which the owner removed (A01, "astro-id
is not an organizer"); their flows run in f to o.

## Tests
- These are the tests; each step asserts and writes PASS or FAIL to `result-<spec>.txt`.
- Gaps: Chrome only; the File Explorer window itself (`api/pick/native`) is not exercised; spec m (add-on mode on a
  Facet copy) is not built yet.

## Gate 3 (mechanical GUI gate): specs f to o
`gate3.py` prepares its own fixture folders (copies of the example frames: two nights, a top folder with a subfolder
that has its own `astro-id.json`, a "phone" folder of small JPEG copies with GPS EXIF) and runs the gate specs. These
specs start and stop their own servers (helpers in `helpers/gate3.ts`), so a restart is a step inside a spec.

| Name | Kind | Use |
|---|---|---|
| `gate3.py` | script | fixtures (and the real-shape tree, the profile ladder for k), runs f to o, copies the human-review page, builds the GIF |
| `f-ray-sheet.spec.ts` | spec | the round-1 owner sheet, moved to the round-2 rules (album rows retired); three server sessions (folder given, no folder, library file missing) |
| `g-storyboard-probe.spec.ts` | spec | storyboard frames 01 to 07, ui-probe at every state and view, design census, flow metrics, 3 human-review cards |
| `h-dirty-profile.spec.ts` | spec | open loads nothing, F5, load box open and close, second clean browser, slow and out-of-order folder switch, unsaved results and F5 |
| `i-main-task-video.spec.ts` | spec | the main task filmed at 1180x880 (`main-task.webm`, `main-task.gif`) |
| `j-real-shape.spec.ts` | spec | a tree shaped like a real camera-card copy (`fixtures/realshape.py`): subfolders named, not loaded; viewer labels readable at 390/1180/1480; Export folder; phone GPS; long names; only-thumbs; nothing written outside the allowed set |
| `k-old-profile.spec.ts` | spec | per ref in `ASTRO_GATE3_PROFILES` (default `afa6398 810f2bb`): the state that build left (`tools/make_profile.py`, made by the old build itself) opens in this one: Previous runs recounted, saved labels and site back, no re-solve |
| `l-ray-sheet.spec.ts` | spec | the current owner sheet (`ASTRO_GATE3_SHEET` = that TEST.md): one step per row id (L1...); a row with no step fails |
| `n-lifecycle.spec.ts` | spec | the bare-port address and cookie, F5 five times, a restart on the same port, a solve rejoined after F5 and lost after a restart ("Solve the N photos left"), two tabs |
| `o-hunt2.spec.ts` | spec | bug hunt 2 as the page shows it: R2-08 Apply tag with the box off, R2-03 a time change after and during a solve, R2-09 viewer choices reset on a new load and F5 |
| `fixtures/realshape.py` | fixture | builds the real-shape tree from the example frames; one real solve is cached for the 15 sidecars |
| `helpers/ui-probe.js`, `helpers/ui-probe.helpers.ts`, `helpers/human-review-reporter.ts` | kit | copies of the shared UI kit (`expectCleanUI`, flow metrics, `captureForHuman`); unchanged |
| `helpers/gate3.ts` | helper | server start and stop, page with guards, panel actions, `probeState` (five views), row results |

Run: `uv run python tests/live/standalone-gui/gate3.py [--spec f ...] [--out <folder>]` (set `ASTRO_GATE3_SHEET` for l; unset, `--spec l` stops with a message and a full run skips l loudly and exits 3). Output in `--out` (default
`<work>/out`): `shots/` (storyboard frames `01-entry.png` to `07-reopen.png` and their `-1480`, `-2950`, `-390`,
`-dark` variants; more in `shots/extra/`), `probe-results.json`, `flow-metrics.json`, `facts-*.json`, `result-*.txt`,
`human-review.html`, `main-task.gif`. Traces of failed specs: `<work>/pw-results/`.

- `api/pick/native` never reaches the server in these specs (it would open a real folder window on the desktop):
  `openPage` answers it as cancelled; row 7b replaces the answer with the server's own load of a fixture folder.
- Views: 1180x880, 1480x1100, 2950x1100, 390x844, and dark at 1180x880.
- A layout fact is asserted by geometry (box width, position, inside the viewport), never by a class name.
