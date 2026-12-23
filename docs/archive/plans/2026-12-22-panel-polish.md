Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: Panel polish from the 0.13.0 GUI run (B-P25 to B-P31)

Status: built and reviewed 2026-12-22 in worktree `astro-id-polish`, branch `panel-polish`, from 71591a8 (0.15.0). Not pushed.
Version: left alone (the integrator bumps); these changes are for 0.15.2.

Brief (owner, 2026-12-22: "go" on the open items): the polish items of docs/TODO.md "Panel polish from the 0.13.0
GUI run" and the 0.13.0 recheck, re-checked on 0.15.0 first. A parallel branch (`astro-id-sitefix`) owns the Folder info
site and zone controls (site save, camera clock zone, share_site, USGS lookup, elevation text): not edited here
except two isolated lines in `locApply` (B-P31 a, b), named in the merge note below. The "unknown elevation shows
0 m" item belongs to that branch.

## Re-check on 0.15.0 (`astro-id-0.15.0-71591a8`, port 5021, D: copy of the test folders)
| Id | Item | Still there? | Seen |
|---|---|---|---|
| B-P25 | File line names astro-id.json after a save migrated it | yes, through the writes that do not answer the page's autosave (Set for this photo into the folder file, the solve's clock warning, a site save before a reload); the notes autosave alone updates it | before any save the line says "Saved as you change it, in .../astro-id.json": the next change goes to astro-id.toml |
| B-P26 | Folder notes box narrow | yes | 159 px at 1480 and at 390, placeholder clipped ("where, when, what (saved") |
| B-P27 | Step 1 heading wraps at 390, status repeats "(optional ...)" | yes | "Folder info" breaks over two lines; `loc.no_gps` ends "(optional: only for the Moon and planets)" and `loc.needed` starts "optional:" |
| B-P28 | Mixed-folder warning in the Time tab of a photo with its own time | yes (by reading `timeLines0`: `mix` is added whatever the time rule) | |
| B-P29 | Tab-busy message twice | yes | a load from a second tab: the same text in `#loadinfo` and in the load's own line (`#localMsg`/`#typedMsg`) |
| B-P30 | Thumbnail 404 burst on a fast folder switch | yes (by reading): the thumbnail queue keeps the old folder's requests | |
| B-P31 | (a) Plate solve folds shut when a site save ends; (b) disabled Solve gives no reason; (c) Time tab rows stale after Set/Clear; (d) "Set the location (step 1)" inside step 1 | (a) yes: s3 open before, closed after; (b) yes: disabled, no title, no line; (c) yes by reading; (d) yes (`auto.zone_guess`) | |

## Code read (step 2)
- Page `drawFolderInfo`, `autosave` (`astro_id/facet/static/index.html`): the file line is `fcfg.file` (the file read),
  or `r.written[0]` after a notes/time autosave.
- `App.folder_config` (`astro_id/facet/serve.py`), `config.find_config`, `config_target`, `home_dir`
  (`astro_id/config.py`): `config_target` creates the add-on's home entry, so a read-only listing cannot call it.
- Page step 1 markup and CSS (`details.step > summary`, `.st`), `locBadge`, en.json `loc.no_gps`, `loc.needed`.
- Page `timeLines0`, `mixText`, `TIME_RULE`, `p.info.time` (`photoinfo.summary`).
- Page `api()`, `localLoad`, `pickNative`, `loadScope`, `manualLoad`; server `_tab_refusal`, `TAB_BUSY`, `TAB_LOST`.
- Page `queueThumb` / `pumpThumbs`, `loadBegin`; bridge `makeApi.send` / `blob`; server `App.thumb` (404 for a path
  not in the held set).
- Page `locApply`, `openOnly`, `savePhotoInfo`, `drawPhotoTabs`, `setLines`, `rowDone`, `drawAuto` (`auto.zone_guess`).

## Subtasks (owner: Claude)
1. B-P25: `config.target_file(folder)` (where the next save goes, never creates anything); `folder_config` adds
   `target` and `read_from`. The page's file line names the target; when the file read is another one (an older
   astro-id.json, or a file beside the photos in add-on mode) it adds "Until then the older <name> is read."
   (`finfo.read_until`); a save marks the folders it wrote (`savedTo`, from the autosave and Set for this photo).
   Test: test_photo_notes / new test that `target` is the toml for a json-only folder; panel test for the line.
