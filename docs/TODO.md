# TODO

Backlog, one line each. Status as of 2026-11-15 (main = 8c8ee5c, the Moon release). Closed items and older per-work-stream detail: [archive/TODO-history-2026-11.md](archive/TODO-history-2026-11.md).

## Needs the owner's check or call
- [ ] Open the Astro panel in Facet; expect "Updating Astro…" then the panel at page 2026-11-15.5 (Undo link, Sky labels switch, requirements line). Then the human checks in [TESTING](TESTING.md). · opened 2026-11-15
- [ ] Model D by eye on a Facet running the model D contract (the headless proof passed; see [ISSUES](archive/ISSUES.md) P3). · opened 2026-11-15
- [ ] Location pick (Google Earth, confirm, last site) has no check on the current panel. · opened 2026-11-15
- [ ] Prune old worktrees and branches that are merged (integration, panel-undo, horizon-time-fix, safe-update, save-cut, p3-real-contract, local-main-work, release) once testing is done. · opened 2026-11-15
- [ ] Decide what to do with the `local-main-work` branch on the remote (its history holds a private address; no history rewrite without the owner's word). · opened 2026-11-15

## Engine
- [ ] Stack representative mode: a photo with its own time or site (`<photo>.astro-id.toml`, `[photos]`) should never be a stack copy reusing another frame's bodies (Fable, plan 2026-12-20-photo-notes; the default `--stack-mode all` is not affected). - opened 2026-12-20
- [ ] Notes (folder and per photo) in `astro-id-report.csv` and the results file; RAW/JPG twin keys in `[photos]` (plan 2026-12-20-photo-notes). - opened 2026-12-20
- [ ] Add-on mode: warn when an `astro-id.toml` beside the photos is ignored because the data-home entry has one (Fable, plan 2026-12-20-photo-notes). - opened 2026-12-20
- [ ] Add-on mode: a `<photo>.astro-id.toml` beside the photo outranks the `[photos]` entry the viewer writes there; say so in `info.problem` (review 2026-12-20). - opened 2026-12-20
- [x] Panel polish from the 0.13.0 GUI run (plan 2026-12-20-photo-notes): file line, notes box, step 1 heading, mixed-folder warning, tab-busy message, thumbnail 404s, and the 0.13.0 recheck items: [ISSUES](archive/ISSUES.md) B-P25 to B-P31, [plan](archive/plans/2026-12-22-panel-polish.md). The "unknown elevation shows 0 m" item: fixed in 0.15.1 (B-P24), merged in 0.15.2. - opened 2026-12-20 · closed 2026-12-22
- [ ] Owner's call: the XMP description shows only as the Photo notes placeholder; a visible read-only line and the info box are the alternative. - opened 2026-12-20
- [ ] Facet proposal: Facet's XMP export writes `exif:DateTimeOriginal` (with offset) and GPS, so standalone astro-id reads them from the sidecar (plan 2026-12-20-photo-notes). - opened 2026-12-20
- [ ] Planet positions in `identify.body_positions` are apparent (aberration) against an astrometric solve: up to ~20" (13-30 px on a 0.6"/px telephoto). Switch to astrometric once the star-marker and label branches have merged (DETAILS gotcha 2026-12-15). - opened 2026-12-15
- [ ] Planet date search for a photo whose EXIF date the sky contradicts (a camera never set): today only photos with no EXIF time are searched (plan 2026-12-15-planet-date). - opened 2026-12-15
- [ ] Horizon-based time pin (foreground/sky boundary, fit altitude 0). Only the Moon pins `best_fit_time` today.
- [ ] Solve across photos to pin time and location together, with an error bar, offered as "Use" like Auto time. · opened 2026-11-15
- [ ] Twilight/foreground frames do not solve: a bright-object solve could match planets and 1st-magnitude stars at a known time.
- [ ] Badly defocused frames solve with RMS > 2 px: a donut-centroid detector would help.
- [x] Quality metrics grade some twilight frames C although they plate-solve at grade A ([ISSUES](archive/ISSUES.md) B-E3, branch twilight-cull). · closed 2026-11-16
- [ ] Quality on a moonlit frame with trees (frame-7620) reads HFD 11.4 instead of 8.7: sky-through-foliage blobs are measured; add a foreground mask. · opened 2026-11-16
- [ ] The solve's own `stars.detect` keeps the edge-pinned background mesh (B-E3); aligning it moves `examples/expected.json`, so do it in its own change. · opened 2026-11-16
- [x] Label placement: names overlap (URSA MINOR / Little Dipper, CASSIOPEIA / W of Cassiopeia); near an edge the text should go inward; one collision pass shared by the burned copy and Facet's layer. Done 2026-11-16 on branch `label-placement` ([plan](archive/plans/2026-11-16-label-placement.md)); merged into main 2026-11-16.
- [ ] RAW without a JPG (rawpy, half size) is untested on a real RAW-only folder; RAW solve is not clearly better than the JPG.
- [ ] astrometry.net fallback is implemented but untested (no key); Linux/macOS ASTAP discovery is minimal.
- [ ] Moon: a real camera photo at 250+ px with EXIF time and site; eclipse and thin-crescent handling; run `moon` from `label`/`solve` when a solve fails on a large disc. The first version is done (`astro-id moon`); the full list is under "What is left" in [the Moon plan](archive/plans/2026-11-15-moon-features.md). · opened 2026-11-15

