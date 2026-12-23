Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: one capture model (zone, owner, output block, privacy)

Status: built 2026-12-21 (0.13.2) in worktree `astro-id-capture`, branch `capture-model`, from 373d5d9 (0.13.1). Not pushed.

Brief (coordinator, owner said "go" 2026-12-21): a fix round from two design reviews of the annotation approach
(Gemini, `annot-review/gemini/agy-out.json`; Fable, findings by file:line). Six items:

1. One zone per photo, resolved first, used for every naive time (photo file, `[photos]`, Facet hint, XMP, EXIF).
   Order: per-photo zone > EXIF OffsetTimeOriginal/OffsetTime > folder `timezone` > zone from the site > system.
   `zone_rule` reports what was really used. Warn on a nonexistent (DST gap) or ambiguous (fold) local time. A
   camera left on home zone or UTC is a zone fact: the folder and photo boxes say "camera clock zone", apart from
   the clock offset.
2. One owner per mode: standalone, the TOML owns time and site. Facet mode, Facet owns them: "Set for this photo"
   writes to Facet through one adapter (feature-detected; contract from the Facet session, names not final), else
   it writes `[photos]` as before and the viewer shows the conflict line "yours / Facet's, using yours". `[photos]`
   entries get `camera_time` so a stale entry can be seen.
3. Output: a `capture` block beside `quality` in the annotation payload and the CLI frame result:
   `time_utc, utc_offset_min, zone, time_rule, zone_rule, camera_time, correction_s, tolerance_min, confirmed,
   site_rule`, and `site` only when the user opts in (default off).
4. A date-only XMP `photoshop:DateCreated` never becomes a time (coordinator update, Facet v0.6.12 writes it as a full
   date and time: kept as a lower fallback after `exif:DateTimeOriginal`, only in a Facet-written sidecar and only with
   a time of day that is not midnight). Reverses the approved wording: owner's yes pending.
5. Copy solver notes never carries coordinates: the site step keeps the rule ("site: folder").
6. `facet:DateState=set` is trusted only while `exif:DateTimeOriginal - facet:CameraDateTimeOriginal` equals the
   stated correction; else it is a plain XMP time. No online elevation lookup for `--site` (elevation optional,
   default 0). The old spellings `time_offset` / `facet:TimeOffset` are dropped (Facet's branch is unreleased and
   renamed them with no alias); `facet:TimeCorrection` stays.

## Code read (step 2)
- `config.resolve` (zone block, `parse_time_flag` with `tz_name` None when no folder zone or site, so a hint or a
  `[photos]` time on a photo with an EXIF offset was read in this PC's zone), `site_with_elevation` (USGS lookup).
- `timeutil.true_time` (EXIF offset only on the EXIF path; `replace(tzinfo=ZoneInfo)` with no gap/fold check).
- `photoinfo.read_xmp` (`photoshop:DateCreated` fallback; `date_set` with no consistency check; `facet:TimeOffset`).
- `steps.site_step` (lat, lon in text and data), `steps.debug_info` (step data copied whole), panel `debugInfo`.
- `facet/sync.annotation_payload` (adds `quality`, `calibration`), `TIME_TEXT_KEYS` (`time_offset`).
- `facet/serve.photo_info` (writes `[photos]` in add-on mode), `photo_row`, `_time_fix`; panel `drawPhotoSet`,
  `timeLines`, `locLines`.
- Facet (read only): `api/routers/capture_dates.py` (preview + apply with `photo_paths`, `offset_seconds`),
  `api/routers/map.py` `PUT /api/photo/gps` (`path`, `gps_latitude`, `gps_longitude`); PLUGIN_BOUNDARY v0.6.11 has
  no add-on slot for either yet (the Facet session is adding one).
- Doc disagreement found: CONTRACT "zone" row (folder zone outranks EXIF OffsetTime); fixed in step 5.

## Subtasks (owner: Claude unless named)
1. `timeutil.py`: `localize`, `dst_note`, `get_tz` accepts `+hh:mm`; `config.py`: zone first, one `_local` for every
   naive time, `zone_rule` values `flag, photo_file, folder_photo, time, exif, folder, xmp, site, None`, DST
   warnings (`FrameConfig.zone_note`), no elevation lookup; `pipeline.py`, `session.py`, `steps.py`: use them.
2. `facet/capture_write.py` (new): `CaptureWriter` adapter (HTTP: capture_date preview/apply, `PUT /api/photo/gps`;
   MCP: tool names in one constant, feature-detected); `serve.photo_info` uses it in Facet mode, else `[photos]`
   with `camera_time`; viewer conflict line (`timeLines`, `locLines`).
3. `capture.py` (engine, new): `capture_block(fr, fc, exif, include_site)`; frame result `capture`;
   `sync.annotation_payload` adds it; setting `share_site` (folder `[settings]`, default off).
4-6. `photoinfo.py`, `steps.py`, panel `debugInfo`, `sync.TIME_TEXT_KEYS`, `config.parse_site` / `resolve`.
7. Tests for each; docs (CONTRACT, ANNOTATIONS, GUIDE, REFERENCE, DETAILS rows, ISSUES); version 0.13.2.
8. Review: dev-notes-reviewer on the whole change; GUI by gui-tester on port 5019 with a D: copy.

Facet contract (coordinator, 2026-12-21, Facet `feat/time-correction` 0597ef4ff, PLUGIN_BOUNDARY v0.6.12, Facet review
pending): permission `capture.write`, MCP only: `set_capture_time(path, time | correction_seconds)` (wall time, no zone)
and `set_photo_gps(path, latitude, longitude, overwrite=false)` (`skipped_reason` has_position / same_position); no reset
tool. Update c530f95d6: at most 366 days per `set_capture_time` call (`shift_too_large`; astro-id steps a larger
change, tested with a 7-year shift) and `not_found` for a gone or unwritable photo. Coded in `facet/capture_write.py`; the manifest asks for `capture.write` only with `facet install --capture-write`
(an older Facet refuses an unknown permission). The `capture` block passes Facet's v1 validator (extra top-level field)
but Facet does not show it (its "Proposal A").

Review: dev-notes-reviewer attempt 1 changes needed (stale tests, the site position still in the calibration sent to
Facet), attempt 2 pass; attempt 3 changes needed (DateCreated midnight guard; an aware set time must reach Facet as
the camera clock's wall time), both fixed.
- dev-notes-reviewer, pass, 2026-12-21, attempt 4, the zone/capture model, the Facet v0.6.12 adapter and both attempt-3
  findings are fixed (139 py passing); owner's yes on reading photoshop:DateCreated is still to be obtained.
- dev-notes-reviewer, pass, 2026-12-21, attempt 5, 366-day stepped Facet write, `merge_config` no longer writes the
  site's zone as the folder zone, contract stub updated (179 targeted tests passing); owner's yes on
  `photoshop:DateCreated` pending.

Not changed: the time precedence itself (photo file > `[photos]` > hint > XMP > EXIF); other languages (English
only, `docs/i18n-pending.md`); the Facet repo.
