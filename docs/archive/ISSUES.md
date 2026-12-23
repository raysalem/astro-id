Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Issues

Bug records. Entries named B-E (engine), B-P (panel) and B-G (gaps the golden harness found, plan 2026-12-15-golden-gaps) keep the 7-step debug record (triage, narrow with a delta, document, hypotheses, test, review, verify).


## Index

| Id | Title | Status | Tracker |
|---|---|---|---|
| B-P1 | Panel: "Facet's view changed" always shown; opening by hand loaded the whole library | fixed | |
| B-P2 | Album "Astro" loads 0 photos | fixed | |
| B-P3 | Step 2 still said "18 without GPS" after Confirm | fixed | |
| B-P4 | Tag overload: one manual tag per detected object | fixed | |
| B-P5 | Plate solve "failed" on album "Astro test | fixed | |
| B-P6 | Opening the Astro panel loses the photo that was open | fixed | |
| B-P7 | Panel does not say whether an album is loaded, and the loaded block reads as the album on  | fixed | |
| B-P8 | "Astro was updated: stop and reopen it" after every code change | fixed | |
| B-P9 | Panel says "Nothing loaded yet." for an album that is loaded | fixed | |
| B-P10 | A self-update onto half-written code took the add-on down | fixed | |
| B-P11 | Save to Facet at a new cut changed nothing: "object tags +0 -0" | fixed | |
| B-P12 | Standalone: Save location for an album rewrote a folder that had its own saved site, against the preview | fixed | |
| B-P13 | Standalone panel, GUI-path round 1: rule breaks found by gate 3 and gate 4 | fixed | |
| B-P14 | Add-on mode, Facet gate 3: false "Facet too old", stale Save line, "Album #6", sideways scroll, hang-up tracebacks, no dark mode | fixed | |
| B-P15 | Add-on mode wrote `astro-id.json` and the solve report beside the photos (gate 3 defect 7) | fixed | |
| B-P16 | Standalone round 2: bug-hunt findings (26) and the Previous-runs defect (a parent folder shown as an unsolved night) | fixed | |
| B-P17 | Standalone round 2, bug hunt 2: 17 new findings (R2-01 to R2-17) and 5 first-hunt ids only partly fixed | open (all misleads fixed; R2-11, 12, 13, 17 and part of 14 open, cosmetic) | |
| B-P18 | Standalone: a restart of astro-id mid-solve left the page on "not answering" until F5 (gate 3 n3 red in every full run) | fixed | |
| B-P19 | Standalone: after Plate solve some sidecars held the tags but `annotations: {}` (no sky labels), reported as saved | fixed | |
| B-P20 | Standalone: viewer "Solve again" said "saved" but the sidecar kept older labels (`made_by` 0.12.16, same mtime) | fixed 0.13.3 | plan 2026-12-21-resolve-save |
| B-P21 | An emptied "Camera clock zone" in 1. Folder info was never saved (the old zone stayed in astro-id.toml) | fixed 0.15.1 | plan 2026-12-22-site-fixes |
| B-P22 | Standalone: a folder site already set could not be changed ("0 of N will get this location (N keep theirs)") | fixed 0.15.1 | plan 2026-12-22-site-fixes |
| B-P23 | No page control for `share_site` (the site's position in the labels sent to Facet) | fixed 0.15.1 | plan 2026-12-22-site-fixes |
| B-P24 | `astro-id site` and the page's site picker still looked the elevation up online (USGS); an unknown one showed "0 m" | fixed 0.15.1 | plan 2026-12-22-site-fixes |
| B-P25 | Folder info line named astro-id.json after a save had moved it on | fixed 0.15.2 | plan 2026-12-22-panel-polish |
| B-P26 | Folder notes box too narrow (placeholder clipped) | fixed 0.15.2 | plan 2026-12-22-panel-polish |
| B-P27 | Step 1 heading wraps at 390 px; its status repeats "(optional ...)" | fixed 0.15.2 | plan 2026-12-22-panel-polish |
| B-P28 | Mixed-folder warning in the Time tab of a photo with its own time | fixed 0.15.2 | plan 2026-12-22-panel-polish |
| B-P29 | The tab-busy message shows twice | fixed 0.15.2 | plan 2026-12-22-panel-polish |
| B-P30 | Thumbnail 404 burst on a fast folder switch | fixed 0.15.2 | plan 2026-12-22-panel-polish |
| B-P31 | 0.13.0 recheck: Plate solve folds shut after a site save; disabled Solve without a reason; stale Time tab after Set/Clear; "step 1" inside step 1 | fixed 0.15.2 | plan 2026-12-22-panel-polish |
| B-P32 | Standalone: after a site save "0 kept their own" while the status said "1 with their own GPS" | fixed 0.15.1 | plan 2026-12-22-site-fixes |
| B-P33 | Standalone: Preview and Save location took about 8 s each | fixed 0.15.1 (with B-P24) | plan 2026-12-22-site-fixes |
| B-P34 | The Site name box showed a long name scrolled to its end ("ky tests (mixed outings)") | fixed 0.15.1 | plan 2026-12-22-site-fixes |
| B-P35 | Step 1 header status cut at 390 px ("Tierra · all 9 photos · ...") | fixed 0.15.2 | plan 2026-12-22-merge-0152 |
| B-P36 | Step 1 status said "all 9 photos" beside "1 with their own GPS" | fixed 0.15.2 | plan 2026-12-22-merge-0152 |
| B-E1 | Small | fixed | |
| B-E2 | A site plus a wrong camera clock | fixed | |
| B-E3 | Quality grades twilight frames C ("1 stars, HFD None") although they plate-solve at grade A | fixed (one open frame) | |
| B-E4 | Web copies without a usable focal length, processed frames and narrow fields do not solve | fixed | |
| B-E5 | Galaxies on narrow (telephoto) fields score 0 although the photo shows them | fixed | |
| B-T1 | Add-on tests time out on shutdown and leave worker processes running | fixed after 0.15.2 (H2 as B-E23, H1 by a job object) | [#14](https://github.com/raysalem/astro-id/issues/14) |
| B-G1 | Golden harness: "Orion Nebula" matched the Orion figure ("misplaced 630 px") | fixed | |
| B-G2 | Bright nebulae, galaxies and the Pleiades on wide fields scored as invisible (M42 9, Rosette 1, M8 0, M20 0, M31 37, M45 55) | fixed | |
| B-G3 | Constellations mostly in the frame scored low (Taurus 31 on a Hyades-Pleiades frame) | fixed (Scorpius, Sagittarius on the Milky Way frame still under 50) | |
| B-G4 | Venus and Mars capped at 64 in a folder with no astro-id.json | fixed | |
| B-G5 | Golden harness: a centre error in arcmin judged one tolerance for every field (04 red at 11.6') | fixed | |
| B-G6 | Antares (glow merged with the nebula) at 38 | fixed | |
| B-G7 | Aldebaran on gold 06 drawn beside its disc with a ring far smaller than the star (owner report) | fixed | |
| B-G8 | A photo with no time of its own names nothing on a narrow field (gold 02) | fixed | |
| B-G9 | M81 and M82 plainly seen on a telephoto frame score 75: a grade-C solve caps every deep-sky object (owner report) | fixed | |
| B-L1 | Label priority: a focused arrow lost the focus after each move | fixed | |
| B-L2 | Standalone: recents say "solved 9 of 9" while step 3 says 6 / 9; viewer grade C vs list grade B on photo 06 | fixed (grade half 0.12.7, solved-count half 0.12.12) | plans 2026-12-17-grade-labels, 2026-12-17-preview-blockers |
| B-E6 | A photo with no time in a folder that states a clock offset treats the PC clock as a confirmed time | fixed 0.12.12 | plan 2026-12-17-preview-blockers |
| B-E7 | A folder clock offset that starts with "-" (-9h41m) failed every photo: "bad session option: 2" | fixed 0.12.15 | plan 2026-12-18-viewer-panel |
| B-E8 | Standalone: a photo with its own GPS solved with no site; the viewer said "no site" for every photo | fixed 0.12.19 | plan 2026-12-18-site-time |
| B-E9 | One folder clock offset, fitted on one camera's photo in this PC's guessed zone, applied to every camera | fixed 0.12.19 | plan 2026-12-18-site-time |
| B-E10 | No way to set the time or site of one photo or one folder after 0.12.19 ("how to change time per file or folder! concept missing"); a hand-edited setup file with a typo was silently replaced by the next save | fixed 0.13.0 | plan 2026-12-20-photo-notes |
| B-E11 | Capture-model review: a hint or set time on a photo with an EXIF offset read in this PC's zone; the folder zone overrode a phone's own offset; DST gap/fold silent; a date-only XMP DateCreated became midnight; stale Facet XMP trusted; GPS in Copy solver notes; two truths for time and site in Facet mode | fixed 0.13.2 (Facet write needs Facet's per-photo slot: adapter feature-detects, falls back) | plan 2026-12-21-capture-model |
| B-E12 | The first Hipparcos download address answers 404 | fixed 0.15.0 | [#3](https://github.com/raysalem/astro-id/issues/3), plan 2026-12-21-review-issues |
| B-E13 | Importing astro_id turned off Pillow's image size limit for the whole program | fixed 0.15.0 | [#7](https://github.com/raysalem/astro-id/issues/7), plan 2026-12-21-review-issues |
| B-E14 | 16-bit PNG and TIFF photos load as pure white | fixed 0.15.0 | [#16](https://github.com/raysalem/astro-id/issues/16), plan 2026-12-21-review-issues |
| B-E15 | Windows: every solve fails when the temp folder has non-ASCII letters | fixed 0.15.0 | [#12](https://github.com/raysalem/astro-id/issues/12), plan 2026-12-21-review-issues |
| B-E16 | Wrong plate solutions on wide fields are accepted as grade C | fixed 0.15.0 | [#8](https://github.com/raysalem/astro-id/issues/8), plan 2026-12-21-review-issues |
| B-E17 | A bad catalogue download is cached for good | fixed 0.15.0 | [#10](https://github.com/raysalem/astro-id/issues/10), plan 2026-12-21-review-issues |
| B-E18 | Portrait RAW photos get wrong label coordinates, even at grade A | fixed 0.15.0 | [#9](https://github.com/raysalem/astro-id/issues/9), plan 2026-12-21-review-issues |
| B-E19 | Portrait JPGs: the labeled copy is sideways, Moon labels can be 90 degrees off | fixed 0.15.0 | [#11](https://github.com/raysalem/astro-id/issues/11), plan 2026-12-21-review-issues |
| B-E20 | `--site` and `--offset` refuse values that start with a minus | fixed 0.15.0 | [#17](https://github.com/raysalem/astro-id/issues/17), plan 2026-12-21-review-issues |
| B-E21 | `solve_image` uploads failed photos by default when a nova key is set | fixed 0.15.0 | [#13](https://github.com/raysalem/astro-id/issues/13), plan 2026-12-21-review-issues |
| B-E22 | The file's edit time is used as the capture time | fixed 0.15.0 | [#15](https://github.com/raysalem/astro-id/issues/15), plan 2026-12-21-review-issues |
| B-E23 | Windows: the add-on leaves processes running after it is stopped | fixed 0.15.0 | [#14](https://github.com/raysalem/astro-id/issues/14), plan 2026-12-21-review-issues |

Older, unnumbered notes follow the numbered entries' index; sections run roughly oldest first.

## Engine
- Fixed 2026-11-09: refit mis-centred on high-dec fields (astropy `fit_wcs_from_points` proj_point='center') -> own TAN-SIP fit with explicit tangent point.
- Fixed 2026-11-09: SIP extrapolation folded far-away sky into the frame (Phoenix lines and NGC 7380 drawn over Orion) -> `safe_world2pix` guard.
- Fixed 2026-11-09: corners of 20 mm frames unmatched (model 40+ px off at rho 0.75; Capella/Deneb under-scored, Auriga 0) -> sector offset-voting ring growth.
- Fixed 2026-11-09: Milky Way blobs outranked bright stars in the bright-source list -> order by peak.
- Open: frame-7612 (defocused) grade C, RMS > 2 px. frame-7615 (black frame), frame-7627/7630 (twilight + foreground) do not solve - expected, reported as failed.

## Model D on a real Facet (P3, 2026-11-15, Facet fix/review-all on a copy of astro-e2e)
- FIXED a641b2e (branch p3-real-contract, worktree astro-id-p3, merged into main 38f33f8): `adopt` skipped every photo already in the ledger. the owner's ledger had `tags=[]` for all 18 astro photos (an old-contract save on :5003 had taken the old plugin's 232 rows for the user's), so `adopt` adopted 0 and the model D save planned 0 removals: the old per-object tags would have stayed forever. Evidence: ledger rows read-only (18 rows, every `tags` = `[]`), `adopt --dry-run` → adopted 0, dry save → 0 removals. Fix: adopt merges the `created_by='astro-id'` rows an existing record lacks (record otherwise kept). After: merged 18, save removed 229 astro-id rows, 0 user rows. Test `test_adopt_merges_old_rows_into_an_existing_empty_record` (fails without the fix).
- FIXED a641b2e: the save's "old tags removed" counted rows Facet kept (the user's, password path), so the panel would say "232 removed, 3 yours" for 229 removed. `migrated` now lists only removed rows. Tests: migration test, f3 panel save.
- Open, cosmetic: every Facet health probe logs a `ConnectionAbortedError` traceback in the add-on log (Facet closes the connection before reading the ack; 4 in one session). Status `server_version` is empty on fix/review-all, so astro-id shows "version unknown".

## Facet plugin (history: the in-process plugin was removed 2026-11-11)
- Superseded. The add-on is exercised against real Facet builds (Facet docs/TESTING.md, P1 smoke and P3, 2026-11-15); open add-on bugs are in the B-P entries below.

### Facet as source of truth (2026-11-09)
- FIXED 2026-11-09: `astro-id site` wrote `"timezone": null` (Enter at prompt) and left clock_offset empty. merge_config now writes the zone inferred from lat/lon (timezonefinder), omits it if inference fails; solve-time resolution treats null/absent timezone as inferred from the site, then system zone. Tests in tests/test_facet_time_site.py. clock_offset blank is legitimate (camera clock right) and still allowed.
- time_source "facet" was initially capped like EXIF in identify.py; fixed to be trusted like config.

## 2026-11-09 integration defects (both FIXED 2026-11-10)
- FIXED: plugin never fired on the multi-pass scan (`save_photos_partial` emits no on_score_complete). Fix without a Facet change: the plugin registers an atexit hook only in `facet.py` processes and spawns a detached `--pending` catch-up. Evidence 2026-11-10: deleted the 11 astro-id rows of frame-7624 only, ran `facet.py <frame-7624.JPG>` (8gb multi-pass, nothing to rescan): exit 0 after 33 s, log `astro_id: 1 photo(s) pending; catch-up started`, catch-up log `catch-up done, 1 photo(s) tagged`, the same 11 tags back 10 s later, lock file removed, other-source rows 4831 unchanged.
- FIXED: 50-tag cap dropped Uranus (100) on the evening frames. Root cause: every named star was a tag (up to 50+ per 20 mm frame) and the cap kept highest confidence, alphabetical at ties, so planets lost to stars. Fix: engine tag hierarchy (stars off by default, members subsumed by clusters/asterisms) + plugin cap order by level. Evidence 2026-11-10 backfill: max 26 tags on a frame (frame-7620), no cap warning, uranus on frame-7612-14 and 16-19, jupiter+mars on 07624-26, astro-id rows 715 -> 232, other-source rows 4831 constant. Regression test `test_cap_keeps_planets_uranus_regression`.

## Found and fixed 2026-11-10
- A single-file engine run (the catch-up on one photo) overwrote the folder's `astro-id-report.csv` with only that frame (seen after the exit-hook test: 83 rows, all frame-7624). `write_csv` now merges: rows of files not in this run are kept. Test `test_report_csv_merges_by_file`; CSV regenerated for the test folder.

## Found 2026-11-11
- FIXED: 5 plugin annotation tests failed after Facet merged `photo_annotations` into its schema (`CREATE TABLE` on an existing table; the no-table test found the table). Tests updated; plugin code unchanged.
- FIXED: the Edit tool broke the hardlink between `facet_plugin/astro_id.py` and its copy in the Facet test checkout's `plugins/` (it writes a new file). The test-checkout copy still had HEAD content (verified identical), was backed up to scratch, removed and re-created as a hardlink; `fsutil hardlink list` shows both names. Edit the plugin with in-place writes and re-check the link after.
- FIXED: quality on the black frame frame-7615 measured hot pixels (HFD 1.5 px, grade B). Stars smaller than 1.6 full-res px are now skipped: 74 measured, HFD 2.15, grade C.
- FIXED during development: half-flux radius biased up ~25 % by clipping noise at 0 and by a noise-pulled centroid; fine-scale detections of frame-7612's defocused discs gave rim fragments (10 px instead of ~85). See DETAILS.


## Facet sidecar, Phase 0 (2026-11-11)
- Found while building: Facet rate-limits logins per IP (429 after a few). Contract tests that logged in per test hit it; the client now logs in once and re-logs only on a 401. Same reason the sidecar never logs in per photo.
- Found in the E2E dry run: without `adopt`, every tag the old plugin wrote is treated as a user tag (skipped, never removed), so a re-solve of such a photo adds nothing. By design (the API cannot see `created_by`); `adopt` fixes it once.
- Git Bash mangles a leading `\\` UNC argument; run the sidecar from PowerShell or pass `//host/share/...` (Facet normalises both).
- FIXED (E2E 2026-11-11): `facet serve` + `--legacy-db`: "SQLite objects created in a thread can only be used in that same thread". The legacy writer's connection was opened on the main thread and used by the solve thread; the unit serve test ran in API mode so it never hit it. Fix: `check_same_thread=False` + a lock. Regression `test_legacy_writer_works_from_another_thread`.
- FIXED (same run): an unexpected error while storing an annotation aborted `apply_results` after the tags were written but before the ledger row -> a tag astro-id added could look like a user tag later. Fix: any annotation error is reported per photo and the ledger is always recorded. Regression `test_annotation_failure_still_records_the_tags_in_the_ledger`.
- FIXED (same run): the serve page's "Min confidence" reached the session events but not the tag writer (server default 65 was used), so a run at 80 removed nothing. Fix: the writer takes the job's min confidence. Regression in `test_serve_flow_...` (fails with the fix reverted).

## Facet add-on (2026-11-11)
- FIXED (found in the clean-env launch check): stopping the add-on the way spec §5 says (`terminate()` on the spawned process) left three processes running on Windows: uv.exe ends, but `astro-id.exe` (uv trampoline), the venv `python.exe` launcher and the base `python.exe` server kept the port and the stdout pipe open (`communicate()` hung). Cause: uv does not kill its children when it is terminated. Fix: `astro_id/facet/lifeline.py` (exit when uv or Facet ends). Verified: 0 processes left after terminating uv. Regression: `test_lifeline_watches_the_chain_through_uv_and_facet` (chain selection); the process behaviour itself is a manual check (docs/TESTING.md manual 6). Facet side: TODO.md item 2.
- FIXED (by design review): the session page's "Save to folder astro-id.json" used `confirm()`, which returns false without a dialog in a sandbox without `allow-modals`: the button would silently do nothing in the sidebar. Now a second click within 5 s confirms. The page test refuses `confirm(`/`alert(`/`prompt(`.
- FIXED (by design review): "in Facet" links used `target=_blank` (a popup, blocked in the sandbox). In add-on mode they post `open_photo`.
- Not a bug, noted: the Chrome harness first looked like the panel stalled after loading the scope. Cause: the harness used `//nas/...` paths, and `folder_config()` waited on an SMB lookup for a host that does not exist. Real libraries have reachable paths; the harness now uses local temp paths. A library on an unreachable share would make step 1 slow the same way (unchanged from the standalone page).
- Fixed in tests only: the fake Facet counted the new empty-body `plugin_tags` probe as a write; `writes()` now ignores empty-body POST/PUT probes.

## B-P1 to B-P10 (all fixed)
Their 7-step records moved to [docs/archive/ISSUES-history-2026-11.md](ISSUES-history-2026-11.md); the index rows above stay.

## B-P11 Save to Facet at a new cut changed nothing: "object tags +0 -0" (2026-11-15, FIXED 3c30858 on branch save-cut, merged into main e755c40; scripted browser re-test PASS 2026-11-15, see Facet docs/TESTING.md)
**Brief.** GUI smoke G7c on :5003 (older contract, no model D): after a 2-photo solve, "Save object tags at confidence >=" 65 -> 90 and Save: the panel's own count went 12/16 -> 10/11 object tags, the save line said "object tags +0 -0" and Facet kept 13 / 17 astro-id rows. Back to 65 and Save: +0 -0 again. USER_GUIDE promises a new cut adds/removes object tags to match.
**Details.**
1. Triage: the save path is `serve.App.save` -> `sync.apply_results` -> `plan_photo`. The cut reaches the writer (`_ctx_for(job)` with the body's `min_confidence`); the plan itself came out empty.
2. Narrow (delta). Last good: `test_serve_flow_...` (fresh ledger: the first save records the tags it added, so a later save at 75/85 adds/removes "weak"). First bad: the real :5003 data. Read-only evidence: ledger `<local app data>`, library key `http://127.0.0.1:5003` (the only key, 18 rows, so not a key mismatch): frame-7610 and frame-7611 `tags=[]`, `tag_kind` NULL, `legacy_tags=[]`, status solved, updated 2026-11-15T16:10:37Z. Facet DB (temp copy of `astro-e2e\photo_scores_e2e.db`): frame-7610 has 13 rows, frame-7611 17, every one `source='user'`, `created_by='astro-id'`, created 2026-11-10 18:01:36 (the old in-process plugin's backfill). What differs: the ledger does not list rows astro-id wrote. So `plan_photo` puts every one in `foreign` (never removed), and every desired tag is "already present" (skipped, never added): +0 -0 at any cut. How the ledger got empty: the first panel save on this library (rows already there from the plugin) skipped them all as foreign and recorded `owned=[]`, and every later save repeats it, so it never heals. Through the add-on token this Facet (local/photo-page-layout) DOES say who wrote a row: `get_photo` -> `/api/photo` carries `manual_tag_sources` `{tag: add-on id}` (gallery.py `_addon_tag_sources_async`), but astro-id never read it. `remove_tags` on this Facet deletes any row with that text (no owner check), so the ledger/owner check is the only guard for the user's tags.
3. Documented here.
4. Hypotheses: H1 the panel save never adopts rows Facet says astro-id wrote (ledger behind -> treated as foreign); H2 the save sends the wrong cut (job vs body); H3 `desired_tags` ignores the cut on the old-contract path; H4 the diff against Facet's current tags hides the removal ("already present"); H5 tags_via / legacy mode difference; H6 the ledger is keyed by a library id that changed (:5003 copy vs original).
5. Tests: H1 CONFIRMED: the regression tests in `tests/test_facet_save_cut.py` seed the real shape (ledger record `tags=[]`, Facet rows `created_by='astro-id'`) and fail on main 551c785 (ledger stays `[]`, save at 65 removes 0). H2 refuted: `save` sets `job.min_confidence` from the body, `_ctx_for` passes it to the writer (and the fresh-ledger test adds/removes at 40/65). H3 refuted: line `desired_tags(fr, ctx.min_confidence, ...)` on the old path; the panel's 10/11 is the same rule. H4 is the mechanism of H1, not separate: "already present" + "foreign" both come from the empty `mine`. H5 refuted: `tags_via` is a label only. H6 refuted: the ledger holds one key, `http://127.0.0.1:5003`, matching the add-on's Facet URL.
   Fix (sync.py `_apply_results`): rows Facet says this add-on wrote (`get_photo.manual_tag_sources` {tag: add-on id}) are adopted into `mine` on every save, so a new cut adds/removes them. Model D (`get_photo` lists only plugin rows): while the ledger is behind (no record or `tag_kind` not plugin) the plain rows whose text is a name astro-id could have written for that frame (any object of the result, any confidence, plus the status/review tags) are offered once to `remove_tags`, which removes only the add-on's own rows; Facet keeps the user's (not counted as "yours", not put in legacy_tags). Older Facet with neither (local/addons-annot): what can be known through the add-on token is only the tag text, and its `remove_tags` deletes any row with that text, so astro-id removes nothing it has no record of and reports those rows as `unknown_owner`; the save line adds "N tag(s) with an object's name left as they were (this Facet does not say who wrote them, so they may be yours)". `astro-id facet adopt` (reads the DB) still fixes such a library once. Save counts are now what Facet holds after the save (`added`/`removed` per report from the re-read), also in `facet sync`'s summary.
6. Review: old contract with sources: a user-typed tag with the same text has `created_by` = the user (Facet's INSERT OR IGNORE keeps the first writer), so it is not adopted and never removed (test). Model D: the probe runs only while the ledger is behind, so a converged library makes no extra calls; it never runs on a dry run or a `tags=False` save (review tags keep the cut). Ledger missing or from another library key = the same as `tags=[]`: adoption covers it. Failed solve: as before, astro-id's object tags on that photo go (only `plate-solve failed` is kept); untick failed rows to keep them. Partial saves: only the ticked photos are read, adopted and written. Password/API path (`facet sync`): `/api/photo` carries the same `manual_tag_sources`, so the old plugin's rows are adopted there too. Residual risk (old contract): the user deletes and re-types the same tag between astro-id's read and its remove, a window of milliseconds. Not covered: a Facet that says who wrote a row only through another field.
7. Verify: pytest 328 passed (+5 in test_facet_save_cut.py: old contract with sources converges 40->65->40 with the user's tag untouched, user-typed same text kept at 95, no-sources removes nothing and reports 3, no-sources fresh ledger still converges, model D removes its own old rows once and converges); node bridge 31, panel 27 (+1). Fake Facet: `tag_sources=True` mirrors local/photo-page-layout's `manual_tag_sources`. the owner's data: nothing one-time on :5003 (it reports sources): once the add-on runs this code, the next Save adopts the 13/17 rows. GUI re-check of G7c pending.

## B-E1 Small (downscaled / web-sized) photos do not plate-solve (2026-11-15, FIXED b156091 on branch small-photo-solve, worktree astro-id-small, pushed, not merged)
**Brief.** Building the examples set: 9504x6336 A7R IV frames (20 mm, f/1.8, 10 s) that solve at full size solved at 2400 px only 1 of 5; three needed 3200, one solved only at 2800 (not 2400, 3000 or 3200). The dawn/Moon frames frame-7620/24/26 did not solve downscaled at all. Cause: every image was halved before star detection and before the ASTAP crops (`REDUCE = 2`, meant for 60 MP frames), so a 2400 px copy reached ASTAP as a ~300"/px image, or that image BOX-upsampled 2x, with half its stars. Now all 8 test frames solve at grade A from 2400 px, solving is monotonic in size, full-size frames are unchanged, and a failure below 2400 px says "too few stars at this size (N px long edge); use a larger copy (at least 2400 px)".
**Details.**
1. Triage: engine only (`solve.py` preparation for ASTAP + refit; `identify.bright_sources` for scores). ASTAP CLI-2026.10.30, W08 database only. Test set: frame-7610/11/14/16/20/24/25/26 JPGs copied read-only from the photo library to scratch, LANCZOS copies (EXIF kept) at 1600-6400 px. Harness, logs and JSON in file:///<local path>
2. Narrow (delta). Last good = full size (9504 px): all 8 solve on the first attempt `c30/b3` (943 px image at 114"/px built from a 78"/px work image). First bad = downscaled copies: `c30/b1` then fails on most frames. What astro-id handed ASTAP, same 30 deg crop, same output size (ASTAP `-analyse 10`, frame-7611):

   | Long edge | Old work detail | Old: stars / HFD | Work at own pixels: stars / HFD |
   |---|---|---|---|
   | 2000 | 371"/px | 300 / 2.7 | 592 / 1.9 |
   | 2400 | 309"/px | 420 / 3.0 | 875 / 2.2 |
   | 2800 | 265"/px | 535 / 3.2 | 1082 / 2.4 |
   | 3200 | 232"/px | 658 / 3.4 | 1176 / 2.6 |
   | 9504 (full) | 78"/px | 1094 / 2.7 | (unchanged) |

   ASTAP takes its default 500 stars in every attempt. With only ~300-650 detectable after the halving, the brightest 500 include noise and artefacts, and quad matching becomes a coin flip at the margin. That explains the non-monotonic result (07611: 2800 yes; 2400, 3000 and 3200 no). FOV hint, pixel scale and database choice were correct at every size (EXIF focal 20, pitch = 36 mm / width). Combination: small input + fixed halving + base bin 1 (`round(120"/scale)`), which upsamples the halved crop 2x.
3. Documented here.
4. Hypotheses: H1 fixed halving discards the faint stars (and the bin-1 attempt only upsamples blockily); H2 ASTAP star cap (-s 500) too high for coarse images; H3 quad tolerance (-t 0.007) too tight when stars are 1-2 px; H4 wrong FOV / pixel-scale hint; H5 JPEG / resampling artefacts; H6 clipped 8-bit peaks at full resolution break bright-source ranking (found in step 6).
5. Tests: H1 CONFIRMED: the central crop from the own-pixel image solves 07610/11/14/16 at 2000 and 2400 with ASTAP defaults, where the halved one fails (r1 vs r2 grid). Fix: `reduce_for()` halves only from a 6000 px long edge (work image never under 3000 px; 24 MP and 60 MP frames unchanged), and `make()` never bins finer than the work image unless asked. H2 refuted: -s 100/200/300 is no better than 500. H3 CONFIRMED for the residue: -t 0.014 rescued 07620@2800, 07626@2000, 07611/14@1600. A smooth (bicubic) 2x upsample of the own-pixel crop with -t 0.014 rescued 07620@2000 and 07624@2400/3200/4800. The old 2x BOX upsample of a halved frame had been what solved 07620/07624 at 6400 with the old code, which is why the first clamp-only fix regressed 6000/6400 for those two (seen, then fixed). Fix: coarse work images (>= 100"/px) try two more attempts right after the first: `c30/b{R}/t` and `c30/up2/t`, both `-t 0.014`. H4 refuted: fov = 30.0 deg at every size, scale matches EXIF. H5 not needed: LANCZOS copies behave like the examples, and the fix holds across 1600-6400.
6. Analytical review. Full size: R stays 2 and the attempt list is identical (`test_full_size_20mm_attempts_are_unchanged`, shapes measured on main). Matches, grades and >= 80 tags are identical on all 8 frames. Time, sequential, 2 runs each: 07611 old 15.3/15.9 s, new 16.8/16.0 s; 07626 old 10.8/11.3, new 10.4/10.5. 135 mm narrow path: no loose attempts; full size unchanged (test). Small 135 mm copies now work at their own pixels. RAW path: the reduce comes from the JPG frame size (9504), so the RAW is still decoded half-size. `stack.verify` uses the same `reduce_for` so `det_smooth` means the same thing. Cost: 4000-5999 px copies are now worked at full size: 16-21 s instead of 5-7 s, no slower than a full-size frame, with more matches. H6 (found here): own-pixel 8-bit images clip ~190 stars at 252-255 (old halved image: 1), so `order_by_peak` ranked by JPEG noise. Mirfak fell to rank 193 and Perseus scored 73 at 3200 (old 100). Fix: `Detections.order_by_brightness` (clipped peaks tie, then flux), used by `identify.bright_sources` only when `sol.reduce == 1`. A first version applied it to every frame and cost full-size tags (Leo on 07624 100->67, Columba on 07620 86->57, as twilight-sky blobs clip too), so it is gated. Full-size tags are byte-identical again. 07626@2000 solves at grade C with RMS 23 px and no objects >= 80 (a weak fit, honestly graded C).
7. Verify. Solved before -> after (grade after):

   | Frame | 1600 | 2000 | 2400 | 2800 | 3000 | 3200 | 4800 | 6000 | 6400 | full |
   |---|---|---|---|---|---|---|---|---|---|---|
   | 07610 | n -> A | A -> A | A -> A | A -> A | A -> A | A -> A | A -> A | A -> A | A -> A | A = A |
   | 07611 | n -> A | n -> A | n -> A | A -> A | A -> A | A -> A | A -> A | A -> A | A -> A | A = A |
   | 07614 | n -> A | n -> A | n -> A | A -> A | A -> A | A -> A | A -> A | A -> A | A -> A | A = A |
   | 07616 | n -> A | n -> A | n -> A | A -> A | A -> A | A -> A | A -> A | A -> A | A -> A | A = A |
   | 07620 Moon | n -> A | n -> A | n -> A | n -> A | n -> A | n -> A | A -> A | B -> B | A -> A | A = A |
   | 07624 twilight | n -> n | n -> n | n -> A | n -> A | n -> A | n -> A | A -> A | n -> A | A -> A | A = A |
   | 07625 dawn | n -> C | n -> A | n -> A | n -> A | n -> A | C -> A | A -> A | A -> A | A -> A | A = A |
   | 07626 dawn | n -> n | n -> C | n -> A | n -> A | n -> A | C -> A | A -> A | A -> A | A -> A | A = A |

   (Before: my LANCZOS copies differ slightly from the example files, e.g. 07611 solved at 2800/3000 here.) Full-size high-confidence tags kept (103 in all): 1600: 63, 2000: 72, 2400: 95, 2800: 97, 3200: 98. The 5 example frames at 2400 keep 64/65 (M31 79). Lower bound: 2400 px for every frame tested (twilight included); dark-sky frames solve down to 1600 px but lose small clusters and nebulae below ~2400. pytest 342 passed (43 in tests/test_small_photo.py: 40 preparation tests without ASTAP, 3 synthetic 20 mm frames solved by real ASTAP and skipped without it; the 2400 one fails on main, matching the bug). Not done: the examples branch could now ship 2400 px copies of all five frames; quality.py still halves every image (quality metrics on small copies untested).

## B-E2 A site plus a wrong camera clock (no offset) drops objects that are plainly in the frame (2026-11-15, FIXED on branch horizon-time-fix, worktree astro-id-horizon)
**Brief.** Found while building demo v2. With a site set and no clock offset, the horizon check runs at the raw EXIF time. On the examples the camera clock is 7 years off, so that check removes stars, constellations, asterisms and deep-sky objects the plate solve put in the frame. Example 05 (dawn, camera 2019-11-05 18:17, real 2026-11-08 05:25) returned 0 objects. Example 04 (Orion) went from 112 to 9. The only warning was the planet-cap one. With no site the same frames keep everything. Owner's rule: "location and time can be fuzzy, but it still solves". Docs: "time and place only matter for the Sun, Moon and planets".
**Details.**
1. Triage: engine only. `identify.identify()` computes `altitude_window(ra, dec, times, site)` for every catalog object at `t_true` (EXIF time + offset). It drops named stars and DSOs when `amax < 0`, takes constellation figure stars out of the count (`inf &= amax >= 0`), takes asterism members out, and lowers stars, DSOs and asterisms with `horizon_margin` (0.4 below the horizon). None of this looks at `time_source`. "Time confirmed" in the code = `time_source in ("config", "facet")`: any `clock_offset` key in astro-id.json or `--offset` (even blank or +0m) gives "config", and `--time` or the Facet-corrected time gives "facet". `config.resolve` sets it. The only consumer was the planet cap `EXIF_TIME_CAP` (64).
2. Narrow (delta, ASTAP solve of the shipped 2400 px examples, same frames, 3 configs; harness `%TEMP%/hz_run.sh`):

   | Frame | site + offset (good) | site only (bad) | no site |
   |---|---|---|---|
   | 04 Orion | 112 (Uranus 100) | 9 (6 stars, 2 constellations, 1 cluster) | 112 (Uranus 50) |
   | 05 dawn | 77 (Jupiter 100, Mars 100) | 0 | 75 (no planets) |

   What changed between good and bad: only `t_true` (2026-11-07 21:57 vs 2019-11-05 10:49 for 04). The breaking combination is a site (enables the check) plus a wrong time with no confirmed offset. No site means no altitude, so no check. Control at the correct time (all 5 examples, horizon check on vs neutral altitudes): the check drops nothing in any frame. It lowers only 2 unmatched stars at the bottom edge of 03 (Beemim 94 -> 38 at alt_min -1.6 deg, y 1593/1600; Theemin 97 -> 89).
3. Documented here.
4. Hypotheses: H1 the horizon check is applied to solve-located objects with an untrusted time (EXIF, no offset). H2 even with a confirmed offset, a wrong offset does the same, because nothing tests the time against the photo. H3 tolerance-window maths (`amax` over +/-15 min) is wrong. H4 site parsing or timezone moves the observer. H5 (confidence 50 surprise) a cap misapplied: the documented EXIF cap is 64, but Uranus in 04 shows 50 with no confirmed time.
5. Tests: H1 CONFIRMED (table above). H2 CONFIRMED: `--offset +0m` + site on the same frames gives `time_source` config and the same 9 / 0 objects, with no warning at all. H3 refuted: at the right time the matched stars are 0% below -2 deg (field centre +45 deg on 04, +62 deg on 05). H4 refuted: the site and zone are right; the 7-year clock alone puts 85% (04) / 100% (05) of the matched stars below -2 deg (centre -32 / -47 deg). H5 refuted as a bug: 64 is a ceiling. A body with no source at its predicted spot gets `detectability x 0.5`, so it scores 50 at most. Uranus at its 2019 position is 0.709 deg from any source ("not found") -> 50, and the true-time run finds it at 0.006 deg -> 100. Kept, now documented (MANUAL section 4, REFERENCE, CONTRACT).
   Fix (`identify.py`, `pipeline.py`): new `sky_check()`. The solved frame is its own proof that the stars the fit matched were up, so when >= 25% of them are below -2 deg at every sampled time (fewer than 3 matched: field centre below -10 deg), the time or site is wrong. The horizon is checked only when the time is confirmed, a site is known and `sky_check` passes. Even then a matched star is never dropped or lowered, and constellation and asterism figure stars the fit matched always count. Unmatched catalog objects below the horizon are still dropped (behind the ground). Bodies get no horizon verdict at an untrusted time and are capped at 64 when the photo contradicts the time, even with an offset. The frame gets a `warnings` entry and the new `time_hint` (`sky_below_horizon`, time, field_alt_deg, stars_below_fraction). The session `photo` event carries it too. The add-on's `time_fit` adds `sky_below` / `sky_below_files`, and the panel's Time step shows "This photo's sky was below the horizon at the camera's time: the clock is probably wrong. Set the offset, or use Auto." (PAGE_VERSION 2026-11-15.4). Deviation from the "never lowered" brief, with a reason: with a trusted time the check still lowers unmatched objects within 3 deg of the horizon. On the examples that touches only Beemim (03, 38) and Theemin (89) at the very bottom edge, neither seen by the fit, and it keeps all correct-time results byte-identical.
6. Analytical review: stack copies inherit the representative's objects (no hint on the copy). Facet consumers ignore unknown fields, and the contract stub gained `time_hint`. `moon_best_fit_time` is unchanged (with a wrong clock the Moon is not found anyway). A horizon-hugging frame with a right clock passes, because its matched stars were above the horizon. Residual: a confirmed clock off by under about an hour can pass `sky_check` (fewer than 25% of the stars below) and still drop unmatched objects near the bottom edge; matched stars are safe. CSV `alt_min_deg` is empty when the horizon is not checked. A wrong site (other hemisphere) trips the same warning, which names the site.
7. Verify (ASTAP, same 3 configs, after):

   | Frame | site + offset | site only | no site |
   |---|---|---|---|
   | 04 Orion | 112 (Uranus 100) = before | **112** (Uranus 50) + warning, hint -32 deg | 112 = before |
   | 05 dawn | 77 (Jupiter 100, Mars 100) = before | **75** (no planets) + warning, hint -47 deg | 75 = before |

   Site-only plate-solved objects are identical to no-site (names and confidences). All 5 examples at the right time are byte-identical to before (98/102/119/112/77), with no false hint, and `check_examples` passes. pytest 429 passed (+9 in `tests/test_horizon_time.py`: 4 synthetic end-to-end with ASTAP stubbed, `sky_check`, `time_fit`, panel line, 2 real-ASTAP example tests that skip without ASTAP). node bridge 30, panel 30. `check_docs` 0 problems. Demo scene 4 rebuilt: "Camera clock as recorded (2019-11-05 18:17): 75 objects still named", warning card, "Jupiter, Mars: not found"; with the offset, 77 objects, Jupiter 100, Mars 100.

## Review 2026-11-12/13 (all FIXED, details in REVIEW.md)
- FIXED 2ff5948: model D with sky labels off removed per-object tags and stored nothing; status failure at start left the add-on in old-Facet mode; a failure mid-save orphaned tags; user-path tags were dropped from the ledger; a failed later annotation chunk marked stored chunks as errors.
- FIXED 94f60e4: double-click started two exports; RAW + JPG of one stem overwrote one copy.
- FIXED fda6c53: overlapping solve/export polls (duplicate log lines, "9 / 6"); a one-off network error said "restarted"; stale server left buttons enabled; the panel's searchable count overstated what Facet indexes.

## B-E3 Quality grades twilight frames C ("1 stars, HFD None") although they plate-solve at grade A (2026-11-16, FIXED on branch twilight-cull, merged into main 2026-11-16)
**Brief.** `quality.py` graded examples 03 (pre-dawn) and 05 (morning twilight) C with 39 and 1 stars detected, although ASTAP solves both at grade A with 1472 and 924 matched stars. In a session of the five examples the cull put 05 at `reject` ("only 1 detected") and 03 at `review`. Plan: [plans/2026-11-16-twilight-culling.md](plans/2026-11-16-twilight-culling.md).
**Details.**
1. Triage: engine only: `quality.measure_arrays` -> `stars.detect` on a halved frame; `grade()` and the `stars` check read `detected` only.
2. Narrow (delta: dark examples 01/02/04 vs twilight 03/05, same code, camera and size). The difference is the sky level and gradient. Gaussian smoothing lowered the measured noise only 1.1-1.6x (white noise: ~7x), so the threshold was set by structure left after background subtraction. Counts rose steeply as the background cell shrank. Cause: `background_map` upsampled the cell medians with `ndi.zoom`, which pins them to the image edges instead of the cell centres. That shifts the mesh by up to half a cell and leaves a ramp residual on a steep sky (05: 1.56 DN smoothed, dark frames 0.7-0.9). Second factor: quality still halved a 2400 px copy (B-E1 fixed this in solve.py only), so its finest kernel was too coarse for 2-5 px stars.
3. Documented here.
4. Hypotheses: H1 misaligned background mesh; H2 halving small copies; H3 noise estimator; H4 luminance on a blue-clipped sky; H5 solve evidence ignored; H6 (found in 5) low-SNR stars read larger and elongated in random directions.
5. Tests:
   - H1 confirmed: residual 05 1.56 -> 0.13, 03 1.77 -> 0.39. Alone it is unstable on a Milky Way frame.
   - H2 confirmed: 05 146 -> 792 stars (ASTAP matched 924).
   - H3 refuted (< 20 %).
   - H4 refuted: L beats R, G and B on every frame.
   - H5 kept as a safety net.
   - H6 confirmed: 03's SNR >= 30 stars read 2.4 px, not 8.5, and its 1.6 elongation had no common direction (coherence 0.29).
   Fix: aligned mesh (opt-in, quality only), the solve's scale rule, SNR >= 30 stars preferred, per-region coherent elongation, and `star_count = max(detected, matched)`.
6. Analytical review:
   - Synthetic 2:1 / 3:1 trails read 1.77 / 2.45 (pole at the frame centre: 1.68 / 2.26), so they are still flagged.
   - Defocused discs still use the coarse scale.
   - Synthetic twilight ramps: 31 / 0 stars on main, ~395 now.
   - Solve results are byte-identical.
   - On full-size 61 MP frames, the first version picked a coarse scale on the clumps of a sharp Milky Way frame (frame-7614, HFD 6.4 -> 66). A size-agreement guard fixed that but broke frame-7612 (stack copy, ~85 px defocus discs: 15 px from rim fragments). `pick_scale` therefore checks whether the finest well-supported scale's stars are compact (HFD <= 1.35x its kernel FWHM; sharp 0.68-1.21, fragments >= 1.55): if so it is used, else the v1 matched filter decides. Both frames are pinned by a test. Synthetic donuts (40-120 px) measure within 3 %.
   - A session mixing quality v1 and v2 metrics (re-culled with `astro-id cull --metrics-file`) gets a warning: the numbers are not comparable.
   - Open: frame-7620 (moonlit, trees) reads HFD 11.4 instead of 8.7, because sky-through-foliage blobs enter the measured set. It goes `keep` -> `review` for focus. Three remedies were tried and dropped; next is a foreground mask ([TODO](../TODO.md)).
7. Verify (ASTAP, the 5 examples; detected / HFD px / grade, main -> fix):
   - 01: 645 / 5.26 / A -> 2776 / 5.12 / A
   - 02: 855 / 4.05 / A -> 5316 / 2.69 / A
   - 03: 39 / 8.52 / C -> 3254 / 2.39 / A
   - 04: 479 / 2.23 / B -> 5121 / 2.30 / A
   - 05: 1 / None / C -> 752 / 1.88 / A
   Session of 5: 03 review -> keep; 05 reject -> review ("924 matched by the plate solve, 28 % of the session median (cloud, haze, twilight?)"). 01 is review for focus (2.2x); on main it was keep only because 03's bogus 8.5 px raised the reference. The dark-only session (01, 02, 04) is unchanged: 01 review (focus), 02 and 04 keep. pytest, node and docs checks pass.
   All 18 frames of the night (full size, quality only, session of 18; main -> fix): decisions change on 4.
   - frame-7620: keep -> review (focus 1.7x). This is the only regression.
   - frame-7625: review -> keep (twilight star count).
   - frame-7617: review -> keep (focus 1.52x -> 1.48x, on the 1.5x line).
   - frame-7615: review either way (a black frame), but for stars only; its hot-pixel trailing flag is gone.
   The other 14 keep their decision. frame-7612 reads 84.5 px at sm 16 (v1: 84.0); frame-7614 reads 6.39 (= v1).
   Other bright-sky frames drift like 7620 but stay `keep`: frame-7618 HFD 7.8 -> 9.3, frame-7622 5.2 -> 7.0.

## B-E4 Web copies without a usable focal length, processed frames and narrow fields do not solve (2026-12-13, FIXED on branch `round2-hunt2`)
**Brief.** Nine free-licence sky photos (web copies: EXIF stripped or cropped; 16 mm to telescope fields; some heavily processed) solved 2 of 9. Causes: without a focal length the engine made one ASTAP attempt at `-fov 0` on D50, and ASTAP's blind mode only searches 0.3-10 deg fields; with EXIF it tried one field size, which is wrong for a cropped copy or a focal length without crop factor; ASTAP's own star finder sees 0 stars on processed Milky Way frames; narrow fields ASTAP solved were rejected because Hipparcos has 0-5 stars there; a failed photo under 2400 px was told "too few stars at this size" even with ~3000 stars. Now 9 of 9 solve; the two that solved are unchanged.
**Details.**
1. Triage: engine only (`solve.py`: `_astap_attempts`, `run_astap`, `solve_image`). ASTAP CLI 2026.10.30 with W08 and D50. Frames: F1 300 mm planet + moons (2368 px, EXIF), F2 planet pair, telescope (5691 px, no EXIF), F3 50 mm (EXIF), F4 wide, Taurus (EXIF focal 0), F5 40 mm Orion, processed (2382 px, no EXIF), F6 cluster pair (EXIF 11 mm / "61 mm equivalent", inconsistent), F7 processed Milky Way (no EXIF), F8 16 mm (EXIF), F9 galaxy pair, 420 mm (EXIF, no crop factor).
2. Narrow (delta). Good = F3, F8: EXIF field right, first attempt solves. Bad = the rest. What the engine sent (attempts log): F2/F4/F5/F7 one `center-auto -fov 0 -r 180 -D d50` (F4 failed after 73 s); F1/F6/F9 `full` and `full-bin` at the EXIF field only (2.9, 25.0, 4.8 deg). `-z` and `-s` were not passed (ASTAP defaults; the engine bins to 1000-1500 px itself, in ASTAP's recommended 1000-3000). ASTAP alone, same images: F4 solves at `-fov 25` and `-fov 15` on W08 (true 21.5 deg); F6 at 12 on D50 (true 14.8; never at its EXIF 25); F2 blind solves (0.68 deg, RA 75 Dec +22) but Hipparcos has 3 stars to V 7.5 and 5 to V 9 there; F9 true field 1.49 deg (EXIF 4.8), 0 Hipparcos stars to V 7.5. ASTAP `-analyse`: F5 and F7 0 stars at every size (500-1628 px), scaling and as the JPG itself; background flattening gives F7 ~550 stars, F5 still 0 (background MAD 25 of 255: unresolved stars). The engine's detector finds ~3000 (F5) and ~2100 (F7).
3. Documented here; plan docs/plans/2026-12-13-blind-solve-ladder.md.
4. Hypotheses: H1 blind `-fov 0` cannot reach fields over 10 deg (ASTAP docs: "blind solving will only search within FOV range 10° to 0.3°"); H2 the database for an unknown field is always D50; H3 one EXIF field size, wrong for crops; H4 processed frames defeat ASTAP's star finder; H5 `_write_fits` low clip harms dark JPEGs; H6 Hipparcos too sparse to verify narrow fields; H7 the 2400 px message ignores the star count; H8 downsampling (`-z`).
5. Tests: H1, H2 CONFIRMED (F4 above). H3 CONFIRMED (F6, F9 solve only at a narrower guess). H4 CONFIRMED: the engine's 300 brightest detections drawn as round stars on a flat noisy background (a star-list image, like astrometry.net's x/y list) solve F5 (31.6 deg, RA 86 Dec +8) and F7 (18.7 deg, RA 258 Dec -28) from guesses of 18-60 deg, F4 at 21, F6 at 21 (W08), F9 at 1.2-1.7 (D50). H5 CONFIRMED as a weakness (F2: 41 ASTAP stars vs ~1000 linear) but F2 still blind-solves; not changed (every solved frame depends on it). H6 CONFIRMED (F2, F9, and F1 once solved at 1.56 deg). H7 CONFIRMED by reading (F5). H8 refuted: sizes 500-1628 px change nothing on F5. Fix: `fov_ladder`, `star_list_image`, `ladder_attempts`, `pick_database` (W08 from 20 deg); `narrow_field_check` (fewer than 12 Hipparcos stars to V 9 in view: at least 3 stars to V 11 in view and at least 3 of them on the brightest max(50, 10 x n) detections within max(3 x PSF, 0.6 % of the frame); binomial false-accept chance for 3 matches under 1 %; grade C and a frame warning); the size message only under 300 detections.
6. Analytical review. Frames with EXIF that solve on their first attempt (F3, F8, the five examples, the B-E1 small-copy set) never reach the ladder: same attempts, same fits. Frames without EXIF now take the ladder before the blind attempt, so one the blind attempt used to solve (fields under 10 deg) is usually solved by a ladder step instead; both end in the same Hipparcos refit (regression test: an 8 deg no-EXIF frame, ladder at 7.4 deg vs blind, both grade A with 120 matches). Cost lands on failures only: with EXIF up to ~6 ladder attempts (0.2-2.5 s each), no blind attempt; without EXIF 13 ladder attempts (~8 s) before the blind one that was already there. A wrong ladder solution must still pass the Hipparcos refit (wide) or the narrow check (narrow). Narrow-field results are grade C, so their objects score low: `limiting_mag` needs 20 catalog stars and stays None (default V 6), and M81/M82 on F9 score 0. Review attempt 1 found that 0-2 Hipparcos stars in view let a narrow solution through on ASTAP's word alone and that the chance guard was per star; now 3 stars must be in view and matched, and the joint (binomial) false-accept chance is bounded at 1 %. Twilight and cloud failures (B-E3) now take a few seconds longer.
7. Verify (`astro-id solve` on the nine): F1 n -> C (Jupiter, 39; RA 256.5 Dec -22.3 = Jupiter in June 2019), F2 n -> C (no objects: no EXIF time for planets), F3 A = A (16 >= 65), F4 n -> A (17 >= 65), F5 n -> A (25 >= 65, 842 stars), F6 n -> C (11 >= 65), F7 n -> C (4 >= 65), F8 A = A (34 >= 65), F9 n -> C (M81, M82 at 0). Tests: tests/test_blind_solve.py (18 without ASTAP, incl. 0-2 catalog stars rejected and the false-accept bound; two end to end with ASTAP: a 25 deg frame without EXIF, and an 8 deg no-EXIF frame solved the same by the ladder and by the blind attempt).

## B-E5 Galaxies on narrow (telephoto) fields score 0 although the photo shows them (2026-12-14, FIXED on branch `round2-hunt2`)
**Brief.** A 1.5 deg galaxy-pair frame solves at grade C (narrow check, 7 catalog stars) and finds both galaxies, but scores each 0. `limiting_mag` needs 20 Hipparcos stars in view, so `lim_mag` stayed None and `detectability` assumed V 6; with `extended_mag` a V 7-8 galaxy counted as invisible. A deep-sky object also never counted as seen from a detection, as a matched star or a placed planet does.
**Details.**
1. Triage: `solve.solve_image` (narrow path returns before `lim_mag`; the wide path leaves it None under 20 catalog stars), `identify` deep-sky block, `confidence.detectability`.
2. Narrow: on the frame, 7 matched stars (V 9-11, 500-3300 px each), 5173 detections; a 38362 px detection 46 px from the first galaxy's centre and a 17738 px one 2 px from the second's. Wide frames with 20+ catalog stars are untouched by the limit change.
3. Documented here; plan docs/plans/2026-12-14-narrow-field-dso.md.
4. Hypotheses: H1 no limiting magnitude on narrow fields; H2 deep-sky objects are never "seen" from a detection; H3 grade C caps the score.
5. H1 CONFIRMED (`lim_mag` None, V 6 assumed). H2 CONFIRMED by reading. H3 refuted (grade C quality is 0.75, the galaxies reach 75 once seen). Fix: `solve.limiting_mag_from_zero_point` (matched stars' zero point applied to the 10th percentile of detection flux, kept between the faintest matched star and 2 mag fainter) fills a None limit; `identify._dso_seen`: a resolved object (radius at least 3 PSFs) whose centre has, within max(3 x fit error, 2 PSFs, a quarter of its radius), a detection that is not a matched star and is at least 3x the matched stars' median pixel count and 2 % of its catalogued disc, gets detectability 1.
6. Review: the limit fallback only fills a None. "Seen" can only raise a score and needs a real extended detection at the spot; no detection there, a matched star there or an object under 3 PSFs keeps the old score. On the nine test photos no name at 65+ was lost or lowered; wide frames gained M42 and M35 (Orion 40 mm), M45 (cluster pair), M8, M6 and IC 4605 (Milky Way), each on a detection 3-18 px from its centre; the examples gained M42 on the dawn frame and pass `tests/check_examples.py`. Review attempt 1: on wide frames a star cloud, halo or glare could name a nebula (IC 4605 in a Milky Way frame). "Seen" is now narrow-field only (at most 10 deg or the zero-point limit), centred (within 0.2 of the radius), compact (at most the disc) and never by a matched star or Hipparcos star to V 8 within the blob's radius + 2 PSF; the wide-frame gains above are gone (05, 06, 07 and the examples back to their baseline), the galaxy pair keeps 75 and 75.
7. Verify: the galaxy pair goes from 0 and 0 to 75 and 75; tests/test_narrow_dso.py (5, synthetic).

## B-G1 to B-G6: gaps the golden harness found on its first run (2026-12-15, FIXED on branch `round2-hunt2`, plan docs/plans/2026-12-15-golden-gaps.md)
Measure: `tools/golden.py <gold dir> --settings sweep` on the nine gold photos (photo numbers below). First run: 01 and 09
green, 04 red, the rest amber with open gaps. After: no red; amber only 02 (no date in the file, known) and 06 (Hyades: no
Mel 25 in the OpenNGC catalogue).

**B-G1 harness alias.** (1) 05: "Orion Nebula|M42" counted as misplaced 630 px. (2) Delta: the M42 label was at 16 px, the
Orion figure's label at 630 px; the generic rule drops "Nebula", so "Orion Nebula" also keys "orion" = the figure. Same on
08: "Andromeda Galaxy" matched the Andromeda figure (422 px). (4) H1 the suffix rule; H2 partial-word matching. (5) H1
confirmed, H2 refuted (keys are whole names). Fix: `same_kind`, a constellation matches only a constellation and an
object only an object (the suffix rule stays: "h Persei Cluster" = "h Persei"). (6) Applies to `unmatched` too.
(7) 05 and 08 lost the false "misplaced"; test_golden.

**B-G2 bright extended objects scored as invisible.** (1) 05 M42 9, Rosette 1; 06 M45 55; 07 M8 0, M20 0; 08 M31 37; all
placed within 4-22 px of the gold. (2) Delta: the narrow field (09) scores its galaxies 75 through `_dso_seen`, which runs
only up to 10 deg (B-E5 review); the wide frames fall to `extended_mag` (M42: V 4 over 90' = V 9.1 against a V 7.75 limit,
detectability 0.1). (4) H1 no pixel evidence on wide fields; H2 the catalogue size model is too harsh; H3 grade C caps
06 and 07 at 75. (5) H1 confirmed: a star-free glow at the catalogue spot is 6.6-58 sigma for M42, M45, M8, M31 and IC 4604,
but also 4-9 sigma for the plain clusters NGC 1647, M35, M6 and M4 (the names B-E5's review removed), so brightness alone
does not separate them; types do (OpenNGC Cl+N for M42, Neb/HII for M8 and the Rosette, OCl/GCl for the clusters). The
Rosette is 3.3 sigma in brightness but 10 in red; M20's catalogue centre is 30 px from its bright part (5.4 sigma there,
gold mark 2 px away) and OpenNGC gives it V 8.5 (B 6.3). H2 not needed. H3 confirmed but within reach (75). Fix:
`astro_id/glow.py` and `identify._glow_seen` (DETAILS 2026-12-15). (6) Review: the gate keeps plain clusters and faint
objects to the old score, a halo check stops the search on bright stars, `_dso_seen` is unchanged. At 65 the nine photos
gained no name beyond the gold (IC 4592 on 07 reached 75 before the reduced loading; it is visible, near the line); the
examples are unchanged at 65. (7) 05, 06, 07, 08 find every catalog `must`; test_golden_gaps.

**B-G3 constellations.** (1) 06 Taurus 31; 07 Scorpius 12, Sagittarius 7. (2) Taurus: 12 figure stars, 8 in the frame,
5 seen: the score was 0.75 (grade C) x 5/12. Aldebaran (V 0.9) was not seen: its blob's centroid is 19 px off, the reach
15 px. (4) H1 the share counts stars outside the frame; H2 clipped bright stars miss the reach; H3 grade C. (5) All three
confirmed. Fix: judged on the in-frame stars with a coverage term, the blob radius added to the reach, 4+ seen figure stars
count as grade B (DETAILS). (6) A linear coverage named half-in-frame figures on the examples (Cygnus, Draco, Crater,
Monoceros); squared from 65 % they stay under 65; the examples gain Cetus, Eridanus and Perseus on the Orion-rising frame
(14 of 19, 18 of 28, 7 of 11 figure stars in frame). (7) Taurus 92 at 06; Monoceros (05, a `should`) 77. Scorpius (5 of
13 in frame) and Sagittarius (5 of 21) stay under 50: too little of either figure is in the frame for this rule.

**B-G4 planets in a plain folder.** (1) 03 Venus 64, 04 Mars 64; 0.8.1 named them with the /dev folder's astro-id.json.
(2) Delta: that file's clock offset "+00m" makes the time source `config`; a plain folder is `exif`, capped at 64 unless a
clear clock fit is applied. Venus sits on its glow 46 px from its EXIF-time spot (no clear fit), Mars 2 px from a source
that is not a star (fit ambiguous: not much brighter than the stars). (4) H1 the EXIF cap ignores what the photo shows.
(5) Confirmed. Fix: the cap is lifted for a bright planet on its own glow or on a non-star source within the fit error
(DETAILS). (6) The no-site cap and a contradicting sky still apply; the time and positions are unchanged (test_planet_time
pins that). (7) Venus and Mars 79.

**B-G5 centre tolerance.** (1) 04 red: 11.6' (tolerance 10'). (2) 11.6' is 30 px at 23"/px; 03 is 15 px. astro-id's own
fit at the centre: 4 matched stars within 300 px at 0.21 px rms, and the hand-marked Mars and Aldebaran 0.2 and 1.6 px from
its labels, so the Astrometry.net centre (solve-field `--downsample 2`, its default distortion order) is the one that is off
on these wide lenses. (4) H1 astro-id's solve is wrong; H2 the reference is less exact than 10' at the frame centre on wide
lenses. (5) H1 refuted, H2 confirmed. Fix: judged in pixels, tolerance max(3 px, 1 % of the larger side) (DETAILS).
(7) 04 green; test_golden.

**B-G6 Antares.** (1) 07 Antares 38. (2) Not matched by the fit; its blob merges with the nebula and its centroid is 29 px
off (reach 11 px); position certainty 0.51 from the large local fit error. (5) Fix: a named star on a bright blob is seen and
its position judged against the blob's size (DETAILS). (6) Also Alniyat (V 2.9, beside Antares) 38 to 72, a real star.
(7) Antares 75.


## B-G7 Aldebaran drawn beside its disc, ring far smaller than the star (2026-12-15, FIXED on branch `star-blob-marker`, plan docs/plans/2026-12-15-star-blob-marker.md)
Owner: "image 06 the aldebaran is wrong, either wrong star or circle is too small".
(1) Triage: the right star (gold Aldebaran at (3617, 2319), the only bright disc there). The marker is the catalogue
position projected through the fit, (3608.4, 2332.6), 18.9 px from the disc's centroid (3617.1, 2315.8), with the fixed
10 px star ring; the disc is clipped flat to r 30, half the clipped level at r 50, 5-sigma blob r 68. So a 10 px ring sat
inside the white core, off its centre: it reads as another star or nothing. Score 75 hid it at confidence 80.
(2) Narrow, with a delta: never right. Before B-G6 (68c9bca) the same spot and ring, score 74; B-G6 changed only the
score (75). Golden history: pos:Aldebaran 16.1 px and found at c80 = 0 in every run since the first. The marker code
(`annotations.build_annotations`: star `point`, r = max(radius_px, 10)) never used the photo; stars had radius_px 0.
The 75 is the grade-C solve quality (0.75): position, detectability and margin are 1.
(3) Documented here and in the plan.
(4) H1 wrong star; H2 the fit is off at that corner (local error 1.3 px claimed, 19 px real); H3 the ring has no size
from the photo; H4 the score cut is the star's own evidence.
(5) H1 refuted (no other catalogue star to V 6.5 on the disc). H2 confirmed (the gold marks the disc centre; Astrometry.net
agrees). H3 confirmed. H4 refuted: the solve grade caps every star on 06 at 75; its figure Taurus was already lifted to
grade B by 4+ seen figure stars (B-G3). Fix (DETAILS B-G7): a star on its own disc is drawn on the disc's centroid with
a ring of 1.5 x the visible disc radius; on a grade-C solve it is scored at grade B when its figure is confirmed.
(6) Other scenarios, on gold 01-09 and examples 01-05: a first rule (ring = 5-sigma blob + 1 PSF, centre within the B-G6
reach) drew 46-86 px rings round 7 px trailed stars on 04 and moved Atik 36 px onto a faint patch: the ring now comes
from flux / peak and the centre must be within half the blob radius. Shared blobs keep the point: the Pleiades core
(Maia, Taygeta), Chamukuy (theta Tauri pair), Antares (nebula glow, 0.83 of its radius off), Alniyat, Mirfak in the
Alpha Persei cluster. On grade-A frames the markers move 0-5 px onto their discs and the rings stay at the 10 px floor
except Rigel (05, 12), Aldebaran (04, 11) and Almach (08, 11). Score lifts: 06 Aldebaran, Atlas, Prima and Secunda Hyadum,
Ain (74-75 to 91-92); 07 Larawag 75 to 91 (a Scorpius figure star on its own disc).
(7) Verified: 06 Aldebaran (3617.1, 2315.8) r 72.4 score 92; crops of 06 (Hyades, Pleiades) and 04 checked by eye.
Golden sweep: pos:Aldebaran 16.1 to 3.2 px, found at c80 0 to 1; 01, 03, 04, 07, 08, 09 green; 05 amber (pos:Betelgeuse
7.8 to 8.1 px against the hand mark, the marker moved 0.4 px onto its blob centroid); 06 amber (Mel 25, known); 02 red
on must_hit at c50, which 0.9.0 (333f923) gives too in back-to-back runs: 02 has no date, so its planets follow the
wall clock (known). No must_not named. examples: tests/check_examples.py passes; expected.json unchanged.
## B-G8 A photo with no time of its own names nothing on a narrow field: "02 has no annotations at all" (2026-12-15, FIXED on branch `planet-date`, plan docs/plans/2026-12-15-planet-date.md)
1. Triage: gold photo 02 (Mars and Jupiter, 1.0 x 0.7 deg, no EXIF at all) solves right (centre 0.03', field 1.3 % against Astrometry.net) but names nothing at any setting: golden `found:Mars 0`, `found:Jupiter 0`; the owner's copy saved `items: 0`, `time_source: config`.
2. Narrow, with a delta: last good = none (the gold marked it "photo has no date: known gap"); the frames that work (01, 03, 04) carry EXIF DateTimeOriginal, 02 carries none. `pipeline.process` then uses the PC clock (2026-12-15), when both planets are degrees from RA 75, Dec 22, so nothing time-dependent is in the 1-degree field and nothing time-free is nameable there. `time_source: config` in the owner's copy only reflects the folder's `clock_offset: +00m`; the time was still the PC clock.
3. Documented here and in the plan. Evidence: the two brightest detections are disc-like blobs (Jupiter 736 884 px, Mars 326 346 px; PSF 13.9 px, fit error 8.3 px); Jupiter's blob centroid is 83 px from the hand-marked disc (glare and diffraction spikes), its saturated core 10 px.
4. Hypotheses: H1 the missing time (PC clock used); H2 nothing time-free in the field; H3 a wrong solve.
5. Tests: H1 confirmed (a 50-year search puts Mars and Jupiter on their cores together only at 2024-08-14 03:51 UTC); H2 confirmed (0 objects); H3 refuted. Fix: `astro_id/planetdate.py` finds the date from the planets on the photo's discs and that time is used for the photo (DETAILS 2026-12-15).
6. Review of other scenarios: a photo with an EXIF time is never searched (examples unchanged; 01, 03, 04, 06, 08, 09 unchanged); 05 (no EXIF, no disc-like source) skips the search; 07 (no EXIF, two disc-like non-planet blobs) finds 4 single-planet dates and names nothing (ambiguous). A set time (`--time`, Facet's date) is replaced only when no planet or Moon lands on a disc at it. Folder clock and the panel's Auto time leave dated frames out.
7. Verify: golden sweep on the nine photos: 02 amber to green, Mars 1.3 px and Jupiter 2.3 px from the gold at every setting (79, likely, without a site); no red; tests/test_planet_date.py (12).

## B-G9 M81 and M82 plainly seen on a telephoto frame score 75 (2026-12-16, FIXED on branch `dso-confirm`, plan docs/plans/2026-12-16-dso-confirm.md)
Owner on gold 09: "hard to imagine m81 and m82 are not 100% confident"; "m82 and m81 are huge objects in this sky and quite obvious what they are".
1. Triage: gold 09 (1.5 x 1.5 deg, EXIF time) solves grade C (7 matched stars, rms 0.77 px); M81 and M82 are both seen (`_dso_seen`) and score 75 = 100 x GRADE_QUALITY C. Engine scoring, not the solve.
2. Narrow, with a delta: last good = none (since B-E5 made them seen, 0.x, they have been 75); every term but the quality is 1 (position 1.0 at err 0.77 px against radii 310 and 157 px, detectability 1, margin 1). Grade C comes from the narrow-field rule (`solve.py`: "checked against only N catalog stars"), which a 1.5 deg field always triggers: the grade measures how many catalogue stars the field holds, not how well the fit sits.
3. Documented here and in the plan. Evidence (probe on the star-free glow image, 5 sigma footprint): M81 semi-major 305 px vs catalogue radius 310, b/a 0.53 vs 0.52, long axis 22.0 vs 23.6 deg; M82 143 vs 157, 0.46 vs 0.46, 117.7 vs 114.7 deg; peaks 145 and 137 sigma; the measured M81-M82 offset 1053.6 px vs 1056.4 predicted.
4. Hypotheses: H1 the grade is the only reason (yes); H2 the photo holds independent evidence that the fit is right where the galaxies are (yes: size, shape, orientation and their mutual offset all match).
5. Fix (DETAILS 2026-12-16 B-G9): `identify._dso_confirm`; a seen object whose footprint matches is scored at grade B at least, grade A with a matching pair or when big and of the catalogue shape. M81 and M82: 75 to 100 (`confirmed: pair`).
6. Review of other scenarios: across the nine gold photos only four objects change, all gold objects: 06 M45 75 to 100 (`shape`, round and big), 07 IC 4604 75 to 92 (`seen`), 09 M81 and M82 75 to 100 (`pair`). Nothing crosses 65 (all were 75); grade-A frames are unchanged by construction. M8 and M20 on 07 stay 75: their footprints on the Milky Way fail the size or window test (conservative). Not seen, no glow image, or a fit error over one PSF: nothing changes.
7. Verify: golden sweep 0 red, 2 amber (05 Betelgeuse pos, 06 Hyades: as on 0.12.3); tests/test_dso_confirm.py (17).

## B-G10 Aldebaran reads 92 on gold 06: the plate's grade was multiplied into every object (2026-12-18, FIXED 0.12.16 on branch `conf-split`, plan docs/plans/2026-12-18-confidence-split.md)
Owner: "look at image 06, how is Aldebaran confidence 92, something does not make sense. it matches the constellation. one confidence is of pixel visibility or plating, we are still mixing that concept"; then "we are mixing two things: plating accuracy vs object identification by a human eye, or sufficient pixels and/or light pollution".
1. Triage: engine scoring. Aldebaran (V 0.87) is matched by the fit and is a figure star of Taurus; its 92 is 100 x GRADE_QUALITY B (the B-G7 lift of a grade-C star of a confirmed figure). Every object carried the grade (A 1.00, B 0.92, C 0.75) and the position certainty.
2. Narrow, with a delta: not a regression; the factor has been in `combine` since 0.1. What changes the number on 06 is the plate grade alone (the same frame graded A reads 100; `tests/test_confidence_split.py` holds one frame graded A, B, C).
3. Documented here, in the plan and in DETAILS (2026-12-18).
4. Hypotheses: H1 the grade factor alone (yes); H2 position certainty also mixes accuracy into visibility (yes: on gold 07, Kaus Australis read 10 only through it); H3 the time and site caps are accuracy too (the clock: yes, now `held`; the site: yes, now in `position_err_px`).
5. Fix: confidence = 100 x detectability x margin; at most 79 when only predicted; grade, position, clock and site moved to the accuracy side (Solve check, `position_err_px`, `held`). Fable reviewed the design before code (approve with changes, taken).
6. Review of other scenarios (golden copy and the two examples, before -> after): grade-C frames rise (06 Aldebaran, Taurus 92 -> 100, five Pleiades stars 75 -> 100; 07 matched stars and M8, M20 74-75 -> 100; 01/02 planets 79 -> 100 without a site). Predicted-only objects on grade-A frames drop from high to 79 (04 M42 82 -> 79, Double Cluster 97-98 -> 79, gold 03/04 M45 99-100 -> 79): astro-id has no cluster detection, so an open cluster is only predicted. Open follow-up: a star-cluster detection test (a local overdensity of matched stars was tried and failed on M45, whose catalogue radius 75' is far larger than its core; left out).
7. Verify: full pytest, the four node suites, check_docs and the golden harness (results in the plan).

## B-T1 Add-on tests time out on shutdown and leave worker processes running (2026-11-19, FIXED after 0.15.2; record continued in GitHub #14)
**Brief.** `tests/test_self_update.py::test_real_restart_keeps_port_secret_and_session` (and three other tests that start `facet serve --addon`) fail now and then with `TimeoutExpired` in `p.communicate(timeout=15)` after `p.terminate()`. Each failure leaves the add-on worker running; 52 such processes from several worktrees had used up the PC's commit memory (OpenBLAS "memory allocation failed"), which then made more runs fail.
**Details.**
1. Triage: test teardown, not product code: the restart itself works (err.log shows the new worker and the restored session).
2. Narrow (delta): passed in the full run at 6920f16; failed at efd4152 and at the version-badge change alike once leftovers had piled up, and still failed after they were stopped (24 GB free). So the trigger is not the version-badge change.
3. Documented here.
4. Hypotheses: H1 `terminate()` ends the keeper only; the worker it started inherits the stdout pipe, so `communicate` waits for an EOF that comes only when the lifeline notices the keeper is gone, which can take longer than 15 s under load. H2 the lifeline does not end the worker at all on Windows in some timing.
   2026-12-21: H2 is true without `uv.exe` among the parents; fixed as B-E23 (GitHub #14). H1 is still open.
5. Not tested yet. Next: in teardown kill the process tree (`taskkill /T /F` on Windows) before `communicate`, and assert no `astro_id.cli` process from `tmp_path` is left.

## B-P12 Save location for an album rewrote a folder's own site, although the preview said it kept it (2026-11-22, FIXED on branch gui-path; gate 3 row 14)
1. Triage: with an album over nightB (own saved site) and nightC, the preview said "1 of 3 photo(s) will get this location (2 keep theirs)", yet after Save location nightB's `astro-id.json` held the album's new site.
2. Narrow (delta): the preview and the write are two code paths. `LocalSource.set_location` counts and writes per photo and skips a photo whose folder has a site (the preview is right: pytest asserts `changed 1, skipped 1` before and after the fix). The extra write is `ServeApp._save_site`, run after it on confirm, which wrote the site into the `astro-id.json` of every folder of the scope without looking at the skips. Last good: none (the behaviour dates from "Location and time setup", 810f2bb); first bad: the same commit. Triggers: an album or folder scope, no "also replace GPS", a scope folder that already has a site.
3. Documented here; brief: the write must match the preview.
4. Hypotheses: H1 `set_location` writes the skipped folder (no: its own test shows skipped folders untouched); H2 `_save_site` writes every scope folder (yes); H3 the page sends `overwrite` by itself (no: the box is unticked in the gate run).
5. Test: `tests/test_local_serve.py::test_album_location_leaves_a_folder_with_its_own_site_alone` failed before (the folder's site became the album's) and passes after.
6. Review: the folder scope has the same hole (preview "0 of 3, 3 keep theirs", write overwrote): same fix covers it. Facet mode is untouched: the guard runs only when the client can grant folders (`self.grants`, standalone), because in Facet "keep theirs" counts Facet GPS and Confirm has always written the folder's setup. "Also replace GPS" still overwrites on purpose.
7. Verify: the pytest above; gate 3 row 14 (album over nightB and nightC) in round 2.

## B-P13 Standalone panel, GUI-path round 1 (2026-11-22, FIXED on branch gui-path; page 2026-11-22.1)
Gate numbers are the checks of the 2026-11-21 GUI-path gate 3 (specs f to i) and gate 4 (sense critics). Facet add-on mode is unchanged: every change is gated on `LOCAL` or `body.local`.

| Gate | Break | Fix | Test |
|---|---|---|---|
| I8 (f 12a) | the location box kept the last folder's coordinates | `resetForLoad` clears box, name, preview, overwrite tick | panel-local "a new load clears the location box..." |
| I8 (f 14a) | "For" kept the folder chosen before | `resetForLoad` empties the select, so the first option (the album) wins | same |
| U18/U16 (h D0) | Facet layout painted before api/state | the server sends `<body class="local">`; `init` sets `LOCAL` and the standalone words before its first await | pytest `test_standalone_page_carries_its_mode...`, panel-local "the standalone page knows its mode..." |
| I8 (h D5) | the old folder's rows, about line and setup line stayed while the next loaded | `loadBegin` clears them and dims the steps; a failed load brings them back | panel-local I8 tests |
| I8/I9 (h D6) | out-of-order answers left the page on the older load | `loadSeq`: the newest load wins, older answers are dropped | panel-local I9 tests |
| U7 (f 3) | "camera clock right" on a folder with no saved time | `timeSet`: only a saved or typed offset counts; the horizon hint also shows in the step 2 badge and in step 4 | panel-local U7 tests |
| Dirty (h D7) | F5 with unsaved results lost them silently | `beforeunload` while results are unsaved (standalone only: the add-on reloads itself on an update) | panel-local "brief Dirty" |
| I3 (g, 390 px) | the typed-path error did not wrap | `overflow-wrap:anywhere` on errors | g spec |
| U14 (g) | the typed-path error showed under Browse | own line `typedMsg` under the typed field | panel-local typed-path tests |
| U3 | duplicate "About the loaded set" line (and the word "set"), empty divider under the load bar | hidden in standalone; divider only while the load box is open | panel-local "U3" |
| D8 | header spanned the window, content 1100 px | header padded to the same column | g probe |
| F4 | layout shift 0.096 when results arrived | step 4 opens with the solve with skeleton rows of the final height; step 3 stays open | panel-local F4 test, g flow-metrics |
| gate 4 F2/D6 | Save stayed filled after a save; "N object tags" next to "+52 -0" | Save rests (outline, off) until something changes; one count | panel-local F2/D6 |
| gate 4 D6 | Preview filled on an empty box | outline until the box has text | panel-local D6 |
| gate 4 F2 | Browse filled over Previous runs | the top Previous run is the filled one; none once a folder is loaded | panel-local F2 |
| gate 4 U18 | "Culling (low priority)" | "Culling" (both modes) | panel-local U18, test_facet_addon |
| I8/I16 (round 2) | an older load finishing last on the server left the server on folder A while the page showed B (Plate solve and Save would act on A) | the page sends `seq` with every standalone load; `App.seq_load` runs loads one at a time and drops a lower number as `{"stale": true}`, which the page ignores; no `seq` (Facet, CLI, old pages) behaves as before | pytest `test_two_loads_the_older_one_finishing_last...`, panel-local I9/I16, h D6 (`api/loaded` names nightB) |
| I9/I16 (review) | a reload restarted the page's counter below the server's last number: the first loads came back stale and the page stayed dimmed | counter seeded from `Date.now()`; every stale branch clears loading and redraws from `api/loaded`; Load again and album Load rest while the native dialog is open | panel-local stale and native tests, h D6b |
| B-P12 edge | "keep" was derived from the folder's own file only | `LocalSource.set_location` reports `kept_folders` (every photo skipped), the same rule as the preview | `test_location_reports_the_folders_whose_photos_all_keep_their_site` |
| U7 (round 3) | step 4 badge said "not saved" after a save | "N saved" | panel-local U7 (round3) |
| U3 (round 2) | a bare "setup saved" line above "Setup saved for this folder: ..." | standalone shows only the setup line | panel-local "U3 (round2b)" |
Not done: the version badge still appears when api/state answers (the server could embed it).

## B-P14 Add-on mode, Facet-side gate 3 (2026-11-22, FIXED on branch gui-path-addon; page 2026-11-22.3)
Source: Facet's gate 3 run of the panel inside Facet (add-on mode), defects 8 to 13 (defect 7, the files written beside the photos, waited for the owner: fixed as B-P15).
1. Triage: six separate defects, below.
2. Narrow (delta): last good: none for 13 and 12 (since the add-on mode of 2026-11-11); 9 since the album load of B-P9; first bad for each is the build 0004225 under Facet 8bd10bcea.
3. Documented here.
4. Hypotheses and results:

| # | Break | Cause | Fix | Test |
|---|---|---|---|---|
| 13 | "This Facet is older than Astro needs (add-on API 1 or newer)" on every state | `facet_assessment` read a missing `facet_api` as False for an add-on token; no Facet branch sends it in `status` (it is in the manifest, which Facet validates) | missing is unknown (None, a WARN row in `check`); only a reported number below `MIN_FACET_API` is too old | `test_requirements.py` (check rows, feature mapping) |
| 10 | "Review, then Save to Facet." after Save | `saveClean` was set only in standalone | add-on mode sets it too: "Saved N photo(s) to Facet." and the step 4 badge "N saved" | panel.test.js B-P14 |
| 9 | "Load Album #6" while the album list is in flight; the label "Album #6" once sent and kept | the name fell back to `#id` | `B.albumWhat`: no name, no placeholder: "Load this album" (disabled), nothing sent; the list arrival redraws; `restoredLoad` drops a kept placeholder | bridge.test.js, panel.test.js |
| 11 | 6 px sideways scroll at 390 px, saved state | the Objects button was unbreakable | cells and that button wrap; step boxes `min-width:0` | panel.test.js (CSS rules; browser check on the Facet side) |
| 12 | `ConnectionAbortedError` traceback on each `/health` hang-up | stdlib `handle_error` prints every handler exception | `keeper.QuietServerMixin` on both servers | `test_a_client_that_hangs_up_leaves_no_traceback` |
| 8 | panel white in dark Facet | no theme signal | bridge accepts `theme`; `data-theme` beats `prefers-color-scheme`; Facet does not send it yet | bridge.test.js, panel.test.js |

5. to 7. Analytical review: 13 keeps the FAIL for a reported number below the minimum; the facet_mode row still warns when features say it cannot write. 12 hides only client-gone errors; any other exception still prints. 8 changes nothing until Facet sends `theme`.

## B-P15 Add-on mode wrote astro-id.json and the solve report beside the photos (2026-12-05, FIXED on branch addon-data-home; page 2026-12-05.1)
Source: Facet's gate 3 run in add-on mode (2026-11-22), defect 7. Owner decision 2026-12-05: add-on mode stops writing beside the photos; standalone and the CLI unchanged. Plan: [2026-12-05-addon-data-home](plans/2026-12-05-addon-data-home.md).
1. Triage: Plate solve in add-on mode wrote `astro-id.json` in the photo folder (the panel's Solve sends `api/save-config` first) and `astro-id-report.csv` in `<folder>-annotated` next to it. On a library of NAS originals that is a write into the originals' folders; the gate had to answer `api/save-config` itself and redirect the report to run at all.
2. Narrow (delta): no last good; since the add-on mode of 2026-11-11 the add-on shared the CLI's file layout. Writers: `session.save_folder_config` (Save setup, and Solve through it), `App._save_site` (Save location), `cli.solve_files` (report). Readers: everything through `config.find_config`.
3. Documented here and in [DETAILS](../DETAILS.md) (decision 2026-12-05, gotcha "add-on data home").
4. Hypotheses: (a) a per-call parameter through the engine; (b) a process-wide data home read by `find_config` and used by the writers. (b) chosen: one process is one mode, and every reader already goes through `find_config`.
5. Test: `test_addon_mode_leaves_the_photo_folder_unchanged` (Save location, Save setup, preview and a solve through the real `run_session` / `solve_files` with a stubbed `process`; the photo folder and its parent are byte for byte the same; the engine read the add-on's copy). It fails with `set_data_home` removed from `finish_addon`. `test_without_a_data_home_setup_and_report_stay_beside_the_photos` and `test_data_home_entries_are_per_folder` cover the other modes and the lookup order.
6. Analytical review: Export still writes `<folder>-annotated` copies, on the user's explicit request (out of scope); so does `api/solve` if a caller other than the panel asks for labeled copies (`labeled_copies.on`, `no_overlay: false`) or names an `overlay_dir` (the panel never does). `facet serve` without `--addon` is unchanged (the decision names add-on mode). An old `astro-id.json` beside the photos is read until the add-on saves its own entry, then the entry wins; deleting the beside file is the user's call. A folder reached by two paths (a mapped drive and a UNC path) gets two entries, as two libraries would have two paths.
7. Verify: Python, Node and docs suites green on the branch; a gate 3 rerun on the Facet side without the NAS guard's `api/save-config` answer and `overlay_dir` is the browser check.

## B-P16 Standalone round 2: bug-hunt findings and the Previous-runs defect (2026-12-05, FIXED on branch standalone-round2)
Triage: an exploratory bug hunt on the round-1 standalone build (a tree shaped like a real camera card copy, built from the example frames) found 26 findings; the owner also hit one by hand: Previous runs offered a parent folder (no setup of its own) whose solved night was in its subfolder `astro`, and opening it looked like a fresh, unsolved night.
Narrow (delta): last good = none for these flows (they were never gated); first bad = the 2026-11-20 change "one folder, its own settings" (`find_config` folder-only, non-recursive loads) left recent entries recorded under the older recursive rule and gave the page no word about subfolders. The combination that breaks: a parent folder in Previous runs + the night in a subfolder + the non-recursive load.
Hypotheses tested: stale counts in the recent table (yes: recorded counts, never recounted); a missing hint (yes: the page never named subfolders); a lost setup (no: the subfolder's `astro-id.json` was intact).
Review: the same root (the page trusted what was recorded at load time instead of the disk now) also explained P01 (moved folders) and N01 (two different counts of "tags"). Every fix is gated on standalone (`App.grants`, `LOCAL`); add-on mode is unchanged (pytest add-on suites, panel tests).
Verify: each finding has a test named by its id that failed on the code before round 2 (afa6398) and passes now; gate 3 specs j (real shape), k (old profiles afa6398 and 810f2bb) and n (lifecycle) cover the flows.

| Id | Finding | Fix | Test |
|---|---|---|---|
| H01 | a parent folder in Previous runs looked unsolved; its night was in a subfolder | recent entries recounted now (`folder_state`); the setup line names the solved subfolder with "Open it" | `test_H01_H02_...`, `test_H01_P01_...`, j2, k2 |
| H02 | a folder with no photos of its own said only "No photos" | the setup line lists its subfolders with photos or setup, one click each (the page first drew it only for a folder with photos; spec l row L1 caught that) | `test_H01_H02_...`, l L1 |
| H03 | two folders named "astro" looked the same in Previous runs | "parent › name", the full path on hover | panel-local H03 |
| P01 | a moved folder stayed as a dead entry; counts were stale | `missing` entries say "folder not found (moved?)" with Remove (`api/recent/remove`) | `test_P01_...`, panel-local P01 |
| R01, S01 | results lived only in the tab until Save; a closed tab lost them | each photo saved as it finishes (`_row_saver`), a `row` event per photo | `test_R01_S01_...` |
| S02 | F5 during a solve showed nothing of it | `api/job` names `paths` and `label`; the page rejoins the run | `test_S02_...`, n3 |
| S03 | no way to stop a long solve | Stop: ends after the current photo; saved photos stay | `test_S03_...` |
| S04 | loading another folder during a solve left the solve running on the first | a load while solving is refused (409) naming the folder and count | `test_S04_...` |
| W01 | a solve wrote a report and an `-annotated` folder before Export | `SessionOptions.no_report` in standalone | `test_W01_...` |
| N01 | "names" in the rows and "object tags" in the summary counted different things | rows and summary count object tags + status tags from what is saved | `test_N01_...` |
| U01 | Undo said "Save writes them again" with no Save in standalone | "Plate solve again to label them"; rows, viewer and Export cleared | panel-local U01 |
| U02 | Export drew from the tab's results after an Undo | Export reads the sidecar only in standalone | `test_U02_...` |
| X01 | the last folder's export line stayed after a new load | reset on load | panel-local X01 |
| E01 | Export did not say it replaced older copies | "(N replaced older copies)" and the full folder | `test_E01_...` |
| T01 | a new folder said "2. Time: not set yet" (owner: offset defaults to 0) | time always set in standalone, `+00m` sent | decision tests, panel-local T01, j2 |
| T02 | the "sky below the horizon" warning vanished on reload | kept as `clock_warning` until the offset changes | `test_T02_...` |
| T03 | a typo in the offset became the setup | checked beside the box; the last valid value is kept and sent | bridge T03 |
| T04 | Compute offset with the box still at the computer's time gave 0 | asks for the camera's time | panel-local T04 |
| G01 | photo GPS offered under a confusing "From photo GPS"; "also replace" shown | "Use the photos' own GPS" and the badge says so; overwrite box hidden | panel-local G01, j5 |
| K01 | Culling rule words were setting names | plain rule words, "keep 3 · review 2 · reject 0" | panel-local K01 |
| C01 | Apply tag said "N frame(s) tagged, M saved photo(s) checked" | plain sentence naming what was left alone and why | panel-local C01 |
| L01 | the location wait said "checking..."; lat/lon swapped silently | "looking up the elevation...", a swap hint, Enter previews and saves | panel-local L01 |
| D01 | a stopped server said "Facet or the add-on restarted" | "Start astro-id serve again, then refresh this page"; the solve poll says it too and keeps asking, so a restart mid-solve ends in "The plate solve was lost" (spec n3 caught the Facet words there) | bridge D01, panel-local D01, n3 |
| D02 | F5 after a restart: a bare "not found" | bare-port address with a kept cookie; old addresses forward; a plain page instead of 404 | `test_d02_...`, n2 |
| A01 | album controls in a tool that is not an organizer | albums removed from the standalone page | panel-local A01, decision test |
| j4 | an Export folder could be loaded as a night | "This is an Export folder (labeled copies)" | `test_j4_...`, j4 |

## B-P17 Standalone round 2, bug hunt 2 (2026-12-05, OPEN: misleads fixed, 4 cosmetic and part of R2-14 open)
Triage: a second exploratory session on the round-2 build (same fixture shape and charter as hunt 1) re-ran the 26 first-hunt rows (21 fixed, 5 partly: H02, T02, D01, C01, P01) and found 17 new issues (1 blocks, 8 misleads, 8 cosmetic). Report and shots: the private dev-notes, `gui-tests/2026-12-05-bug-hunt-2/`.
Fixed, each with a test named by its id that failed first:
- R2-01 (blocks): a tab still showing another folder mixed its photos into the held folder and wrote its setup there. A write naming photos outside the held folder is refused (409, "This page is behind ... Refresh this page"); albums and loads are exempt. `test_R2_01_...`.
- R2-04 (T02 partly): the clock warning was lost after Stop. A stopped run keeps it like a finished one. `test_R2_04_...`.
- R2-06: "The solved night is in the subfolder astro" when that subfolder was only set up; other subfolders were not named. Now "set up" vs "solved", and the others are listed. panel-local R2-06.
- Subfolder "solved" count (found by gate spec j after the R2-06 change): it came from the index only, so a night whose label files were copied in read "set up". It now counts the label files beside existing photos (a leftover of a deleted photo does not count). `test_H01_R2_06_...`.
- D01 (partly): the load box still used the Facet words when astro-id was not answering. panel-local D01 (load box). Hunt 2 named only the load box as still open for D01; it is closed now.
Fixed in branch `round2-hunt2` (2026-12-05), each with a test named by its id that failed first:
- R2-02 (owner default: refuse a second tab): one tab holds astro-id; a second tab's load and a lost tab's writes are refused with words pointing to the first tab. `test_decision_2026_12_05_R2_02_...`, bridge and panel-local R2-02.
- R2-03: a time change after a solve clears the old clock warning and says the saved labels used the old clock; a time change during a solve is refused and the field goes back. Gate 3 spec o.
- R2-05 (owner default: finish the rest): after Stop, a lost run or a reload of a partly solved folder the button reads "Solve the N photos left" and solves only those; saved rows keep "saved". panel-local R2-05.
- R2-07, R2-15: the last run of each folder is kept beside the ledger and handed back on load (rows, Done line, Culling, Apply tag) while its label files are there. `test_R2_07_R2_15_...`, panel-local R2-07.
- R2-08 / C01: Apply tag with the tick box off says to tick it for the N flagged frames. Gate 3 spec o.
- R2-09: a new load resets the viewer, confidence, export and culling choices. Gate 3 spec o.
- R2-10 / P01: Previous runs counts only label files whose photo exists; a missing single photo is called a photo. `test_R2_10_...`, panel-local R2-16 / P01.
- R2-14 (partly): program errors read as plain sentences (`plain_error`), "1 photo" not "(1 photos)", "all saved" never above "not saved". `test_R2_14_...`, panel-local R2-14, R2-05 / R2-14.
- R2-16: an Export folder gets no "New folder" line and is kept out of Previous runs. `test_R2_16_...`.
- H02 (rest): a subfolder whose photos are further down is named with "N photos further down". `test_H02_a_subfolder_...`, panel-local H02.
Open (next round, cosmetic): R2-11 the first F5 after the page was down shows nothing loaded; R2-12 words while the server is down mid-solve; R2-13 the typed-path error at 390 px is at the screen edge; R2-14 rest (a relative typed path is looked up in the program folder; the viewer's stray dot; a RAW-only folder's badge says JPG); R2-17 Undo on many photos shows no progress.

## B-P21 to B-P24: Folder info site and zone (2026-12-22, FIXED 0.15.1 on branch `site-fixes`, plan docs/plans/2026-12-22-site-fixes.md)
Owner 2026-12-22: "go" on the open items (B-P21, B-P22 found by the 0.13.2 GUI test; B-P23, B-P24 his requests).

### B-P21 An emptied "Camera clock zone" was never saved
1. Triage: clear the box in 1. Folder info, Tab: `astro-id.toml` keeps `timezone`.
2. Narrow (delta): the page sends `tz: ""` (`opts()`); `session_opts` turns it into None and `save_folder_config` sets `timezone` only `if opts.tz` (so since 38159c1, the first save-config): "" meant "no change". No last good: a zone could never be removed from the page. The album setup drops None values the same way.
3. Documented here.
4. Hypotheses: H1 the page never sends the change (no: `tz` is in the `offset`/`tol`/`tz` change loop, autosaved); H2 the server reads "" as no change (yes).
5. Fix: `App.save_config` takes a `tz` key that is present and blank as "remove": `extra["timezone"] = None` for each folder file and `save_album_config(..., drop=("timezone",))` for the album; a caller that sends no `tz` changes nothing; `session_opts` strips blanks. The page shows the saved zone or nothing (`f.timezone || fcfg.timezone || ""`; Facet mode kept the last folder's zone in the box).
6. Review: other blank keys (`offset` "" = clock right, `notes` "" = removed) already had a meaning; only `tz` read blank as unchanged. An album whose own setup has no zone shows the folder's (as the sky labels and export do), so an autosave never clears a folder's zone it did not show.
7. Verify: `tests/test_local_serve.py::test_bp21_an_emptied_camera_clock_zone_is_removed` (fails on 0.15.0, passes on 0.15.1); panel-local "B-P21 (0.15.1)".

### B-P22 Standalone: a folder site already set could not be changed
1. Triage: a folder with a saved site; type another, Preview: "0 of 1 photo will get this location (1 keep theirs)"; Save location wrote nothing.
2. Narrow (delta): `LocalSource.set_location` skipped a photo when `_site(p)` (the folder file's own site) was set and `overwrite` was off; such a folder went into `kept_folders` and `App._save_site` left it alone. The standalone page hides "also replace" (`#locOverwriteRow`), both since a58efbe (0.5.0, B-P12's album rule). The album case (another folder's own site is kept) is right; the folder case set the very thing it was asked to replace.
3. Documented here.
4. Hypotheses: H1 the page sends the old site (no: the server's preview counts 0 changed); H2 `_site` counts the folder's own site as the photo's own (yes); H3 `merge_config` keeps the old site (no: it replaces `site`).
5. Fix: with `path_prefix` (a folder) no photo is skipped for the folder file's site; with `album_id` B-P12 stays. A photo's own position (EXIF, XMP, its own file) still outranks the folder's in the solve (`photoinfo.list_site`), as before.
6. Review: Facet mode is not touched (Facet's `set_gps` skips camera GPS). `test_location_reports_the_folders_whose_photos_all_keep_their_site` and `test_local_source.py::test_set_location_writes_folder_site` encoded the folder case; the first now checks the album case, the second that a folder's own site is replaced without "overwrite". The GUI run found the Site name box kept the saved site's name while a new spot was previewed (Save would name the new place after the old one): the page now drops that name for a spot more than about 0.006 degrees away and offers the scope's name (panel-local "B-P22 (0.15.1, GUI run)").
7. Verify: `tests/test_local_serve.py::test_bp22_a_folder_site_already_set_can_be_changed` (fails on 0.15.0), `test_album_location_leaves_a_folder_with_its_own_site_alone` unchanged and passing.

### B-P23 No page control for `share_site`
Request, not a defect: `share_site` (0.13.2) could only be typed into the file. Folder info has a checkbox "Send the site's coordinates with the labels", off by default, with a one-line tooltip on privacy; `save_config` writes `share_site = true` under `[settings]` or removes the key; `folder_config` reports it. Tests: `test_bp23_share_site_is_a_folder_setting_saved_from_the_page`; panel-local "B-P23 (0.15.1)".

### B-P24 The site command and the page still looked the elevation up online
1. Triage: 0.13.2 dropped the USGS lookup for `--site`; `astro-id site` and the page's Preview without an elevation still called `site.fetch_elevation` (`App.elevation`), the manifest listed `epqs.nationalmap.gov`, and `run_site` saved 0 m for a blank answer.
2. Narrow: callers of `fetch_elevation`: `run_site` and `App._elevation` (`App.location`); 0.15.0 had only made it return None offline. The viewer's "Elevation 0 m" for an unknown one came from `config.site_from_dict` / `parse_site` / `_gps_site` turning a missing elevation into 0.0, which `steps.site_step` reported.
3. Documented here.
4. Hypotheses: none to test (a removal); the "0 m" text: H1 the page rounds a missing value (no: `vloc.elev` shows only a number), H2 the engine reports 0.0 (yes).
5. Fix: `EPQS`, `parse_epqs`, `fetch_elevation`, `App._elevation` / `App.elevation`, the manifest host and the notice are gone; `run_site` asks "Elevation in metres, optional (blank = unknown)" (or the saved one when the spot is kept) and saves none; `App.location` keeps the typed or Google Earth elevation, else none; the page's wait says "checking". `core.observer.Site.elev_known` (False when none was given; not part of equality): the sums still use 0 m, `site_step` leaves `elev_m` out. `geocode` keeps 0.15.0's offline refusal.
6. Review: the `capture` block keeps `elev_m` 0.0 for an unknown one (CONTRACT shape unchanged); the Python API's `Site(lat, lon)` is still 0 m and known (callers that build a Site say what they mean).
7. Verify: `tests/test_site.py` B-P24 tests (no lookup left; typed or unknown, never "0 m"; the site step), `tests/test_offline.py` (`astro-id site` opens no socket), `tests/test_facet_addon.py` (no epqs host; a typed decimal stays unknown), panel-local L01.

### B-P32 to B-P34 (panel-polish GUI run, relayed by the coordinator 2026-12-22)
- **B-P32** "0 kept their own" after a site save on a folder where one photo records GPS, while the status said "1 with their own GPS". 2 Narrow: `LocalSource.set_location` counted as kept only photos whose folder already had a site; a photo's own position (its file, `[photos]`, XMP, EXIF GPS) outranks the folder site in the solve (`photoinfo.list_site`, 0.12.19) and was counted "located". 4-5 H1 the page counts wrong (no: it prints the server's `changed`/`skipped`); H2 the source counts only folder sites (yes). Fix: `_own_position` counts such a photo as kept (the folder site is still written for the others); a folder that already has this very site counts neither (the source contract's "the same site again changes nothing", `test_source_contract.py::test_set_location_fills_missing_only_then_overwrite[local]`, which B-P22 alone had broken). 7 `test_bp32_a_photo_with_its_own_gps_is_counted_as_keeping_it` (fails on 0.15.0: 2 changed, 0 kept).
- **B-P33** Save location took about 8 s. 2 Narrow (timed in process on a copy of the same 9-photo folder): 0.15.0 Preview 2.03 s and Save 0.30 s with a fast USGS answer, the wait being `fetch_elevation(timeout=8)` on both calls; 0.15.1 Preview 0.01 s, Save 0.03 s, folder reload 0.03 s. Cause: the online elevation lookup (removed by B-P24). 7 `test_bp22_...` fails if `api/location` calls `requests.get`.
- **B-P34** the Site name box showed the end of a long name: Preview focuses it with the caret at the end. Fix: caret and scroll at the start (`setSelectionRange(0, 0)`). Panel-local "B-P34 (0.15.1)".

## B-P35, B-P36: step 1 status at 390 px and its count (2026-12-22, FIXED 0.15.2, plan docs/plans/2026-12-22-merge-0152.md)
From the panel-polish GUI run on a 9-photo folder with a saved site and one photo with its own GPS.
- **B-P35** at 390 px the step 1 status was cut with an ellipsis: the status is one line at most 60 % wide, and B-P27 keeps the title whole. Fix: under 561 px the summary wraps and a status that does not fit beside the title takes a second line (`flex:1 1 14em`, `white-space:normal`); wider windows keep the one-line rule. Test: panel-local "B-P35"; GUI at 390 px.
- **B-P36** "Tierra · all 9 photos · 1 with their own GPS": a photo's own position outranks the folder site (B-P32), so 8 photos use the site, not all 9. Fix: `locBadge` says `loc.site_most` "Tierra · 8 of 9 photos use it" plus `loc.own_n` "(1 has its own GPS)" (a plural on {n}); `loc.site_all` stays for a folder where no photo has its own GPS. Test: panel-local "B-P36" (fails on 0.15.1: "all 9 photos").

## B-P20 Standalone: "Solve again" said saved, the sidecar kept older labels (2026-12-21, FIXED 0.13.3 on branch `resolve-save`, plan docs/plans/2026-12-21-resolve-save.md)
**Brief.** gui-tester recheck of 0.13.2, 4 of 14 runs, any width: the viewer's Solve again showed "Solved again and saved: N names at the cut." but `<photo>.astro-id.json` kept `"made_by": "0.12.16"` and its mtime, and the Time tab kept the old rows after reopening. The server log showed the solve ran. Seen on photos 03 and 04 when solved first in a run, and once on 01; a second Solve again on 01 saved.
**Details.**
1. Triage: the page's line comes from this run's `row` event (`saved` = `apply_results` gave no error); `startRows` resets the photo to "wait" first, so the page repeated what the server said. The write path is `_row_saver` -> `sync.apply_results` -> `write_annotation` -> `LocalSource.put_annotation`.
2. Narrow (delta): the recheck script copies the folder (sidecars written by 0.12.16) fresh before every run while the server's ledger (`ASTRO_ID_LOCAL_LEDGER`) lives on. Reproduced on an isolated server and ledger with the same script: run 1 on an empty ledger saved all three photos (0.13.2); run 2, folder copied again, said "saved" for 03 and 04 and both files kept 0.12.16. 01 saved in run 2: its payload changes run to run (its step text holds the solve time, "0.9 s" / "1 s"), so its hash did not match the ledger. Last known good: none for this case. The same unit test fails at 0.12.15 (6121b2b, where Solve again arrived) and at 07f6497 (B-P19, where the "holds labels" check came in): Solve again was never reliable after a sidecar was replaced under a ledger that had seen the same payload; Folder Plate solve had the same gap.
3. Documented here.
4. Hypotheses: H1 (tester's guess) a race in `resolveEnded` reading `st.saved` from the earlier run's row; H2 `write_annotation` returns "unchanged" when the payload hash equals the ledger's record and the photo holds *some* astro-id labels (B-P19's check is presence only), so nothing is written and the row says saved; H3 the solve wrote another path.
5. H2 CONFIRMED: unit repro (save, save a new payload, put the older sidecar back, save the new payload again: "unchanged", file untouched) and the live repro above. H3 refuted (the log and ledger name the same path). H1 refuted as the cause: rows of the photo come only from this run. But a real defect next to it: `_merge_earlier_run` put the earlier run's rows in front of `job.events` while the run was still running, so the page's read index (`api/job?after=N`) moved and its last read gave this run's events again (and older rows): "photo" counted twice, older rows redrawn. Fix: `labels_held(ctx, path, expect)` compares the held payload's hash on a local folder (the sidecar is read back exactly as written), so older labels are rewritten; the merge appends; the page takes `row` events only for this run's photos and `resolveEnded` only a row of this run.
6. Review: Facet mode keeps the presence check (its read may reshape the payload; model D's summary has no geometry), noted as before in B-P19. A local re-save of the same labels now costs one indexed read (already paid by B-P19). Folder Plate solve, "Solve the N left" and Save to Facet go through the same `write_annotation`, so all are covered. Same recheck: (a) after Clear the line said "Saved in <photo>.astro-id.toml" over a removed file: Clear of the time or site now says "Cleared: this photo uses the folder's settings again. Solve again to use it." (`pinfo.cleared`); (b) "a tab that died without closing locks writes out": `_tab_refusal` let only a load take a stale hold, so a tab left open answered 409 to every write past the 180 s limit until a folder load or a restart; a hold not seen for `TAB_LIVE` now passes to the first tab that writes (as on a fresh server), and `api/photo-info` ("Set for this photo") is checked like the other writes.
7. Verify: tests/test_local_source.py `test_older_labels_in_the_sidecar_are_replaced_by_the_same_solve_again` (fails at 556dd37, 6121b2b, 07f6497; passes on the fix); tests/test_round2_standalone.py `test_0_13_3_a_tab_that_died_without_closing_lets_go_after_TAB_LIVE` and the event-order check in `test_owner_2026_12_18_solve_again_one_photo_joins_the_folder_run_and_keeps_its_sky_fit` (both fail before). Repro: the recheck script (folder copied fresh with 0.12.16 sidecars before each run, ledger kept, three photos per run in five orders, widths 390 and 1480) on an isolated server: before the fix run 2 said "saved" for 03 and 04 over files left at 0.12.16; on 0.13.3, after one run to seed the ledger with 0.13.3 hashes, 10 of 10 runs (30 Solve again clicks) rewrote every sidecar (`made_by` 0.13.3, new mtime, Time tab rows changed), 0 stale; the log shows the "other ones: writing them again" path 15 times (03 and 04; 01 differs by its solve time anyway).

## B-P19 Standalone: some sidecars held the tags but `annotations: {}`, reported as saved (2026-12-15, FIXED on branch `round2-hunt2`)
**Brief.** On the owner's test copy (0.8.2, `/dev`), Plate solve on a nine-photo folder said "all saved", but two sidecars (a Venus/Pleiades frame and a Cassiopeia/M31 frame; a third, Orion, too) held the object tags and `"annotations": {}`, so the viewer drew nothing. The same photos solved on a private copy the day before saved their labels.
**Details.**
1. Triage: the save path is `_row_saver` -> `sync.apply_results` -> `write_annotation` -> `LocalSource.put_annotation`. The run's own results held a version 1 payload for each (22 and 59 items, 6 KB and 20 KB), so the engine sent labels.
2. Narrow (delta): last good = a fresh ledger (private copy; my copy run 1: all nine saved, 50 KB sidecar for the 59-item frame, with the folder's `sky_labels.score` 0). First bad = the same code and photos with an older ledger: the copy's `local-ledger.sqlite` survives a fresh copy of the photos (it still lists two photos no longer in the folder, last written 2026-12-06), and its payload hashes for the two frames equal the hashes of this run's payloads. Reproduced on my copy: sidecars deleted, ledger kept, solve again -> the same two sidecars come back at the same sizes (121 and 293 bytes) with tags and `annotations: {}`, the page says "all saved". Photos whose payload hash had changed since the ledger's record were written.
3. Documented here.
4. Hypotheses: H1 a payload size cap (astro-id 500 KB, Facet 512 KB) drops the labels; H2 a tags-only write; H3 the folder's saved viewer setting (`sky_labels.score` 0) changes what is saved; H4 `write_annotation` trusts the ledger: same hash as recorded -> "unchanged", no write, although the photo no longer holds the labels; and an annotation error never reaches the row (`_row_saver` reads only `error`, the sync report put it in `annotation`).
5. H1 refuted (6-50 KB payloads, a fresh ledger stores them). H3 refuted (run 1 at score 0 saved all). H2 is H4's effect: the tags are re-added (the ledger's tags are missing from the photo) and the labels skipped. H4 CONFIRMED by the repro in step 2 and a unit repro (store, empty the sidecar's labels, save again: "unchanged", `{}` left). Fix (`facet/sync.py`): where reading the labels back is cheap (a local folder, or model D's summary), an "unchanged" hash is checked against the photo (`labels_held`) and the labels are written again when it holds none (with a log warning); a single write is read back and, if the labels are not there, the photo's report gets `error: sky labels not saved: ...` and no payload hash is recorded, so the next save writes again. `_record_photo` turns any annotation error of a solved photo into the report's `error`, which the standalone row shows as `save_error` and Save to Facet counts in `errors`.
6. Review: Facet mode without model D keeps trusting the ledger (reading full payloads back per photo is a network call each): the gap stays there, noted here. Model D re-saves cost one `annotations_summary` call per unchanged photo. Dry runs are untouched. A photo whose label read fails is treated as before (None = cannot say). The tags-and-no-labels shape can also come from any other loss of the sidecar's labels (hand edit, older build); all are now rewritten on the next solve or save.
7. Verify: tests/test_local_source.py `test_labels_lost_from_the_sidecar_are_written_again` and `test_a_label_write_that_does_not_stick_is_an_error` (both fail before the fix). `tests/live/standalone-gui/sky-viewer-check.mjs` now FAILS a photo saved as solved with object tags whose sidecar has no labels (it passed an empty sidecar before): on the stale-ledger copy it fails both frames on the old code and passes on the fix.

## B-P18 Standalone: a restart mid-solve left the page on "not answering" until F5 (2026-12-05, FIXED on branch `round2-hunt2`)
Triage: gate 3 spec n, test n3, failed in every full run (2 of 2) and passed when spec n ran alone. After the server restart `#solveinfo` stayed on "astro-id is not answering ... refresh this page" for the full 30 s and never reached "The plate solve was lost: astro-id was restarted".
Narrowing (delta, from the Playwright traces): the failing full run sent one `api/job` poll after the stop (refused) and then no poll at all, although the server was back on the same port 2.2 s after the stop (its log; the cookie still worked, `api/local/tab` answered 200 later). About 40 `api/thumb` fetches, still loading after the F5, were refused just before that poll. No code changed between the passing solo run and the failing full run: the difference is timing. Solo, the thumbnails had finished before the stop and the server was back within one 1.5 s poll interval; in the full run they were still in flight.
Cause: `bridge.js makeApi` counts failed fetches across every call (polls and thumbnails share `fails`); two in a row set `e.stale`. The page's `api()` then called `markStale`, which stops the solve poller (and the export, wait and fail pollers) and marks the page dead for good. `poll()` returning "keep asking" on `e.stale` had no effect, because its poller was already stopped. So it was a product bug: any real restart (Ctrl+C, run the command again) takes longer than two polls, and the page stayed stuck until F5. The old panel-local test for this only checked the text of `poll()`, so it passed.
Hypotheses ruled out: a different secret, cookie or port after the restart (same port, later calls answered 200); a slow start (2.2 s, not 30 s); the restart helper differing between runs (the same helper in both).
Fix: standalone only, a failed fetch marks astro-id as down (`markDown`: the standalone words in the header, nothing stopped or locked); the first `api()` call that answers clears it (`clearDown`; with no solve running that is the 15 s tab poll). A `markStale` that came while down (the self-update lost) is not undone by it (review attempt 1; panel-local "B-P18 (review)"). Facet mode is unchanged (a stale nonce or a gone add-on means close and reopen the panel). Tests that failed first: panel-local "B-P18: standalone, astro-id stopped then started again ..." (runs the page's `api()` against a scripted fetch), and gate 3 n3 now keeps the server down for 6 s, as a person would, then presses "Solve the N photos left" without F5 (red solo before the fix, green after). A second panel-local test keeps Facet mode dead after two failed fetches.
Related harness fix: gate3.py with `ASTRO_GATE3_SHEET` unset refuses `--spec l` with a clear message (exit 2) and, in a full run, skips spec l with a loud banner and exits 3 (gate incomplete) instead of a 3 ms failure.
Not changed: a thumbnail that failed while astro-id was down stays a "-" until the rows are drawn again (cosmetic; part of R2-12 in B-P17).

## B-I1 Language switch left two lists in the old language until F5 (2026-12-15, FIXED on branch `i18n`, 0.10.0)
- **Found by:** the GUI check of all 9 languages on a test copy. Previous runs rows ("12 photos · not solved yet ...", "Open") and the subfolder line ("The solved night is in the subfolder ... Open it", "Other subfolders") kept the previous language after a live switch. After F5 they were right in every language.
- **Cause:** `redrawWords()` redrew the setup line only when photos were loaded (a parent folder with only subfolders has none), and Previous runs is built once from `api/recent`.
- **Fix:** `redrawWords()` redraws the setup line whenever `setupCtx` exists and calls `loadRecent()` in standalone.
- **Also:** the Italian bundle had kept keep/review/reject in English in the culling strings. They are now da tenere / da rivedere / da scartare (20 strings). Tag values such as `astro-review` are unchanged.

## B-L1 Label priority: a focused arrow lost the focus after each move (2026-12-16, FIXED on branch `integrate`, 0.12.3)
- Seen by gui-tester on 0.12.2: after a click or Enter on a small arrow the focus sat on the button for ~100 ms, then
  fell to `<body>`; a second Enter did nothing.
- Cause: the label redraw's server answer calls `drawGroups(d.groups, d.score)`, which rebuilt `#vPrio` with
  `innerHTML` and dropped the focused button.
- Fix: `prioRender(box, html)` rebuilds the list and puts the focus back on the same arrow (or its pair when it
  became disabled). Disabled end arrows are now dimmed (opacity .15), not drawn like live ones.
- Not a bug, checked at the same time: with Stars first at confidence 50, Pleiades member names drop at narrow widths
  (8 of 11 names at 802 px, 11 of 11 at 1600 px). The cluster is too tight for every label at that size; the
  collision pass skips what does not fit. The unnamed M45 ring is a ring-only obstacle there (r > 2 fs).

## B-L2 Standalone: solved count and grade disagree between views (2026-12-16, FIXED 0.12.12)
- gui-tester on 0.12.2, dev copy of "sky tests": the recents line says "solved 9 of 9", step 3 says "6 / 9 solved"
  (03, 05, 08 shown "not solved"); the viewer header says grade C for photo 06, the list and the API say B.
- Not investigated yet. Likely two sources of truth (the run record vs the sidecars, or the B-G7 score lift
  changing the grade after the record was written).
- Grade half, 2026-12-17 (0.12.7, plan 2026-12-17-grade-labels): two different grades under one name. The viewer
  showed the solve grade (`calibration.grade`: matched stars and fit); the step 3 list showed the solve grade while a
  run was live (`review_rows` `grade`) and the quality grade after a reload (`sky_summary` read `quality.grade`).
  Fixed: the solve grade is only in Debug notes ("Solve check"), the quality grade only in Culling ("Cull grade").
  The solved-count half (recents 9 of 9 vs step 3 6 / 9) is still open.
- Solved-count half, 2026-12-17 (0.12.12, plan 2026-12-17-preview-blockers). Root cause: two definitions. Step 3
  (`index.html` `rowInfo` / `drawSolveBadge`) counts a photo as solved from the folder's last run (its row word) or,
  with no run, from the sky labels saved beside it (`p.sky`, the `astro-id` annotation payload). The recents line
  (`serve.App.recent`) and the subfolder list (`LocalSource.subfolders`) counted every `<photo>.astro-id.json` beside
  an existing file (`_sidecars_beside_photos`), whatever it held. A photo whose latest solve failed is never written,
  so the label file of an earlier good solve stays beside it: a re-solve where 03, 05 and 08 failed gives step 3
  "6 / 9" and recents "9 of 9" (reproduced in the test; the 0.12.2 run itself was not kept, so which setting made
  them fail there is not known; the `fast` speed mode leaves 3 of the 6 large gold frames unsolved, DETAILS 0.12.0). A
  label file with only status or user tags (none written since 0.8.2, but old folders hold them) and one beside a RAW
  whose JPG is the listed photo counted too.
- Fixed: one definition, `sources.local.solved_beside_photos`: of the photos a load lists (`listed_photos`, one per
  stem), those whose label file holds sky labels (`has_sky_labels`, through the store index as step 3 reads it) and
  whose latest solve did not fail (`App._failed_last`: the run in memory, else the folder's kept run). Recents and
  the subfolder list both use it. Evidence: `test_B_L2_a_photo_whose_latest_solve_failed_is_not_counted_by_its_earlier_labels`
  (step 3, recents, subfolder: (3, 3, 3) after a good run, (2, 2, 2) after a re-solve where one fails, also after a
  restart; the old code gave recents and subfolder 3) and `test_B_L2_a_label_file_without_sky_labels_is_not_solved`
  (old code: 4 for 1).
- Left open (owner decision): the earlier labels of a photo whose latest solve failed stay in its label file, so its
  viewer can still draw them while step 3 says "not solved". Facet mode removes astro-id's labels of a photo that did
  not solve (`sync.annotation_payload` None); standalone does not write a failed photo at all (R01).

## B-E6 A photo with no time in a folder that states a clock offset treats the PC clock as a confirmed time (2026-12-17, FIXED 0.12.12)
- Found while splitting `time_source` (plan 2026-12-17-debug-tiers). `config.resolve` sets `time_source` "config" whenever the folder's `astro-id.json` has a `clock_offset` (the standalone page always saves one, `+0m`). A photo with no EXIF time then runs at `datetime.now()` (`pipeline.process`), and `identify` treats "config" as a confirmed time: the unconfirmed-clock cap (64) is not applied to the Sun, Moon and planets, and with a site the horizon check runs at the PC clock.
- Effect: such a body can score above 64 at a time that is not the photo's, and with a site a catalogue object the fit did not see can be dropped as "below the horizon" at today's clock. The old step text "capped at candidate" was wrong in this case; 0.12.8 says what really happens.
- Not fixed here: the owner asked that engine output not change in the debug-tiers task. Likely fix: pass `"clock"` (not `fc.time_source`) to `identify` when there is no photo time, so it is treated as unconfirmed; re-run the golden set (gold 02 is the no-time photo; its date comes from the planets, so it should not move).
- Fixed 0.12.12 (plan 2026-12-17-preview-blockers): verified the proposed fix in the code and took it.
  `pipeline.process` passes `time_source="clock"` (and no `clock_default`) to `identify` when the photo has no time
  and the planets gave no date; "clock" is not "config" or "facet", so the bodies get the candidate cap and no
  horizon check runs. `identify` lets a clear planet fit overrule a "clock" time as it does an "exif" one (a folder
  with no file got "exif" for the same photo before). `steps`: the no-time step always says "capped at candidate";
  `correct_steps` names the time "clock". Evidence: `tests/test_no_time_clock.py` on a synthetic frame with no
  DateTimeOriginal and a frozen PC clock: a folder offset (+0m or +2h, with a site) now gives exactly the objects and
  scores of no offset at a clock 60 days off and at 1 day off, and nothing is dropped by the horizon; all 5 fail on
  the old code (3 of 25 objects dropped by the horizon at the clock 60 days off, the Moon 34 instead of 43, the step
  said "not capped"). Golden on a copy: 0 red, 2 amber (the baseline); gold 02 green (dated by its planets).

## B-E7 A negative folder clock offset fails every solve: "bad session option: 2" (2026-12-18, FIXED 0.12.15 on branch `viewer-panel`)
- Found by the gui-tester on folder "sky tests" (offset -9h41m) with the viewer's Solve again: the row read "no | bad session option: 2" in 0 s.
- Cause: `session._solve_args` built `["--offset", "-9h41m"]`; argparse reads a value starting with "-" as a flag and exits 2. A southern or western `--site` and `--time` had the same risk.
- Fix: those values go as `--offset=...`, `--site=...`, `--time=...`. Test: test_session "negative offset, site and time reach the engine".

## B-E8 Standalone: a photo with its own GPS solved with no site (2026-12-18, FIXED 0.12.19 on branch `site-time`)
- Owner, test folder of 9 photos: "site info on side is wrong, all photos show none, but one photo had it right, that was the loaded state". Step 1 said "1 of 9 photos have their own GPS: use it"; the viewer's Location tab said "no site set / Source none" for all.
- Narrowed: one photo (NIKON D300) records a position; another (NIKON D5500) has a GPS block with only its version tag, no position, so 1 of 9 is right. The standalone photo row's position was the folder site only; the photo's own GPS was offered as the folder's site, never used by the solve (decision 2026-11-20). The folder had no site, so every solve had none (site step `site_set: false`). Delta: Facet mode used each photo's Facet GPS as its site; standalone did not.
- Fix: the photo's own GPS is its site (altitude from the photo, else 0 m, no lookup); the folder site fills the rest; the Location tab and info box show the photo's GPS and whether the solve used it. Tests: test_site_time `test_a_photo_with_its_own_gps_uses_it_and_says_so`; panel "Location and Time tabs (0.12.19)".
- After, on a copy: the D300 photo solves at 47.62, 6.90, 365 m, zone +02:00 from the site (was -07:00 from this PC), time 21:53:52+02:00 (was 12:12:52-07:00 with the folder's -9h41m), Venus fit +28 min ±11 (was +63 geocentric, in the wrong zone); Venus confidence 100 both times (visibility, not position).

## B-E9 One clock offset from one camera applied to every camera (2026-12-18, FIXED 0.12.19 on branch `site-time`)
- Owner: "I don't trust the time offset: different dates and times, and same offset, please double check". The folder holds 6 cameras on 6 nights; step 2 Auto had set -9h41m ±120 from Jupiter on the D5500 photo, applied to all.
- Delta: the 12-17 file `+00m` / 15 (each photo at its EXIF time) vs the 12-18 `-9h41m` / 120. The D5500 photo has no zone in the file and no site, so its 23:30 was read in this PC's zone (-07:00). skyfield (de421) for Jupiter against the fitted time: camera right in -07:00 puts Jupiter 47 px from its disc, in +02:00 3.3 px, in +01:00 8.2 px (fit ±117 min, 5 px/h). So about 9 h of the offset is the zone, the rest inside the fit's uncertainty: the D5500 clock is not 9h41m off.
- Hypotheses: camera clock wrong (rejected); PC zone standing in (confirmed); one offset for every camera (confirmed, no camera anywhere).
- Fix: `clock_camera` limits the offset to one camera (others "not applied"); Auto fits only from that camera and refuses a fit made in a guessed zone; step 2 and the Time tab warn when a folder mixes cameras or nights. Tests: test_site_time (offset rule, frame time and steps, Auto per camera and zone guess, save-config); panel "step 2 (0.12.19)"; bridge "folderMix".
- After, on a copy with `+00m`/15: the D5500 photo keeps 23:30:01-07:00 (zone still this PC's: it has no site), Jupiter 100, Auto would show "-9h41m ... not a clock offset" with no Use. With the owner's `-9h41m` and `clock_camera` D5500: the D300 photo is not shifted ("not applied: other camera").

## B-E11 Capture model: zone, owner, privacy (2026-12-21, FIXED 0.13.2 on branch `capture-model`, plan docs/plans/2026-12-21-capture-model.md)
- Triage: two design reviews (Gemini, Fable) of the 0.13.1 time and site model.
- Narrowed (code, 0.13.1): `config.resolve` passed `tz_name` = None to `parse_time_flag` for a hint, `[photos]` time and a naive XMP time when the folder had no zone and no site, so they were read in this PC's zone although the photo's EXIF carried its own offset (`timeutil.true_time` used that offset on the EXIF path only); the folder's `timezone` outranked EXIF OffsetTime for a photo without its own site; `replace(tzinfo=ZoneInfo)` silently accepted DST-gap and fold times; `read_xmp` fell back to `photoshop:DateCreated` (a date alone = midnight); `facet:DateState=set` was trusted after another editor changed the time; `steps.site_step` put lat/lon into the text and data copied by Copy solver notes; Facet mode wrote per-photo times and sites to `[photos]` while Facet held its own.
- Fixed: see DETAILS 2026-12-21 (0.13.2). Open: the Facet per-photo write slot for add-on tokens is being added on Facet's side; until it ships the add-on keeps the `[photos]` fallback with the conflict row. The site step's position is dropped from Copy solver notes and from the payload sent to Facet (unless `share_site`); the standalone sidecar keeps it for the viewer.

### Found by the 0.13.2 GUI test (2026-12-21), open, not in lines 0.13.2 changed

- Fixed in 0.15.1 (B-P21): **Emptied "Camera clock zone" is never saved.** Empty the field, Tab: the folder file keeps `timezone`. Cause: `session.py` writes `timezone` only when `opts.tz` is truthy, and `serve.py` turns "" into None. Effect: a zone can be set but not removed from the page.
- Fixed in 0.15.1 (B-P22): **A folder site already set cannot be changed from the standalone page.** Preview says "0 of 1 photo will get this location (1 keep theirs)". Cause: `sources/local.py` `_site()` counts the folder's own site as the photo keeping its own; the "also replace" box is hidden in standalone.
- Fixed in 0.13.3 (B-P20): **a tab that died without closing locked writes out** ("astro-id is open in another tab now") until a restart or a folder load: `serve.py` `_tab_refusal` applied the 180 s staleness only to loads; "Set for this photo" was not checked at all.
- Fixed in 0.15.1 (B-P24): an elevation lookup that fails shows "elevation unknown" in the preview but "Elevation 0 m" in the Location tab.
- Fixed in 0.13.2: saving a folder site wrote the site's zone as the folder `timezone` (see DETAILS 0.13.2).

## B-E12 to B-E23: the independent review and the first library user (2026-12-21, FIXED 0.15.0 on branch `github-issues`, plan docs/plans/2026-12-21-review-issues.md)
Twelve bugs from GitHub. The three requests (#4, #5, #6) are in [FEATURES](../FEATURES.md#library-use-offline-and-photo-input-2026-12-21-0150).

### B-E12 The first Hipparcos download address answers 404 (GitHub #3)
1. Triage: `setup` worked, but only through the second address.
2. Narrow: Delta: on the same day the CDS address answered 404 and the CfA mirror 200, with the size of the whole file. No code changed. (On 2026-11-09 the CDS address had timed out.)
3. Document: here and in the GitHub issue.
4. Hypotheses: H1 the file moved at CDS (yes, as far as its answer shows); H2 a network fault here (no: the mirror and other sites answered).
5. Test: Asked both addresses for the file: 404 and 200.
6. Review: `THIRD_PARTY_NOTICES.md` named the same address; both corrected.
7. Verify: The mirror is first in `HIP_URLS`, CDS second. `tests/test_catalog_files.py`.

### B-E13 Importing astro_id turned off Pillow's image size limit for the whole program (GitHub #7)
1. Triage: `import astro_id.imageio` set `Image.MAX_IMAGE_PIXELS = None`.
2. Narrow: Delta: the value before and after the import, in a program that does nothing else.
3. Document: here and in the GitHub issue.
4. Hypotheses: One cause: a module-level setting that belongs to the whole process.
5. Test: Reading the setting after the import.
6. Review: Every place that opened a photo relied on it, so each now uses one function.
7. Verify: `core.image.open_image` lifts the limit only while a file is opened and puts it back. `tests/test_photo_input.py`.

### B-E14 16-bit PNG and TIFF photos load as pure white (GitHub #16)
1. Triage: A 16-bit gray photo gave no stars.
2. Narrow: Delta: the same photo as 8-bit JPG gave 9249 detections; as `I;16` its median and maximum were both 255.
3. Document: here and in the GitHub issue.
4. Hypotheses: H1 the file is damaged (no: the values are there); H2 Pillow's conversion to 8 bits clips instead of scaling (yes).
5. Test: Median and maximum after the conversion.
6. Review: 32-bit and float files have the same fault; the drawn copies too.
7. Verify: `core.image.eight_bit` scales them (16-bit: divided by 257), used by the solver input and the drawings. `tests/test_photo_input.py`.

### B-E15 Windows: every solve fails when the temp folder has non-ASCII letters (GitHub #12)
1. Triage: Every ASTAP run failed after about 0.2 s and the photo was reported as unsolved for lack of stars.
2. Narrow: Delta: the same photo solves with a plain `TEMP`; it fails with accented or Chinese letters in it. The photo's own folder does not matter.
3. Document: here and in the GitHub issue.
4. Hypotheses: H1 the photo's path (no); H2 the path of the temporary picture given to ASTAP (yes).
5. Test: `TEMP` set to both kinds of folder.
6. Review: A star database in such a folder has the same problem; the message hid the cause.
7. Verify: The picture and the database are named by their short 8.3 path; without one the work folder is in ProgramData or Public and the database gets a temporary junction there, removed after the solve. The reason given now comes from ASTAP's exit code. `tests/test_solve_limits.py`.

### B-E16 Wrong plate solutions on wide fields are accepted as grade C (GitHub #8)
1. Triage: Random sky positions passed the check of the full-frame fit. Not seen on a real photo: ASTAP itself returned no wrong plate on 16 random star fields.
2. Narrow: Delta: 40 of 40 and 31 of 40 random plates accepted on two photos. The narrow-field path rejects them, because it tests for chance matches; the wide path did not.
3. Document: here and in the GitHub issue.
4. Hypotheses: H1 six matches are too few to prove a plate among thousands of detections (yes); H2 a cap on the fit error is enough (no: a right plate has 9.5 px, inside the wrong ones' 8 to 20 px).
5. Test: 53 accepted random plates and the right plates of 14 photos, scored by the new test: 2e-3 or more against 10^-5.8 or less.
6. Review: The narrow-field check is unchanged. A grade C that stays is still weak, and says so.
7. Verify: `core.solve.chance_match`, limit 1e-5. `tests/test_chance_match.py`.

### B-E17 A bad catalogue download is cached for good (GitHub #10)
1. Triage: After one download behind a Wi-Fi sign-in page every later solve failed, with no hint of the cause.
2. Narrow: Delta: a normal answer against an HTML answer with status 200: both were kept. The second gave 0 stars, saved as `hipparcos.npz`.
3. Document: here and in the GitHub issue.
4. Hypotheses: H1 the answer is not checked (yes); H2 the reduced copy hides it for good (yes); H3 parallel first runs share one `.part` name (yes, by reading).
5. Test: A simulated HTML answer and a cut-off `.npz`.
6. Review: The other catalogue files had the same fault.
7. Verify: Size, first bytes and star count are checked on download and on reading; a damaged file is fetched again; unique temporary names. `tests/test_catalog_files.py`.

### B-E18 Portrait RAW photos get wrong label coordinates, even at grade A (GitHub #9)
1. Triage: Labels of a portrait RAW sat in the wrong place, and the lower part of the picture had none.
2. Narrow: Delta: Orientation 1 is right, 6 is wrong: size read 2400 x 1600, pixels solved 1600 x 2400. Polaris was 1.5 times too far out.
3. Document: here and in the GitHub issue.
4. Hypotheses: One cause: the size is read unrotated, and the RAW decoder rotates the pixels.
5. Test: A synthetic portrait DNG made from an example photo.
6. Review: A shape mismatch from any caller has the same effect, so `solve_gray` now refuses it.
7. Verify: RAW files are decoded with `user_flip=0`. Not tried on a portrait RAW from a real camera. Labels saved for a portrait RAW before 0.15.0 stay wrong until the photo is solved again. `tests/test_photo_input.py`.

### B-E19 Portrait JPGs: the labeled copy is sideways, Moon labels can be 90 degrees off (GitHub #11)
1. Triage: Names sat on the right stars, but the copy was sideways; the Moon's pole angle was the same for a landscape and a portrait photo.
2. Narrow: Delta: Orientation 1 against 6 of the same picture.
3. Document: here and in the GitHub issue.
4. Hypotheses: H1 the copy loses the tag (yes); H2 "camera level" uses the stored picture's up (yes).
5. Test: Both orientations of one picture, sky and Moon.
6. Review: Which pixel space coordinates belong to was never written down: now in DETAILS "Pixel space".
7. Verify: Drawn copies are turned with their labels; the Moon's up means up in the upright photo. Saved coordinates are unchanged. `tests/test_orientation.py`.

### B-E20 `--site` and `--offset` refuse values that start with a minus (GitHub #17)
1. Triage: `--site -33.8,151` and `--offset -1h` ended with exit code 2.
2. Narrow: Delta: `--site=-33.8,151` works, the form with a space does not.
3. Document: here and in the GitHub issue.
4. Hypotheses: One cause: the option parser takes a word that starts with a minus for another option.
5. Test: Both forms, each command.
6. Review: B-E7 is the same cause in the session's own call; `--time`, `--north-angle` and the hint options have it too.
7. Verify: `vocab.join_minus` joins such a value to its option. `tests/test_cli_minus.py`.

### B-E21 `solve_image` uploads failed photos by default when a nova key is set (GitHub #13)
1. Triage: A program that uses astro-id as a library sent a photo out without asking for it.
2. Narrow: Delta: with and without `ASTROMETRY_API_KEY`, all else equal.
3. Document: here and in the GitHub issue.
4. Hypotheses: One cause: `use_fallback` was on by default.
5. Test: A replaced upload function counts the calls.
6. Review: `tools/golden.py` left it on too, although its text says nothing leaves the computer.
7. Verify: Off by default in the library and in the golden harness; the command line keeps its choice. `tests/test_offline.py`.

### B-E22 The file's edit time is used as the capture time (GitHub #15)
1. Triage: A photo without DateTimeOriginal, in a folder with a clock offset, had its planets placed for the wrong moment, without a warning.
2. Narrow: Delta: an example photo with an edit date 7 days late: Jupiter and Mars went from confidence 100 to 0.
3. Document: here and in the GitHub issue.
4. Hypotheses: One cause: EXIF tag 306 was read as a capture time, and the folder's offset then confirmed it.
5. Test: The same photo with and without the capture time.
6. Review: The clock fits of a session and of the panel must leave such photos out: done.
7. Verify: The time is used but never confirmed, and a warning says so (`clock.note` `edit_time`). `tests/test_edit_time.py`.

### B-E23 Windows: the add-on leaves processes running after it is stopped (GitHub #14)
1. Triage: When the outer process ended, the worker and its launcher lived on and kept the port.
2. Narrow: Delta: with `uv.exe` among the parents it stops, without it it does not.
3. Document: here and in the GitHub issue.
4. Hypotheses: H1 only the direct parent is watched without uv, and that is the worker's own launcher (yes); H2 the watch does not work at all (no: it works under uv).
5. Test: Real processes: the outer one is ended, the rest must follow.
6. Review: This explains one way B-T1 leaves processes behind (its H2). B-T1 stays open: its timeout under load is not shown to be gone. 2026-12-23: the timeout (H1) is fixed too, by a kill-on-close job object (GitHub #14).
7. Verify: The keeper gives its PID to every process it starts, and they end with it. `tests/test_lifeline.py`.

## B-P25 to B-P31: panel polish from the 0.13.0 GUI run (2026-12-22, FIXED for 0.15.2 on branch `panel-polish`, plan docs/plans/2026-12-22-panel-polish.md)
Each item re-checked on `astro-id-0.15.0-71591a8` (port 5021, a D: copy of the test folders) before the fix; all seven were still there. The "unknown elevation shows 0 m" item of the same TODO line went to the parallel site branch.

### B-P25 The Folder info line names astro-id.json after a save moved it on
1. Triage: On a folder with only an older `astro-id.json`, the line said "Saved as you change it, in .../astro-id.json"; after the first save (which writes `astro-id.toml` and renames the JSON to `.bak`) it kept the old name until a reload.
2. Narrow: Delta: the notes autosave updated the line (`r.written[0]`), the other writes did not: Set for this photo into the folder file, the solve's clock warning, and any redraw from the cached `folders` entry.
3. Document: here.
4. Hypotheses: H1 the line names the file read, not the file written (yes: `fcfg.file`); H2 the page's `folders` entry is never told a save moved the file (yes).
5. Test: `test_folder_info_names_the_file_the_next_save_writes_and_the_older_file_read_until_then`; panel-local "B-P25".
6. Review: Add-on mode writes the data-home entry, so its target is never the file beside the photos either; `config_target` creates that entry, so the listing uses the new `config.target_file`, which creates nothing.
7. Verify: `folder_config` sends `target` and `read_from`; the line names the target and adds "Until then the older astro-id.json is read."; a save marks the folders it wrote (`savedTo`). GUI: the line before and after the first save.

### B-P26 The Folder notes box is too narrow
1. Triage: 159 px at 1480 and at 390; the placeholder was cut ("where, when, what (saved").
2. Narrow: Delta: `input.grow` inside a `label.grow` that is not a flex box: the input kept its own width.
3. Document: here.
4. Hypotheses: One cause (by reading the CSS).
5. Test: panel-local "B-P26 / B-P27" (markup and rule); GUI width at both sizes.
6. Review: No other row uses a label around a grow input.
7. Verify: `label.notesline` is a flex row taking the full width.

### B-P27 Step 1 heading wraps at 390 px and repeats "(optional ...)"
1. Triage: At 390 px "Folder info" broke over two lines; the status said "no GPS in these 9 photos (optional: only for the Moon and planets)" beside the same words in the heading.
2. Narrow: Delta: 1480 one line, 390 two; `loc.no_gps` and `loc.needed` carried "optional" since 0.13.0.
3. Document: here.
4. Hypotheses: H1 the title spans may wrap (yes); H2 the badge strings repeat the heading (yes).
5. Test: panel-local badge texts and the markup test.
6. Review: Every step summary gets the no-wrap rule; their status keeps its ellipsis.
7. Verify: Under 561 px the heading says "(optional)" (`step1.optional_short`); the badge strings no longer say optional.

### B-P28 The mixed-folder warning repeats in the Time tab of a photo with its own time
1. Triage: The Time tab of a photo whose time was set for it still said "This folder holds photos from 6 cameras ... one clock offset can't fit them all".
2. Narrow: Delta: by reading, `timeLines0` added the line whatever the time rule.
3. Document: here.
4. Hypotheses: One cause.
5. Test: panel "B-P28" (each own-time rule, a photo offset, set but not solved again, not solved).
6. Review: A photo following the folder offset keeps the line; step 1's own warning is unchanged.
7. Verify: Left out for `p.info.time`, rules photo_file, folder_photo, xmp, hint, a photo offset, or a Facet-corrected time.

### B-P29 The tab-busy message shows twice
1. Triage: A load from a second tab showed the refusal in `#loadinfo` and again in the load's own line.
2. Narrow: Delta: `api()` writes `#loadinfo` for a tab refusal and rethrows; each caller writes `e.message` to its own line.
3. Document: here.
4. Hypotheses: One cause (reproduced with two tabs on port 5021).
5. Test: panel-local "B-P29" (the page's `api()` and `localLoad`).
6. Review: The reload paths (`loadScope`, `manualLoad`) wrote the same element and would replace the full text with the short one: guarded.
7. Verify: The full text once under Loaded; a load's own line stays empty; other lines say "Not done here: astro-id is in use in another tab (see the top of the page)."

### B-P30 A burst of thumbnail 404s on a fast folder switch
1. Triage: Switching folders while the list was still fetching thumbnails logged a run of 404s.
2. Narrow: Delta: by reading: the queue kept the old set's requests, and the server answers 404 for a photo it no longer holds.
3. Document: here.
4. Hypotheses: H1 the queue is never emptied (yes); H2 requests in flight are not cancelled (yes).
5. Test: panel "B-P30" (queue emptied, a cancelled answer draws nothing, a detached image is skipped); bridge "makeApi.blob (B-P30)".
6. Review: A cancelled fetch must not count toward "astro-id is not answering" (`send` counted every rejection): it no longer does. Reviewer (attempt 1): a load that ends without new rows (File Explorer cancelled, a refusal, an error) left the old rows without thumbnails: they are asked again (`resumeThumbs`); a failed or stale standalone load already redraws its rows.
7. Verify: Every load start (`loadBegin`, the File Explorer pick, `loadScope`, `manualLoad`) cancels the batch (`stopThumbs`).

### B-P31 From the 0.13.0 recheck: four Folder info and viewer items
1. Triage: (a) Plate solve folded shut when a site save ended; (b) Solve was disabled during the save with no reason given; (c) after Set or Clear the Time tab kept the last solve's rows with no word that they are old; (d) the zone-guess Auto text inside step 1 said "Set the location (step 1)".
2. Narrow: (a) Delta: s3 open before the save, closed after: `locApply` called `openOnly(1)`; (b) `$("solve").disabled = true`, no title or line; (c) by reading `drawPhotoTabs`; (d) `auto.zone_guess`.
3. Document: here.
4. Hypotheses: One cause each, as above.
5. Test: panel "B-P31" (two tests).
6. Review: The viewer's Sky check reused the Auto row's text, which would now say "the site above" in the viewer: a zone-guess fit is no suggestion, so it is no longer shown there.
7. Verify: (a) the steps open before stay open (`openSteps`); (b) `holdSolve`: tooltip and line "Saving folder info..."; (c) "Until Solve again: the rows above are from the last solve; they change after Solve again" until the photo's next saved solve; (d) "Set the site above or the camera clock zone".