2. B-P26: the notes label and box take the row's width (`#folderNotes` flex 1, min-width 0). GUI check of the width.
3. B-P27: summary title spans never wrap; under 561 px the heading shows "(optional)" (`step1.optional_short`);
   `loc.no_gps` and `loc.needed` lose the repeated "optional" words. Panel test on the badge text.
4. B-P28: `timeLines0` leaves the folder's mixed-cameras line out when the photo has its own time (`p.info.time`,
   rule photo_file / folder_photo / xmp / hint, a photo offset, or a time corrected in Facet). Panel test.
5. B-P29: a tab refusal is said once: `#loadinfo` keeps the full text; the load's own line stays empty and other
   lines say `tab.not_here` ("Not done here: astro-id is in use in another tab (see the top of the page)."); the
   load paths no longer overwrite `#loadinfo` with it. Panel test.
6. B-P30: thumbnail requests carry an AbortSignal; a load start (`loadBegin`, the native pick) aborts them and empties
   the queue; a queued image no longer in the page is skipped; `send` does not count an aborted fetch as a failed one.
   A load that ends without new rows asks again for the shown rows' thumbnails (`resumeThumbs`).
   Bridge test (abort is not a failure) and panel test (queue emptied, stale result ignored, resume).
7. B-P31: (a) `locApply` restores the steps that were open before the reload instead of `openOnly(1)`; (b) while a
   site is written Solve is disabled with a title and line "Saving folder info..." (`solve.wait_save`); (c) after
   Set or Clear in the viewer, the Time / Location tab adds "Until Solve again: the rows above are from the last
   solve and will change after Solve again" until that photo's next saved solve; (d) `auto.zone_guess` says "Set the
   site above or the camera clock zone" instead of "Set the location (step 1)". Panel tests.
8. Docs: ISSUES B-P25 to B-P31 (index rows + records), DETAILS decision row, TODO line closed, i18n-pending, plan status.
9. Gates: full pytest, node suites, check_docs, dev-notes check; GUI by gui-tester on port 5021 at 1480 and 390.
10. Review: dev-notes-reviewer on the whole change.

## Merge note (parallel branch `astro-id-sitefix`)
- `locApply` (site save) gets two small edits: the steps kept open (a) and `holdSolve(true/false)` (b). If the other
  branch rewrites `locApply`, keep its body and re-apply these two calls.
- `folder_config` gains `target` and `read_from` beside `file`.

Review:
- dev-notes-reviewer, changes needed, 2026-12-22, attempt 1, whole change: correctness sound, suites pass; fix:
  stopThumbs on a cancelled, refused or failed load left the old rows without thumbnails (now `resumeThumbs`), and
  the `tab.not_here` wording now matches this plan.
- dev-notes-reviewer, pass, 2026-12-22, attempt 2, whole change: thumbnail resume after a cancelled, refused or
  failed load added and the tab.not_here wording aligned; node suites green (panel 75, local 87, bridge 47).

Verify: full pytest 1374 passed, 4 skipped; node bridge 47, panel 75, panel-local 87, i18n 13; check_docs 0
problems; dev-notes check 0 errors. GUI (gui-tester, port 5021, isolated state, D: copy of the test folders, build
`astro-id-0.15.0-71591a8+`) at 1480 and 390: all seven items pass, 0 thumbnail 404s over 6 fast switches per width,
no console errors but the intended 409 of the two-tab check.

Seen in the GUI run, not in this change's scope (for the owner or the site branch): after a site save the green line
says "0 kept their own" while the status says "1 with their own GPS"; the site save takes about 8 s; the Site name box
shows its text scrolled ("ky tests (mixed outings)"); Solve again on one photo then reads "Done: 9 of 9 solved";
a time set for a photo whose planets date it differently shows "dated from the planets" with no word that the set
time was overruled; the step 1 status is cut with an ellipsis at 390 px (full text only in a tooltip).