## Facet add-on
- [ ] Facet add-on rights (waiting on Facet): released Facet 1.34.0/1.35.0 add-on manifests accept only photos.read and gps.write, so `facet install` and the panel are refused there; `facet sync` with a login works. Facet's maintainer approved widening add-on rights on Facet #505 (2026-12-25); when the change merges, set the manifest to its final permission names and call the tool stock gps.write maps to (`set_location`; astro_id/facet/mcp_client.py calls `set_gps`). Test 1.35.0. - opened 2026-12-26
- [ ] Facet frozen (owner 2026-12-23: "stop facet development and focus on astro id and rig"). Work against facet-1.33.1-8209a066c, contract PLUGIN_BOUNDARY v0.6.12. Blocked on a Facet change: clearing a folder site in Facet mode (#21; batch_gps cannot clear a position). Never read photos.thumbnail directly (upstream 1.34.0 moves thumbnails). - opened 2026-12-23
- [ ] Panel results are lost on a full page reload; restore the last solve from the server's job state (the held photo set already restores).
- [ ] (for Facet session) Gate 3 recheck of B-P15 on a test copy: Plate solve, Save setup and Save location without the NAS guard's `api/save-config` answer and `overlay_dir`; the photo folder listing is unchanged and the setup and report appear under the ledger folder's `folders/`. · opened 2026-12-05
- [ ] CLI `astro-id facet undo` still uses the older `remove_all`; call `sync.undo`.
- [ ] Delete the TEMPORARY env-file credential path in `addon_credentials()` and the `--legacy-db` writer once Facet ships add-on tokens and the annotations route.
- [ ] Plugin tags through `POST /api/photos/plugin_tags` once its body is pinned.
- [ ] Self-update does not sync dependency changes (`pyproject`); `index.html`/`bridge.js` edits are not in the update fingerprint.
- [ ] Firefox check of the sandboxed page; cancel button and SSE instead of polling.
- [ ] Facet side (asks, not astro-id code): album id for a photo opened from an album; browsed folder in the context; `server_version` empty from a checkout; a supervisor `restart` or bridge `restart_addon`; Windows Stop leaving uv children.
- [ ] Phone use is not recommended (the panel needs width): say "use a desktop-width window" in Help next time the text is touched.
- [ ] Optional: a simple drag-and-drop app on top of `astro-id label`.

## Docs
- [ ] Third-party notices: confirm the README lists the licenses of downloaded data (OpenNGC CC-BY-SA, Stellarium constellation lines GPL-2, Hipparcos, DE421).
- [ ] DETAILS: the dated sections stop at 2026-11-11 for the add-on design; fold in model D, the keeper and safe update (see FEATURES).
- [ ] The `tools/check_docs.py` link check and dev-notes `tools/check.py` overlap; keep one in CI when the owner decides.

## Standalone mode (2026-11-18)
- [ ] Adapters for other tools through the photo-source protocol (`astro_id/sources/base.py`), or an MCP server speaking Facet's tool names, which `McpFacetClient` already uses.
- [ ] XMP export of tags and labels next to the JSON sidecar.
- [ ] Per-subfolder photo counts in `api/pick` (the page no longer shows the folder list since 2026-11-20; only scripts use it).
