# Strings waiting for translation

Owner (2026-12-16): "don't worry about languages till we release, save that as a note, so we can do it once and ensure high quality."
Between releases, new or changed panel strings go into `astro_id/facet/static/i18n/en.json` only; the other eight bundles (fr, de, it, es, pt, zh, ja, ko) show English for them (`t()` falls back). At release, translate every key below in one pass with a quality review, then empty this list.

`tests/js/i18n.test.js` reads this file: a key missing from a non-English bundle passes only when it is listed here as `new`. Any other mismatch (an extra key, a different placeholder, a plural shape) still fails. A `changed` key is in every bundle with its old translation, which is now out of date.

One key per line: `` - `key`: new|changed, why ``.

## 0.12.5 step 2 time table (plan 2026-12-16-time-table)
- `step2.intro`: new, one-sentence help above the time table
- `step2.row_camera`: new, table row "Camera says"
- `step2.row_yours`: new, table row "Your correction"
- `step2.row_auto`: new, table row "Sky fine-tune (Auto)"
- `step2.row_used`: new, table row "Used"
- `step2.mode_real`: new, switch choice "Real time"
- `step2.real_tip`: new, tooltip of the real-time box
- `step2.cam_link`: new, link to the camera-clock method
- `step2.no_exif`: new, camera row when the photo has no time
- `step2.as_offset`: new, read-only offset beside the real time
- `step2.as_real`: new, read-only real time beside the offset
- `step2.ref`: new, names the reference photo
- `step2.ref_none`: new, no photo has a camera time
- `auto.none_yet`: new, Auto row before a time-pinning solve
- `auto.use_short`: new, the Auto row's Use button
- `auto.the_moon`: new, body name in the Auto row
- `auto.and`: new, joins body names in the Auto row
- `help.f.setup.8`: changed, describes the table and keeps the offset example
- `help.l.setup.6`: changed, describes the table, Real time / Offset and the camera-clock link

