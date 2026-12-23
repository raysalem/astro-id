Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: Folder info site and zone fixes (B-P21 to B-P24)

Status: done 2026-12-22 (0.15.1) in worktree `astro-id-sitefix`, branch `site-fixes`, from 71591a8 (0.15.0). Not pushed.

Brief (owner 2026-12-22: "go" on the open items):
- B-P21 An emptied "Camera clock zone" in 1. Folder info is never saved (the old zone stays in astro-id.toml).
- B-P22 A folder site that is already set cannot be changed from the standalone page.
- B-P23 No checkbox for `share_site`; add one in Folder info, default off, one-line privacy tooltip, saved in
  astro-id.toml `[settings]`.
- B-P24 `astro-id site` and the page's site picker still use the online USGS elevation lookup (dropped for `--site` in
  0.13.2): remove it everywhere; elevation optional, typed, unknown by default (never "0 m" in text). Keep 0.15.0's
  intent in `site.py` (nothing goes online when offline; `geocode` keeps its offline check).

A parallel session (worktree `astro-id-polish`) edits the same page: page edits stay small and local to the Folder info
site and zone controls.

## Code read (step 2)
- `App.save_config` (`astro_id/facet/serve.py`) builds `extra` and calls `session.save_folder_config`, which sets
  `timezone` only `if opts.tz` (an empty box is "no change"); `save_album_config` drops None values.
  The page `opts()` always sends `tz` (the box, filled from the saved setup on load).
- `LocalSource.set_location` (`astro_id/sources/local.py`): a photo is skipped when `_site(p)` (the folder file's site)
  is set and `overwrite` is off; a folder whose photos are all skipped is in `kept_folders`, and `App.location` /
  `_save_site` leave it alone. The standalone page hides "also replace" (`#locOverwriteRow`), so a folder's own saved
  site can never be replaced there. The album case (B-P12: another folder's own site is kept) is right.
- `config.FolderConfig.share_site` and `capture.base` read `share_site` (0.13.2); `folderfile.FOLDER_KEYS` has no
  `share_site`, so it is written under `[settings]`. `App.folder_config` does not report it; no page control.
- `site.fetch_elevation` / `parse_epqs` / `EPQS`; `App._elevation`, `App.elevation` used by `App.location` when the
  text has no elevation; `site.run_site(elevation=fetch_elevation)` with "blank = 0" and "elev 0 m";
  `facet/install.NETWORK` lists `epqs.nationalmap.gov`; page `step1.looking_elev`; `batch.py --site` help text.
  0.15.0 added `if offline(): return None` to `fetch_elevation` and an offline refusal to `geocode`.

## Subtasks (owner: Claude, this session)
1. B-P21: `save_config`: a `tz` key that is present and blank removes `timezone` from each folder file and from the
   album setup (`save_album_config(..., drop=)`). Test `test_bp21_an_emptied_camera_clock_zone_is_removed`.
2. B-P22: `set_location` with `path_prefix`: the folder's own file site is what is being set, never a reason to skip
   a photo of that folder; the album case keeps B-P12. Tests `test_bp22_a_folder_site_already_set_can_be_changed`,
   updated `test_location_reports_the_folders_whose_photos_all_keep_their_site` (album scope).
3. B-P23: `folder_config` reports `share_site`; `save_config` takes `share_site` (true writes it, false removes it,
   default off); page checkbox `#shareSite` under the site controls with tooltip `finfo.share_site_tip`, filled in
   `drawFolderInfo`, autosaved; `opts()` sends it. Tests: Python round trip into `[settings]`; node markup and opts.
4. B-P24: remove `EPQS`, `parse_epqs`, `fetch_elevation`, `App._elevation` / `App.elevation`, the NETWORK host, the
   THIRD_PARTY entry; `run_site` asks "Elevation in metres (blank = unknown)" and keeps None; `App.location` keeps
   None; page says `step1.checking` (no `looking_elev`); `--site` help. Tests: `run_site` never uses the network and
   saves `elev_m` unknown; `api/location` without elevation keeps None; manifest without epqs.
5. Docs: ISSUES B-P21..B-P24, DETAILS row, GUIDE / REFERENCE / FEATURES / CONTRACT text, `docs/i18n-pending.md`;
   version 0.15.1 (pyproject, `__init__`, uv.lock), PAGE_VERSION 2026-12-22.1.
6. B-P32 to B-P34 (coordinator, from the panel-polish GUI run): own-GPS photos counted as kept and the same site
   idempotent (`LocalSource._own_position`), the 8 s save timed and traced to the removed lookup, the Site name
   caret at the start. Tests `test_bp32_...`, the no-network guard in `test_bp22_...`, panel-local "B-P34".
7. Gates: full pytest (`--basetemp` on D:), node suites, `check_docs`, `dev-notes/tools/check.py`; GUI by gui-tester on
   port 5020 with isolated state on D: at 1480 and 390; dev-notes-reviewer on the whole change.

Review:
- dev-notes-reviewer, pass, 2026-12-22, attempt 1, whole change: B-P21 to B-P24 correct, tests and docs true. Low risk
  taken as a DETAILS gotcha: an emptied zone box clears every folder of a multi-folder scope. Suggestion taken:
  `__release__` 2026-12-22.
- GUI (gui-tester, port 5020, isolated state and a D: copy): B-P21 to B-P24 pass at 1480 and 390, no console
  errors. Found: the Site name box kept the saved site's name for a new spot; fixed (a name the page filled follows
  the spot, a typed one stays) and rechecked at both widths.
- dev-notes-reviewer, pass, 2026-12-22, attempt 2, delta B-P32 to B-P34: set_location counting correct for folder
  and album scope, overwrite and idempotence; kept_folders unchanged. Noted, not changed: in an album without
  overwrite the same site again still counts as kept (B-P12 rule).

Verify: full pytest 1378 passed, 4 skipped; node bridge 46, panel 71, panel-local 88, i18n 13; check_docs 0 problems;
dev-notes check 0 errors (7 old length warnings). Every new test fails on 0.15.0 (run on an archive of 71591a8).
GUI at 1480 and 390 on port 5020: zone set and cleared, site A then B saved ("1 of 1 photo will get this location"),
"elevation unknown" and no "0 m" (also the viewer's Location tab after a solve), share_site ticked and unticked in
[settings], "8 of 9 photos will get this location (1 keep theirs)", Preview 52-62 ms and Save 110-128 ms, no
console errors. In-process timing on the same 9-photo folder: 0.15.0 Preview 2.03 s, 0.15.1 0.01 s.
