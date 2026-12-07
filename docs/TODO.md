# TODO

Backlog, one line each. Status as of 2026-11-15 (main = 8c8ee5c, the Moon release). Closed items and older per-work-stream detail: [archive/TODO-history-2026-11.md](archive/TODO-history-2026-11.md).

## Needs the owner's check or call
- [ ] Open the Astro panel in Facet; expect "Updating Astro…" then the panel at page 2026-11-15.5 (Undo link, Sky labels switch, requirements line). Then the human checks in [TESTING](TESTING.md). · opened 2026-11-15
- [ ] Model D by eye on a Facet running the model D contract (the headless proof passed; see [ISSUES](ISSUES.md) P3). · opened 2026-11-15
- [ ] Location pick (Google Earth, confirm, last site) has no check on the current panel. · opened 2026-11-15
- [ ] Prune old worktrees and branches that are merged (integration, panel-undo, horizon-time-fix, safe-update, save-cut, p3-real-contract, local-main-work, release) once testing is done. · opened 2026-11-15
- [ ] Decide what to do with the `local-main-work` branch on the remote (its history holds a private address; no history rewrite without the owner's word). · opened 2026-11-15

## Engine
- [ ] Horizon-based time pin (foreground/sky boundary, fit altitude 0). Only the Moon pins `best_fit_time` today.
- [ ] Solve across photos to pin time and location together, with an error bar, offered as "Use" like Auto time. · opened 2026-11-15
- [ ] Twilight/foreground frames do not solve: a bright-object solve could match planets and 1st-magnitude stars at a known time.
- [ ] Badly defocused frames solve with RMS > 2 px: a donut-centroid detector would help.
- [x] Quality metrics grade some twilight frames C although they plate-solve at grade A ([ISSUES](ISSUES.md) B-E3, branch twilight-cull). · closed 2026-11-16
- [ ] Quality on a moonlit frame with trees (frame-7620) reads HFD 11.4 instead of 8.7: sky-through-foliage blobs are measured; add a foreground mask. · opened 2026-11-16
- [ ] The solve's own `stars.detect` keeps the edge-pinned background mesh (B-E3); aligning it moves `examples/expected.json`, so do it in its own change. · opened 2026-11-16
- [x] Label placement: names overlap (URSA MINOR / Little Dipper, CASSIOPEIA / W of Cassiopeia); near an edge the text should go inward; one collision pass shared by the burned copy and Facet's layer. Done 2026-11-16 on branch `label-placement` ([plan](plans/2026-11-16-label-placement.md)); merged into main 2026-11-16.
- [ ] RAW without a JPG (rawpy, half size) is untested on a real RAW-only folder; RAW solve is not clearly better than the JPG.
- [ ] astrometry.net fallback is implemented but untested (no key); Linux/macOS ASTAP discovery is minimal.
- [ ] Moon: a real camera photo at 250+ px with EXIF time and site; eclipse and thin-crescent handling; run `moon` from `label`/`solve` when a solve fails on a large disc. The first version is done (`astro-id moon`); the full list is under "What is left" in [the Moon plan](plans/2026-11-15-moon-features.md). · opened 2026-11-15

## Facet add-on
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
- [ ] The `tools/check_docs.py` link check and `dev-notes/tools/check.py` overlap; keep one in CI when the owner decides.

## Standalone mode (2026-11-18)
- [ ] Adapters for other tools through the photo-source protocol (`astro_id/sources/base.py`), or an MCP server speaking Facet's tool names, which `McpFacetClient` already uses.
- [ ] XMP export of tags and labels next to the JSON sidecar.
- [ ] Per-subfolder photo counts in `api/pick` (the page no longer shows the folder list since 2026-11-20; only scripts use it).
