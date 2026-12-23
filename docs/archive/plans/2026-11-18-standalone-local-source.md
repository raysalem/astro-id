Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: standalone mode behind a photo-source interface

Goal: the astro-id session panel runs fully standalone (no Facet server, URL or token) on photos from folders on disk,
and the code the panel and sync talk to is a formal photo-source interface, so other tools can plug in later.
Branch: `standalone` (worktree `astro-id-standalone`, from main b8d9db8). Planner: Claude (dev-notes agent).
Started 2026-11-18. Status: subtasks 1-7 done; whole change: reviewer, changes needed, 2026-11-18, attempt 1 (BEL in USAGE path, AGENTS Node row), fixed; reviewer, pass, 2026-11-18, attempt 2; waits for owner test (TEST.md); owner 2026-11-18: JSON sidecar now, XMP later; entry `astro-id serve --source local`). Owner decision 2026-11-18: standalone, no Facet attachment; other tools
pluggable later through a Facet-like API/MCP interface.

## Big picture
1. Project: astro-id names what is in night-sky photos; the Facet add-on (`astro_id/facet/`) serves a sandboxed
   panel and saves tags and sky labels over Facet's MCP/HTTP API.
2. Task: `astro-id facet serve` (standalone) still needs Facet for albums, listing, tags, labels and thumbnails.
   Persistence is only per-folder `astro-id.json` and the Facet-keyed ledger. Make the panel run with no Facet.
3. Touches: new `astro_id/sources/` (protocol, local source, local store); `astro_id/facet/serve.py` (App),
   `sync.py` (SyncContext), `cli.py`, `static/index.html` + `bridge.js`; tests; `docs/` (DETAILS, USAGE, REFERENCE,
   TESTING, FEATURES), `ANNOTATIONS.md`.
4. Nearby: no open plan names these files (plans of 2026-11-15/16 are all done or merged). TODO has no standalone item.
5. Main risk: `sync.py` and `serve.py` assume Facet semantics (manual vs AI tags, the 50-tag cap, `created_by`
   ownership, ledger keyed by URL). LocalSource must reproduce just enough of that, or the sync code needs a
   small seam. Second risk: any change under `astro_id/facet/` restarts the owner's running add-on, so work only in the worktree.

## Code read (Grep + Read; no language server in the new worktree)
Doc vs code: DETAILS says standalone `facet serve` "is how astro-id works with a Facet that has no add-on support";
in code it needs `client_from_env` + `Ledger` + `SyncContext.prepare()`, so a Facet. Fix that sentence in subtask 7.
- Methods shared by `FacetClient` and `McpFacetClient`: `url`, `can_login`, `server_version`, `features`, `job`,
  `list_photos`, `photo`, `albums`, `thumbnail`, `annotations`, `batch_add_tag`, `delete_tag`, `batch_remove_tag`,
  `set_location`, `put_annotation`, `delete_annotation`, `photo_page_url`. MCP only (sync guards them by `features()`):
  `annotations_summary`, `put_annotations_batch`, `status`, `mode`, `scoped`, `tools`.
- The panel reads `state.can_write`, `annotations`, `names_as`, `tags_via`, not `features()`. Facet leaks into `App`
  through `SyncContext.library`, `photo_row` (`facet_link`, `gps_source`), the ledger keyed by library and the album
  setup in the ledger meta table. `save_handoff` is an add-on restart aid, not persistence: recent loads is new.
- `index.html`: `init()` already works with no nonce; about 96 "Facet" wordings; `fillAlbums` calls `api/albums`;
  folder load = `manualLoad({path_prefix})`; `bridge.*` calls are guarded by `bridge && bridge.active`.

## Design
1. **Protocol** `astro_id/sources/base.py`: `PhotoSource` (`typing.Protocol`, `runtime_checkable` off; contract test
   does the checking). Core (every source): `key` (library id, replaces `library_key(client.url)`), `name`,
   `url` (display only, may be ""), `can_write`, `server_version`, `features`, `job`, `list_photos`, `photo`,
   `thumbnail`, `photo_page_url` (may return None), `set_location`. Optional, gated by `features()`:
   `albums` (`albums`), `tags` (`batch_add_tag`, `batch_remove_tag`, `delete_tag`), `annotations_put` /
   `annotations_read` (`put_annotation`, `annotations`, `delete_annotation`), `annotations_batch`,
   `annotation_summary`. A source without albums/annotations hides those controls. `FacetClient` and
   `McpFacetClient` get `key`/`can_write` properties (small, additive) and are otherwise untouched. `facet.client.FacetError`
   stays the error type (re-exported from `sources.base`).
