Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Location and time setup (standalone)

Status: done 2026-11-20 (review passed, attempt 2). Owner asks made while testing the standalone panel on :5005:
"what does check mean for location", "can you get gps from jpg too", "offset should be zero, and starting gps can be
anything", "in stand alone mode, need to be able to create a config file for albums and saving locations", "instead
offset can compute current time and device time".

Builds on `2026-11-18-standalone-local-source.md` (folder-only settings, 2026-11-20: a folder's own `astro-id.json`
only, no subfolders).

## Decisions (owner's asks, details chosen by the agent)
- D1 Check: the button only previews (coordinates, elevation, folder, how many photos change); nothing is written until
  Confirm. Renamed "Preview"; Confirm becomes "Save location".
- D2 GPS from photos: a JPG that carries EXIF GPS (phone shots do; the Sony frames do not) offers its position. The
  page shows "From photo GPS: lat, lon (N photos)" when photos in the loaded folder have GPS; one click fills the box,
  and Save location writes it to the folder's `astro-id.json` as usual. The engine keeps one source of truth: the
  folder file. The value offered is the median of the photos' GPS.
- D3 Defaults: an empty offset means 0 (the clock was right); the placeholder shows `0`, not an example value. The
  location box starts empty unless the folder has its own site or its photos have GPS; a remembered site is one
  click away (saved locations, D4), never filled in by itself.
- D4 Saved locations: Save location also keeps the named site in a list (local store, meta key `sites`), shown as
  "Saved locations" buttons; one click fills the box; each can be removed. Standalone only.
- D5 Album setup: an album keeps its own setup (offset, ± minutes, timezone, site) in the local store
  (`albums.setup_json`, already there), not in a photo folder, because an album spans folders. Loading an album shows
  it; Save location on an album also stores the site in the album setup (and still writes each folder's file, since
  the solve reads those).
- D6 Offset from the camera clock: "Camera clock now" field (prefilled with the computer's time) + "Compute": the user
  types what the camera shows now; offset = computer time - camera time, rounded to the minute, put in Offset.

## Subtasks (owner: main agent; reviewer: dev-notes-reviewer)
1. D1 + D3 page wording and defaults (`index.html`, PAGE_VERSION bump; panel tests).
2. D2 EXIF GPS: `exif_cache` gains GPS (schema add column), rows carry `exif_gps`; page offer (`local.py`,
   `localstore.py`, `index.html`; tests).
3. D4 saved locations: store + route `api/local/sites` (list, add, remove); page list (tests).
4. D5 album setup carries the site; shown on album load (tests).
5. D6 compute offset (page only, pure function in `bridge.js`; bridge test).
6. Docs: USAGE, FEATURES, REFERENCE, DETAILS rows; TEST sheet rows; GUI net spec.

## Execution notes (2026-11-20)
- D1-D6 done. Files: `astro_id/sources/localstore.py` (`exif_cache.gps`, store version 2, `cached_exif`/`cache_exif`,
  `sites`/`save_site`/`remove_site`, `SITES_KEY`, `SITES_CAP`), `astro_id/sources/local.py` (`_gps`, `_capture_exif`,
  `_exif`; rows carry `photo_gps`), `astro_id/facet/serve.py` (`local_sites`, route `api/local/sites`; confirmed
  `location` saves the named site and an album's site; `photo_row` passes `photo_gps`; PAGE_VERSION 2026-11-20.3),
  `astro_id/facet/static/bridge.js` (`offsetFromClocks`, `medianGps`), `index.html` (Preview / Save location,
  From photo GPS, saved locations in the standalone block, Camera clock now + Compute offset, no prefill from a
  remembered site, album site first). Version 0.2.2.
- Tests: test_local_source (saved sites, GPS cache migration, rows carry photo GPS), test_local_serve (saved site and
  album site through api/location; photo_gps on page rows), bridge (offsetFromClocks, medianGps), panel-local (saved
  locations, markup); GUI spec a-first-session uses the new button names.
- Docs: USAGE, FEATURES, REFERENCE, CONTRACT, DETAILS row. TEST sheet rows 10-14 are in the owner's private
  dev-notes TEST.md (outside the repo; this repo's suites doc is docs/TESTING.md, unchanged: no new suite).
- Review: dev-notes-reviewer, changes needed, 2026-11-20, attempt 1 (FEATURES rows missing: added). Suggestions
  taken: a GPS fix without N/S or E/W is ignored; a non-finite altitude is dropped; the camera clock prefill refreshes
  when 2. Time opens. Not taken: CONTRACT.md and REFERENCE.md D4 length warnings (already over before this change).
- Review: dev-notes-reviewer, pass, 2026-11-20, attempt 2 (142 py, 94 js pass; docs check clean).