## 0.12.7 grade labels and count cut (plan 2026-12-17-grade-labels)
Removed from all nine bundles: `col.grade`, `col.stars_tip`, `col.constellations_tip`, `col.planets_tip`, `col.deep_sky_tip`, `col.names_tip`, `viewer.grade`, `log.photo`.
- `col.cull_grade`: new, Culling table header "Cull grade"
- `col.cull_grade_tip`: new, tooltip of the Cull grade header
- `col.stars_at`: new, step 3 Stars header tooltip with the step 4 cut {n}
- `col.constellations_at`: new, step 3 Constellations header tooltip with {n}
- `col.planets_at`: new, step 3 Moon & planets header tooltip with {n}
- `col.deep_sky_at`: new, step 3 Deep sky header tooltip with {n}
- `col.names_at`: new, step 3 Names header tooltip (phones) with {n}
- `rows.cut_note`: new, note above the step 3 table naming the cut
- `debug.solve_check`: new, Debug notes row "Solve check" (was "Grade")
- `log.objects`: new, Log line without the grade
- `help.f.terms.17`: changed, "Grade" became "Cull grade"
- `help.f.terms.18`: changed, explains the cull grade (photo quality), not the solve
- `help.l.terms.7`: changed, "Grade" became "Cull grade"
- `help.l.terms.8`: changed, explains the cull grade
- `export.legend`: changed, the info box no longer carries the solve grade
## 0.12.8 tiered debug notes (plan 2026-12-17-debug-tiers)
- `debug.what_happened`: new, heading of tier 1 in Debug notes
- `debug.next`: new, label before the next step
- `debug.steps_fold`: new, fold title of tier 2
- `debug.fine`: new, fold title of tier 3
- `debug.level_ok`: new, step level badge
- `debug.level_note`: new, step level badge
- `debug.level_problem`: new, step level badge
## 0.12.9 counts slider in standalone
- `rows.cut_aria`: new, label of the counts slider
## 0.12.11 label priority without buttons
- `prio.hint`: changed, shorter; 0.12.15 exactly "Drag to reorder" (the list carries the group ticks)
- `prio.drag`: changed, mentions the arrow keys
## 0.12.15 viewer panel (plan 2026-12-18-viewer-panel)
Removed from all nine bundles: `sky.groups` (the Groups box is now the Label priority list); `auto.fine`, `auto.matches`, `auto.applied` (the step 2 Auto row says each case in its own words); `info.check` and `info.trust_*` were never released (now Plate accuracy).
- `viewer.debug`: changed, "Debug notes" became "Solver notes"
- `viewer.debug_tip`: changed, says the notes are in the side panel
- `viewer.copy_debug`: changed, "Copy debug info" became "Copy solver notes"
- `viewer.failed`: changed, names Solver notes
- `viewer.nothing_named`: changed, names Solver notes
- `viewer.hide_panel`: new, viewer header button (0.12.17: "Minimize panel")
- `viewer.show_panel`: new, viewer header button (0.12.17: "Expand panel")
- `viewer.key_panel`: new, key hint for P
- `viewer.key_info`: new, key hint for I
- `viewer.info_on`: new, side-panel tick "Info on photo"
- `info.time`: new, the info box's time line
- `info.src_exif`: new, time source words in the info box
- `info.src_config`: new, time source words in the info box
- `info.src_facet`: new, time source words in the info box
- `info.src_sky`: new, time source words in the info box
- `info.src_clock`: new, time source words in the info box
- `info.no_site`: new, info box location line
- `info.plate`: new, info box plate line
- `viewer.resolve`: new, "Solve again" (one photo)
- `viewer.resolve_tip`: new, tooltip of Solve again
- `viewer.resolving`: new, busy line of Solve again
- `viewer.resolved`: new, result line of Solve again (#20: no count, no longer a plural)
- `viewer.resolve_failed`: new, result line of Solve again
- `viewer.resolve_not_saved`: new, result line of Solve again
- `viewer.resolve_lost`: new, result line of Solve again
- `info.plate_acc`: new, "Plate accuracy" (side panel top line and info box)
- `info.plate_line`: new, info box Plate accuracy line
- `info.acc_good`: new, Plate accuracy word
- `info.acc_weak`: new, Plate accuracy word
- `info.acc_doubtful`: new, Plate accuracy word
- `info.acc_detail`: new, Plate accuracy with stars and fit
- `viewer.show_conf`: new, viewer slider "Show names with confidence ≥"
- `viewer.conf_tip`: new, tooltip: confidence = how visible the object is
- `auto.tol_min`: new, "±{n} min"
- `auto.tol_h`: new, "±{n} h"
- `auto.where_one`: new, body on one named photo
- `auto.where_n`: new (plural), body on n photos
- `auto.loose`: new, Auto row: too loose to refine
- `auto.loose_off`: new, Auto row: too loose, with the clock shift
- `auto.agrees`: new, Auto row: the sky agrees
- `auto.refine`: new, Auto row with a Use button
- `auto.set_offset`: new, after Use: the offset set
- `auto.set_tol`: new, after Use: the tolerance tightened
- `auto.solve_again`: new, after Use: solve again to use it

## 0.12.17 viewer tabs (plan 2026-12-18-viewer-tabs)
- `viewer.min_tip`: new, the panel's chevron and P, expanded
- `viewer.expand_tip`: new, the chevron and P, minimized
- `vtab.list`: new, the tab bar's accessible name
- `vtab.labels`: new, side panel tab name
- `vtab.labels_s`: new, short tab letters on the minimized strip
- `vtab.location`: new, side panel tab name
- `vtab.location_s`: new, short tab letters on the minimized strip
- `vtab.time`: new, side panel tab name
- `vtab.time_s`: new, short tab letters on the minimized strip
- `vtab.plate`: new, side panel tab name
- `vtab.plate_s`: new, short tab letters on the minimized strip
- `vtab.export`: new, side panel tab name
- `vtab.export_s`: new, short tab letters on the minimized strip
- `vtab.notes`: new, side panel tab name
- `vtab.notes_s`: new, short tab letters on the minimized strip
- `vtab.not_solved`: new, empty line in the Location, Time and Plate tabs before a solve
- `vloc.site`: new, side panel tab: location
- `vloc.elev`: new, side panel tab: location
- `vloc.elev_m`: new, side panel tab: location
- `vloc.source`: new, side panel tab: location
- `vloc.src_gps`: new, side panel tab: location
- `vloc.src_folder`: new, side panel tab: location
- `vloc.src_none`: new, side panel tab: location
- `vloc.change`: new, side panel tab: location
- `vtime.no_camera`: new, side panel tab: time
- `vtime.yours`: new, side panel tab: time
- `vtime.used`: new, side panel tab: time
- `vtime.no_offset`: new, side panel tab: time
- `vtime.not_used`: new, side panel tab: time
- `vtime.sky`: new, side panel tab: time
- `vtime.sky_agrees`: new, side panel tab: time
- `vtime.sky_suggests`: new, side panel tab: time
- `vtime.sky_dated`: new, side panel tab: time
- `vtime.sky_none`: new, side panel tab: time
- `vtime.sky_folder`: new, side panel tab: time
- `vtime.change`: new, side panel tab: time
- `vplate.stars`: new, side panel tab: plate
- `vplate.fit`: new, side panel tab: plate
- `vplate.centre`: new, side panel tab: plate
- `vplate.field`: new, side panel tab: plate
- `vplate.scale`: new, side panel tab: plate
- `vplate.scale_v`: new, side panel tab: plate
- `vex.button`: new, side panel tab: export
- `vex.note`: new, side panel tab: export
- `vex.more`: new, side panel tab: export link "More in step {n}" (0.12.19: the number the Export step shows)
- `vex.none`: new, side panel tab: export
- `vnotes.none`: new, side panel tab: notes

## 0.12.19 photo GPS and per-camera clock (plan 2026-12-18-site-time)

- `loc.own_used`: new, step 1 badge: some photos use their own GPS
- `loc.own_n`: new, step 1 badge suffix: how many use their own GPS (0.15.2, B-P36: a plural on {n}, "(1 has its own GPS)")
- `gps.photo`: new, step 1 list: the position is the photo's own GPS
- `vloc.photo_gps`: new, Location tab row "Photo GPS"
- `vloc.gps_unused`: new, Location tab: the photo's GPS was not used by this solve
- `info.gps_unused`: new, info box: the photo's GPS was not used by this solve
- `vtime.camera`: new, Time tab row "Camera"
- `vtime.zone`: new, Time tab row "Time zone"
- `vtime.folder`: new, Time tab row "Folder" (the mixed-folder warning)
- `vtime.not_applied_other`: new, Time tab: the folder offset is for another camera
- `vtime.not_applied_unknown`: new, Time tab: the photo names no camera
- `vtime.for_camera`: new, Time tab: the camera the applied offset is for
- `auto.zone_guess`: new, step 2 Auto: a fit from a photo in this PC's guessed zone (no Use); 0.15.2 says "the site above" (B-P31)
- `auto.for_camera`: new, step 2 Auto: the camera the fit came from
- `auto.set_camera`: new, step 2 Auto Use: the camera it set
- `step2.for_camera`: new, step 2 "For camera" choice
- `step2.all_cameras`: new, step 2 "All cameras" choice
- `mix.cameras`: new, warning: a folder with photos from more than one camera
- `mix.nights`: new, warning: a folder with photos from more than one night
- `mix.nights_n`: new, plural "{n} night(s)" inside the two warnings

## 0.13.0 folder info and per-photo notes (plan 2026-12-20-photo-notes)
Removed from all nine bundles: `local.setup_note` (replaced by `finfo.saved_in` / `finfo.not_saved`) and `time.not_set` (time is optional: `time.optional`).
- `help.f.flow.2`: changed, 1. Folder info is optional
- `help.f.flow.3` to `help.f.flow.7`: changed, step numbers (Time is inside 1. Folder info)
- `auto.below_hint_n`, `auto.below_hint_one`, `results.auto_tip`: changed, "2. Time" is now "1. Folder info (Time)"
- `export.burns`: changed, "4. Sky labels"
- `help.f.setup.14`: changed, the setup file is astro-id.toml
- `help.l.setup.2`: changed, the location is optional and saved in astro-id.toml
- `finfo.bodies`: new, 0.13.0 folder info and per-photo time, site and notes
- `finfo.intro`: new, 0.13.0 folder info and per-photo time, site and notes
- `finfo.not_saved`: new, 0.13.0 folder info and per-photo time, site and notes
- `finfo.notes`: new, 0.13.0 folder info and per-photo time, site and notes
- `finfo.notes_ph`: new, 0.13.0 folder info and per-photo time, site and notes
- `finfo.open`: new, 0.13.0 folder info and per-photo time, site and notes
- `finfo.problem`: new, 0.13.0 folder info and per-photo time, site and notes
- `finfo.saved_in`: new, 0.13.0 folder info and per-photo time, site and notes
- `finfo.site`: new, 0.13.0 folder info and per-photo time, site and notes
- `gps.note`: new, 0.13.0 folder info and per-photo time, site and notes
- `gps.xmp`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.clear`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.in_folder_file`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.in_photo_file`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.notes`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.notes_ph`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.offset_v`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.over_facet_site`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.over_facet_time`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.problem_row`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.saved`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.saving`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.set`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.set_row`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.site_bad`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.site_ph`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.site_title`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.time_first`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.time_hint`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.time_title`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.xmp_notes`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.xmp_row`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.zone`: new, 0.13.0 folder info and per-photo time, site and notes
- `pinfo.zone_ph`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.s_exif_gps`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.s_flag`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.s_folder`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.s_folder_photo`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.s_hint`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.s_photo_file`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.s_xmp`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.t_clock`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.t_exif`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.t_flag`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.t_folder_photo`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.t_hint`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.t_offset`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.t_offset_cam`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.t_photo_file`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.t_photo_offset`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.t_sky`: new, 0.13.0 folder info and per-photo time, site and notes
- `rule.t_xmp`: new, 0.13.0 folder info and per-photo time, site and notes
- `step1.optional`: new, 0.13.0 folder info and per-photo time, site and notes
- `time.optional`: new, 0.13.0 folder info and per-photo time, site and notes
- `vtime.rule`: new, 0.13.0 folder info and per-photo time, site and notes
- `cull.apply_tip_facet`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `cull.apply_tip_local`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.f.export.1`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.f.safe.2`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.f.sliders.2`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.f.sliders.3`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.l.flow.2`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.l.flow.3`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.l.flow.4`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.l.flow.5`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.l.folders.2`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.l.folders.7`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.l.safe.2`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `help.l.setup.8`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `opened.set_loc`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `results.solve_first`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `save.after_local`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `setup.before_local`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `setup.new_album`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `setup.new_folder`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `step1.title`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional
- `viewer.no_labels`: changed, steps renumbered (1 Folder info, 2 Plate solve, ...) or time and place now optional; #35 "Not solved yet, so no sky labels: Solve this photo, or plate solve the folder"
- `loc.no_gps`: changed, time and place are optional (0.13.0); 0.15.2 drops the "(optional ...)" the heading already says (B-P27)
- `loc.needed`: changed, time and place are optional (0.13.0); 0.15.2 drops "optional:" (B-P27)
- `setup.new_local`: changed, time and place are optional (0.13.0)

## 0.13.1 Facet camera time (plan 2026-12-21-facet-camera-time)
- `vtime.facet_fixed`: new, Time tab row "Corrected in Facet"
- `vtime.facet_fixed_v`: new, the corrected time and its correction
- `pinfo.xmp_camera`: new, a Facet XMP sidecar's camera time beside the corrected one

## 0.13.2 capture model (plan 2026-12-21-capture-model)
- `step2.tz`: changed, "Timezone" is now "Camera clock zone"
- `step2.tz_tip`: new, tooltip of the camera clock zone box
- `pinfo.conflict`: new, Time and Location row "Yours / Facet's"
- `pinfo.conflict_v`: new, the two values and which one is used
- `pinfo.saved_facet`: new, "Set for this photo" saved in Facet
- `pinfo.facet_refused`: new, Facet refused; saved in astro-id's file instead
- `vtime.dst`: new, Time tab row "Clock change"
- `vtime.dst_gap`: new, a time in the hour the clocks skip
- `vtime.dst_fold`: new, a time in the hour the clocks repeat
- `vloc.not_shared`: new, Location tab when the position was not sent with the labels
- `pinfo.facet_kept_gps`: new, Facet kept the photo's own GPS (set_photo_gps skipped_reason has_position)

## 0.13.3 viewer Clear (gui-tester recheck of 0.13.2)
- `pinfo.cleared`: new, Clear in the Time or Location tab: the photo uses the folder's settings again

## 0.15.0
- `info.src_edit`: new, the info on the photo when its time is only the file's last change
- `rule.t_edit`: new, a photo with only the time its file was last changed (0.15.0)

## 0.15.1 Folder info site fixes (plan 2026-12-22-site-fixes)
- `finfo.share_site`: new, Folder info checkbox: send the site's coordinates with the labels (B-P23)
- `finfo.share_site_tip`: new, its one-line privacy tooltip (B-P23)

## 0.15.2 panel polish (plan 2026-12-22-panel-polish)
- `step1.optional_short`: new, "(optional)" in the step 1 heading on a narrow window (B-P27)
- `finfo.read_until`: new, the older setup file read until the first save (B-P25)
- `tab.not_here`: new, short line where a step was refused because another tab holds astro-id (B-P29)
- `solve.wait_save`: new, why Plate solve waits while the folder's site is saved (B-P31)
- `pinfo.ahead_row`: new, viewer Time / Location row name after Set or Clear (B-P31)
- `pinfo.ahead`: new, the rows are from the last solve until Solve again (B-P31)
- `loc.site_most`: new, step 1 badge: the site and how many photos use it, when some have their own GPS (B-P36)

## Viewer and step 1 behaviour (issues #20 #21 #22 #23)
- `loc.site_unused`: new (plural), step 1 badge when every photo has its own GPS and a site is saved (#22)
- `step1.remove_folder_site`: new, button "Remove site" (#21)
- `step1.remove_folder_site_tip`: new, its tooltip (#21)
- `step1.site_removed`: new, line after the site was removed (#21)
- `step1.no_site_saved`: new, line when the folder had no site to remove (#21)
- `vtime.overruled_row`: new, viewer Time tab row name "Your set time" (#23)
- `vtime.overruled`: new, the set time was not used and the time the planets give (#23)

## fix-ui-cosmetic (#18, #19, #24)
- `step1.loc_placeholder`: changed, shorter so it fits the box at 390 px (#24)
- `photos.raw_only`: new, "Solve from" note in a folder of RAW files only (#19)
- `solve.waiting_server`: new, step 3 line while astro-id does not answer during a solve (#18 R2-12)
- `solve.down_badge`: new, step 3 status while astro-id does not answer (#18 R2-12)
- `solve.waiting`: new, the Plate solve button while astro-id does not answer (#18 R2-12)
- `solve.not_started`: new, Plate solve pressed while astro-id is down (#18 R2-12)
- `undo.removing_n`: new, Undo progress count (#18 R2-17)
- `undo.stopped_at`: new, Undo stopped part way by an error (#18 R2-17)
## fix-ui-27-30 (#27 to #30)
- `viewer.names_at`: changed, "N names shown at confidence ≥ S" (was "N names at S+"), #27
- `viewer.table_cut`: new, viewer header "the photo list counts at ≥ C" when the two cuts differ, #27
- `viewer.info_chip`: new, the folded info box chip on the photo, #29
- `viewer.info_fold`: new, tooltip of the info box fold button, #29
- `viewer.info_unfold`: new, tooltip of the folded info chip, #29
- `bridge.stale_local`: changed, astro-id down: "this page picks it up by itself" (no refresh), #30
- `bridge.stale_locked_local`: new, the old "then refresh this page" words, only for a page markStale locked, #30
## fix-viewer-labels (#35; `viewer.no_labels` changed again, listed above)
- `viewer.solve_one`: new, the viewer button "Solve this photo" on a photo never solved, #35
- `viewer.solve_one_tip`: new, its tooltip, #35
- `viewer.solving_one`: new, "Solving this photo…" while a first solve runs, #35
- `viewer.solved_one`: new, "Solved and saved." after a first solve, #35
## 0.17.4 viewer zoom (#38)
- `viewer.zoom_in`: new, tooltip of the zoom-in button, #38
- `viewer.zoom_out`: new, tooltip of the zoom-out button, #38
- `viewer.zoom_fit`: new, the Fit button on the photo, #38
- `viewer.zoom_fit_tip`: new, tooltip of the Fit button, #38
- `viewer.key_zoom`: new, key hint for + - 0, #38
