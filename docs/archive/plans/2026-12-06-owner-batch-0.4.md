Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Owner batch 2026-12-06 (0.4.0)

Status: in progress. Owner requests, 2026-12-06, verbatim in the session; each item states the default taken.

| # | Request | Default taken | Files | Test |
|---|---|---|---|---|
| 1 | Version id is name-semantic-sha | Header shows `astro-id-X.Y.Z-sha` (`+` = uncommitted; no sha outside a checkout). Release date moves to the tooltip. Semver: this batch adds features, so 0.4.0. | `bridge.js` `versionLabel`, `index.html` | bridge versionLabel test; spec n1 |
| 2 | Stars: a menu to pick the faintest magnitude | A "Faintest star" menu under Stars in the viewer: magnitude 1, 2, 3, 4, 4.5 (all named; the engine names stars to 4.5). View key `star_mag`; applies to the star group only (planets and deep-sky objects keep their own limit). Saved with the folder's view; Export follows. Works on labels already saved (they carry `values.mag`). | `export.py` `settings`/`visible_items`, `serve.py` `sky_view`, `bridge.js` `sanitizeView`, `index.html` viewer | pytest export filter; panel-local; gate 3 |
| 3 | Location: type a place name ("grand palisades"), press Google Maps | Step 1 field takes a place name. Google Maps / Google Earth open a search for the typed text (not a blank map). A "Find" button looks the name up (OpenStreetMap Nominatim, the standard free geocoder; only the typed text is sent, with a generic client name) and lists up to 5 places; picking one fills the coordinates, then the usual Preview. | `index.html` step 1, `serve.py` route `api/local/geocode` | pytest with the HTTP call stubbed; panel-local |
| 4 | Plate solve: a quick "is this a sky photo?" pass, or let the user mark skip | Before ASTAP, a quick check on a small copy of the photo (dark sky background and enough point stars). Photos that fail it are marked "skipped: not a sky photo" without running ASTAP; each row has a "Solve anyway" link. | engine quick check, `serve.py` solve loop, `index.html` rows | pytest on example sky frames (pass) and non-sky (skip); gate 3 |

Out of scope: real phone photos with GPS (owner can load his own folder; no copies of real photos in tests).