2. **LocalSource** `astro_id/sources/local.py` + **LocalStore** `astro_id/sources/localstore.py`.
   - Photos: files under a folder (JPG/JPEG/PNG/TIFF plus the RAW suffixes `imageio` knows), sorted by EXIF
     capture date then name; rows shaped like Facet's (`path`, `filename`, `date_taken`, `category` = "astro" so the
     page default scope passes, `gps_latitude/longitude`, `manual_tags`, `tags` = []). `path_prefix` = folder;
     `limit` honoured. Cap 2000 as today.
   - Store: SQLite `local-library.sqlite` in `ledger.data_dir()` (env `ASTRO_ID_LOCAL_DB` overrides; tests use
     tmp). Tables: `albums(id, name, setup_json, created)`, `album_items(album_id, path, is_folder)`,
     `recent(id, label, kind, scope_json, loaded_at, count)` (cap 20, newest first, "load again" re-runs the scope),
     `tags(path, tag, created)`, `meta`. The sync Ledger (what astro-id wrote) is the existing `Ledger` class on a
     separate file `local-ledger.sqlite`, library key `local`; it is not the Facet ledger.
   - Truth lives beside the photos so it survives a lost DB: sky labels in a sidecar `<photo file name>.astro-id.json`
     (same folder; holds `{"version":1,"annotations":{...ANNOTATIONS payload...},"tags":[...]}`); site stays in
     the folder's `astro-id.json`. The DB indexes tags/annotations for speed and is rebuilt from sidecars on load.
     Tags are written only when the folder is writable; otherwise `can_write` is false for that folder (read-only message).
   - `thumbnail`: `imageio` decode (draft/half-scale for JPEG), PIL resize to 16-640, JPEG bytes; cache under
     `data_dir()/thumbs` keyed by path+mtime+size.
   - `set_location`: writes `site` into the nearest/own `astro-id.json` (`config`), same `{changed, skipped,
     scope, dry_run}` answer shape; album scope writes each member folder's file.
   - `features()`: `{albums: True, tags: True, gps: True, annotations_put/read: True, annotations_batch: False,
     model_d: False, plugin_tags: False, annotation_summary: False, standalone: True}`. With `model_d` False sync
     uses per-object tags (`tags_via = "local"`): cap/AI-tag checks become no-ops; verify in subtask 2.
3. **App seam**: `App.client` stays as the attribute name (alias `App.source`) to keep the diff small. `SyncContext`
   takes `library` from `client.key` when present (else `library_key(url)`), and `prepare()` skips legacy-db and
   Facet wording when `features().get("standalone")`. `App.albums`, `album_config`, `save_album_config` call the
   source when it owns albums (`source.album_setup(id)` / `save_album_setup`) instead of the ledger meta table.
   New handlers (standalone only, 404 otherwise): `api/recent` (list), `api/recent/load`, `api/local/albums`
   (create, add paths, remove, rename), `api/pick` (server-side folder picker: path entry plus a listing of
   subfolders of a typed path; no native dialog, so it works headless and in tests). `state` adds
   `source: {kind, name, features}` (`facet` stays for old pages). `photo_row` omits `facet_link` when the source
   returns no page URL.
4. **Entry**: `astro-id serve --source local [--folder P] [--port N] [--no-browser]` (new top-level subcommand in
   `astro_id/cli.py`, handler in `astro_id/sources/serve_local.py` that calls `serve.build(args, client=LocalSource(...),
   ledger=Ledger(local path))`). `--source facet` maps to today's behaviour. `astro-id facet serve` and `--addon`
   unchanged. Secret-URL and loopback guards reused as is.
5. **Panel**: standalone detected from `state.source.kind == "local"` (no bridge needed; `NONCE` empty already works).
   Add: path entry with a "Browse" list (via `api/pick`), "Add to album" and "Save as album" in the load card,
   an album picker backed by local albums with create/rename, a "Recent loads" list with "Load again". Hide
   Facet-only controls per `features()`: Facet-link column, "Save to Facet" wording becomes "Save" (source name
   from `state.source.name`), open-in-Facet and map buttons through the bridge. Sky-label sentence ("set from inside
   Facet") changes to a standalone note. Keep every Facet wording path when `kind == "facet"`.
6. **Out of scope** (noted only): adapters for Immich, digiKam and others through the protocol, or an MCP server
   speaking Facet's tool names (`search_photos`, `get_photo`, `add_tags`, `set_annotations`, ...). The protocol is
   written so `McpFacetClient` against any such server is already a source.

## Subtasks
| # | Subtask | Files / symbols | Owner | Depends | Review | Status |
|---|---|---|---|---|---|---|
| 1 | Protocol + `key`/`can_write` on both Facet clients; `SyncContext.library` and `prepare()` seam; `features()` keys documented; no behaviour change | new `astro_id/sources/{__init__,base}.py`; `client.py`, `mcp_client.py`, `sync.py` (`SyncContext.prepare`), `serve.py` (`App.state`, `photo_row`, `build`) | opus | - reviewer, pass, 2026-11-18, attempt 1, Facet mode unchanged; 567 pytest + 1 socket flake (passes alone), Node 31/36, docs clean | done 2026-11-18 |
| 2 | LocalSource + LocalStore + sidecar I/O + thumbnails + `set_location` | new `astro_id/sources/{local,localstore}.py`; reuses `ledger.data_dir`, `config`, `imageio` | sonnet | 1 | reviewer, changes needed, 2026-11-18, attempt 1, root guard bypass via path_prefix; unreadable sidecar overwritten; unlocked RMW; photo() raised; no e2e sync test; reviewer, changes needed, 2026-11-18, attempt 2, findings 1-8 closed; _site must match find_config; allow_root has no caller until subtask 4; reviewer, changes needed, 2026-11-18, attempt 3, set_location could write the root's config when a subfolder was chosen; reviewer, pass, 2026-11-18, attempt 4, all findings closed (90 pass, 4 skip) | done |
| 3 | Contract test suite, parametrised over FacetClient (fake_facet), McpFacetClient (fake_facet_mcp) and LocalSource; sync round-trip (save, re-read, undo) on LocalSource | new `tests/test_source_contract.py`, `tests/test_local_source.py`, `tests/test_local_sync.py`; patterns from `tests/fake_facet.py`, `fake_facet_mcp.py`, `test_facet_contract*.py` | sonnet | 1 (writes against the protocol; runs on 2) | reviewer, pass, 2026-11-18, attempt 1, behavioural over both Facet clients; fake album_id filter correct; local entry filled in subtask 2 | done |
| 4 | Serve wiring: local albums, recent loads, `api/pick`, `state.source`, `serve --source local` entry | `serve.py` (must wire `allow_root` from CLI folder args and the folder pick; `App.albums`, `album_config`, `save_album_config`, `list_photos`, `loaded_meta`), new `sources/serve_local.py`, `cli.py` | opus | 1, 2 | reviewer, pass, 2026-11-18, attempt 1, grants only on explicit use/album-load/recent-load; pick lists names+counts; Facet unchanged | done |
| 5 | Panel: standalone controls, features gating, wording; Node tests | `static/index.html` (`init`, `fillAlbums`, `manualLoad`, `loaded`), `bridge.js` (no change expected), `tests/js/panel.test.js` | sonnet | 4 | reviewer, pass, 2026-11-18, attempt 2, R1-R3 fixed; Facet/add-on unchanged except a harmless favicon 204; new strings escaped; 88 JS + 86 py green (after: 3 GUI leftovers fixed, 91 JS) | done |
| 6 | GUI check on a copy of the example frames (never a real library): load a folder, make an album, solve, save, restart the server, see recent loads and labels back | `tests/live/` script if needed | gui-tester (sonnet) | 5 | gui-tester, pass, 2026-11-18, round 2: 24/24 steps (tests/live/standalone-gui/run.py); round 1 found 13 issues, all fixed | done |
| 7 | Docs: DETAILS (decisions, gotchas, fix the standalone sentence), USAGE, REFERENCE (`serve --source`), TESTING, FEATURES, `ANNOTATIONS.md` (sidecar file), AGENTS.md part table (add `astro_id/sources/`), this plan | listed docs | planner (dev-notes agent) | 4-6 | pending | done |

Parallel: 2 and 3 in separate worktrees after 1 (no shared files); 4 then 5 (5 needs 4's endpoints); 1 and 4 both
edit `serve.py`/`sync.py`, never in parallel. Owner of the shared notes is the planner.
Every subtask is reviewed by `dev-notes-reviewer` (read-only) before it is marked done; whole change before the PR.

## Test plan
- Contract suite: every source returns rows with the keys the panel reads; `features()` keys are bools; list/photo/
  thumbnail round-trip; tag add/remove/delete idempotent; annotation put/read/delete round-trip when the feature is on;
  a feature that is off is not called by App (assert no call); `set_location` dry run changes nothing.
- LocalSource: sidecar written next to the photo and read back after the DB is deleted; read-only folder gives
  `can_write` false; albums and recent loads survive a restart; recent list capped and ordered; path traversal and
  paths outside the loaded folders refused by `thumbnail`/`photo`; example images only (`examples/`), no personal paths.
- Regression: the full existing suite, the Node bridge and panel tests, and `facet serve` / `--addon` golden tests
  (`test_facet_golden.py`, `test_facet_addon.py`) unchanged.
- Node: panel with `state.source.kind == "local"` and no nonce: recent list renders and "load again" posts the
  stored scope; album create; Facet-only controls hidden.
- Docs: `uv run python tools/check_docs.py`, `python dev-notes/tools/check.py`.

## Risks
- Facet-shaped assumptions in sync (cap 50, AI vs manual tags, `created_by`, `plan_photo`) giving wrong results on
  LocalSource. Mitigation: LocalSource returns `tags: []` and manual tags only; contract + sync round-trip tests.
- Page regressions in Facet mode from the wording changes: gate by `source.kind`, keep golden/panel tests.
- Local server reads arbitrary paths: restrict to folders the user loaded or typed, loopback + secret URL as today,
  refuse paths that resolve outside (symlinks, `..`); `api/pick` lists directories only, never file contents.
- Windows path forms (backslash, UNC) in keys and sidecar names; normalise as `facet.sync.to_local` does.
- Public-safe: test fixtures from `examples/` or generated tiny images; no real paths.

## Subtask 1 notes (2026-11-18)
- Done: `astro_id/sources/{__init__,base}.py` (`PhotoSource`, `feature_on`, ...); `kind`/`name`/`key`/`can_write` on both
  Facet clients; `SyncContext.prepare()` keys the ledger by `client.key`, `features()["standalone"]` = no Facet.
  `tags`/`gps` are "on when absent" (not added to the `/api` client: `facet_assessment` reads `tags`).

## Subtask 2 notes (2026-11-18)
- Done: `astro_id/sources/{localstore,local}.py`, `tests/test_local_source.py`; `local_env` filled in
  `tests/test_source_contract.py` (17 pass, 1 skip). `kind` "local", `name` "Local folders", `key` "local".
- Review fixes: only `allow_root` grants a root; `photo()` None outside; an unusable sidecar is a 409, never overwritten;
  one lock per read-change-write; links not walked; `set_location` writes only inside the chosen folder (nearest
  `astro-id.json` or a new one), refuses a single-file root; bad album id is a 404. `date_taken` is EXIF only.

## Subtask 4 notes (2026-11-18)
- Done: `astro-id serve [--source local|facet] [FOLDER ...]` (`sources/serve_local.py`); `App.LOCAL_ROUTES` (404 for
  Facet): `api/pick`, `api/pick/use`, `api/local/albums`, `api/recent`, `api/recent/load`; `state.source` {kind, name,
  features, roots}. Tests: `tests/test_local_serve.py`. Grants: CLI folders, "use this folder", album "load", "load again".

## Subtask 5 notes (2026-11-18)
- Attempt 1: `index.html` local mode (`LOCAL`, `.facet-only`): Recent, picker, typed path lead, Albums fold; `panel-local.test.js`.
- Attempt 2 (review R1-R3, GUI G1-G13, owner defaults D1-D3): POSIX crumbs; no fake 404 claim; every facet-only id
  checked; picker roots are folders only, name + path; local help (`helpLocal`); export step renumbered 5; a new load
  resets table/solve/results/culling; setup line follows edits and counts "location: N of M"; damaged sidecar marked
  (`sidecar_problem` in rows) and in plain words; local times; mode label; no Recent for 0 photos; favicon 204; the
  load box folds (Change); the first command-line folder loads at once (`state.source.start`).
- Kept GUI net: `tests/live/standalone-gui/` (`run.py`, specs a-e). Deviation: `api/pick` counts photos for the shown folder only.

- 2026-11-19, owner ask during test: a File Explorer folder picker. `api/pick/native` opens the system folder window (Tk in a child process, one at a time, 15 min timeout) and loads the choice through `pick_use`; button "Browse with File Explorer..." above the in-page list. Tests: two in `tests/test_local_serve.py`, five in `tests/test_native_pick.py`. Review: dev-notes-reviewer, changes needed, 2026-11-19, attempt 1 (child `-I` dropped PYTHONIOENCODING so non-ASCII paths broke: now -X utf8 + byte write; stray BOM in REFERENCE; busy/timeout/error tests), fixed; dev-notes-reviewer, pass, 2026-11-19, attempt 2.
- 2026-11-19, owner ask: open by port alone. `GET /` forwards to the secret page only for a user-started load (Sec-Fetch-Site none); 404 for other sites. Tests: 7 in `tests/test_local_serve.py`. Decision rows in DETAILS (also the native picker). Review: dev-notes-reviewer, changes needed, 2026-11-19, attempt 1 (no leak; docs said local only though `facet serve` too; local-process residual unstated; Host-403/HEAD/POST tests), fixed; the HEAD test showed the standalone handler has no do_HEAD (501), so the forward is GET only; dev-notes-reviewer, pass, 2026-11-19, attempt 2.
- 2026-11-19, owner ask: a version on the page. `state.build` + header badge; version 0.2.0; PAGE_VERSION 2026-11-19.1 (also covers the picker's page edit). Tests: bridge `versionLabel`, `test_state_carries_astro_id_build_for_the_header_badge`. The git lookup runs on the first api/state, not at import (name `build_badge`; `build` is the server builder). Four add-on teardown failures in the full run are pre-existing: ISSUES B-T1. Review: dev-notes-reviewer, pass, 2026-11-19, attempt 1 (non-blocking GIT_OPTIONAL_LOCKS=0 and DETAILS wording, both applied).
- 2026-11-20, owner ask: no folder list; Browse, previous runs or albums. Page only (index.html markup, script, help, CSS; PAGE_VERSION 2026-11-20.2); `api/pick` kept. Tests: panel-local (4 list tests out, 2 in), GUI specs moved to the typed path (gui-tester, 5 specs / 20 steps pass, screenshots reviewed); Albums heading styled as a peer of Previous runs; version 0.2.1. Review: dev-notes-reviewer, pass, 2026-11-20, attempt 1.
- 2026-11-20, owner ask: "turn off hierarchy path search, don't do sub folders". `config.find_config` reads the folder's own `astro-id.json` only (engine, CLI, add-on and local source alike); a folder load lists only the photos directly in it (`LocalSource._scan` uses `os.listdir`, `_is_link` removed); `set_location` writes the photo's own folder's file. Tests rewritten: test_local_source (8), test_local_serve (5), test_source_contract local env (one folder, no site), test_session, test_site. Docs: DETAILS decision row, MANUAL,
  REFERENCE, CONTRACT. Review: dev-notes-reviewer, changes needed, 2026-11-20, attempt 1 (CONTRACT.md
  `--save-folder-config` line still said a parent's file is copied: fixed; docstring re-wrapped).
