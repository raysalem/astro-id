Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: folder info and per-photo notes (time, site) in one readable file

Status: built 2026-12-20 (0.13.0), plan reviewed by Fable before code; whole-change review below. Branch `photo-notes` (worktree `astro-id-notes`, from 0.12.19 9b13f76). Planner and executor: Claude (Opus, owner-briefed subagent). Never pushed or merged without the owner.

Owner's words (2026-12-20):
- After 0.12.19: "this does not work, how to change time per file or folder! concept missing".
- Agreed basis: time and site do not help plate solving or naming stars, constellations or deep-sky objects; they are needed only to name the Sun, Moon and planets. The user is never asked for time or site up front; Solve needs nothing filled in.
- "let the user provide annotation for folder info (site/time), could also be from facet too": "1 used facet to organize then save annotation; 2. i enter them manually time+offset/site".
- "lets do this the notes and about per photo or folder time. can be saved toml, yaml or xml or md".
- Later the same day: "let astro id support both one file per image and one file per folder! can be auto read. if per folder then all info is common per folder, otherwise per image."

## Big picture
1. Project: the folder setup file (`config.py`: find, load, write), the engine's per-photo time and site (`config.resolve`, `pipeline._frame_time`, `steps.time_steps` / `site_step`), the session hints (`session._hint`, `plan_jobs`), the local source rows (`sources.local._row`), the panel server (`facet/serve.py`: folder_config, photo rows, a new per-photo write), the CLI (`astro-id solve` reads the same file), the page (`static/index.html`: steps 1 and 2, viewer Location / Time / info box).
2. Task: (A) one human-editable `astro-id.toml` per folder with `[folder]` info, `[settings]` and `[photos."name"]`; (B) per-photo time / site / notes, from that file or from an XMP sidecar (darktable, Lightroom); (C) one precedence rule, shown per photo; (D) steps 1 and 2 become one optional, closed box; the viewer sets per-photo time, site and notes.
3. Nearby: `astro-id-integrate` (port 5011) is the owner's preview, not touched. Facet mode keeps Facet's per-photo date (when corrected) and GPS from Facet's database.
4. Risk: every reader and writer of `astro-id.json` (session, local source, serve, `astro-id site`, the CLI) moves to one load/write pair; a folder with only `astro-id.json` keeps working (read), and the first save migrates it.

## Decision taken for the owner
Chose TOML (`astro-id.toml`) because it is readable, takes comments, and Python's stdlib `tomllib` reads it; it is written by a small writer of our own for this fixed schema (no new dependency). YAML needs a dependency and has the "Norway problem"; XML is not hand-editable; Markdown has no schema.

```toml
# astro-id folder info. Optional: only used to name the Sun, Moon and planets.
[folder]
notes = "Desert trip, new moon"
site = { lat = 32.6, lon = -116.3, elev_m = 1100 }   # optional
timezone = "America/Los_Angeles"                        # optional
clock_offset = "+3m"          # optional: camera clock error ("" = it was right)
clock_camera = "NIKON D5500"  # optional, as in 0.12.19
[settings]
time_tolerance_min = 15
solve_mode = "full"
# ... every other existing key (solve_source, sky_labels, min_confidence, labeled_copies, export, skip, cull, tag_policy, clock_warning)
[photos."IMG_0102.JPG"]
notes = "Jupiter and moons, 300mm"
time = "2026-08-14T23:30:01-07:00"   # real time of this photo, overrides the folder
site = { lat = 32.6, lon = -116.3 }
```

Per-photo file `<photo file name>.astro-id.toml` beside the photo (owner's later direction), auto-read, winning over
the folder file for that photo; keys `notes`, `time`, `clock_offset` (never with `time`), `timezone`, `site`, and
`camera_time` (the EXIF time copied in when the file is written, so the camera's own time sits next to the corrected
one; never read back). Not the results sidecar `<photo>.astro-id.json`: never listed as a photo, never touched by
sidecar writes, cleanup or Solve again.

- In memory the file stays the flat dict every caller already reads (`site`, `timezone`, `clock_offset`, ... at top level), plus `notes` and `photos`. Only `config.load_config` / `config.write_config` know the sections, so no caller changes shape.
- Writer: header comment (fixed, explains the file and the precedence), the `[folder]` keys with their one-line comments, `[settings]`, then one `[photos."name"]` table per photo. Values: strings (TOML basic strings), numbers, booleans, arrays, inline tables; `None` drops the key. Comments the user adds elsewhere are not kept (said in the header).
- Migration: `find_config` looks for `astro-id.toml`, then `astro-id.json` (both in the add-on's data-home entry first, then beside the photos, as today). Writing always writes `astro-id.toml` next to where the JSON was, then renames a JSON in that same folder to `astro-id.json.bak`. In add-on mode the file beside the photos is never written or renamed (only the data-home entry).
- ~~Folder `time`~~ dropped after Fable's review: the page's "Real time" box computes and saves `clock_offset` as before; a real time is per photo (`[photos]` or the photo's file).

### Per-photo sources
- `[photos."name"]` in the folder file: `notes`, `time` (ISO; with an offset used as is, naive read in the folder zone / the photo's site zone), `site` (`lat`, `lon`, optional `elev_m`). Keys match the file name case-insensitively.
- XMP sidecar beside the photo (`name.xmp` or `name.jpg.xmp`; darktable and Lightroom write them), read only, never written: `exif:DateTimeOriginal` (with its offset if any), `exif:GPSLatitude` / `exif:GPSLongitude` (XMP's "47,37.296N" form and decimals), `exif:GPSAltitude`, `dc:description` (notes; it is also where Facet writes its caption). Parsed with the stdlib XML parser, no network, entities refused (defusedxml-style guard: no DOCTYPE).
- **Facet does not write a capture date or GPS into its XMP** (coordinator 2026-12-20: Facet's `xmp_export.py` writes rating, favorite/reject, tags, caption, category, people and face regions only). So XMP is not "the Facet path" for time and site; in Facet mode Facet's date and GPS come from its database (`sync.facet_hints`, as today). **Facet proposal (separate, not this branch):** Facet's XMP export writes `exif:DateTimeOriginal` (with offset) and the GPS position, so standalone astro-id picks them up from the sidecar.
- XMP time counts as a real time only when it is at least 2 s from the photo's EXIF wall time, or the photo has no EXIF time (most XMP files copy the camera time unchanged; trusting those would silently skip the folder's clock offset). A copy that adds a zone gives only the zone (ranked below EXIF OffsetTime and the folder `timezone`). `name.jpg.xmp` before `name.xmp`; attribute and element forms; DOCTYPE refused; 2 MB cap.

### One precedence rule
TIME = photo file > `[photos]` time > hint (Facet's corrected date) > XMP time > EXIF time + clock offset (the photo's own `clock_offset` > the folder's, if the camera matches `clock_camera`) > EXIF time > dated from the planets > PC clock.
SITE = photo file > `[photos]` site > hint (Facet's GPS) > XMP GPS > photo EXIF GPS > folder site > none.
Flags (`--time`, `--site`) still win in the CLI. Session hints travel as hidden `--hint-time` / `--hint-site` flags with their own rank (Fable), so a per-photo file beats Facet's date.

The engine does it once (`config.resolve(folder, ..., photo=path, exif=exif)`) and records the rule on the frame: `time_rule` (`flag`, `photo_file`, `folder_photo`, `hint`, `xmp`, `exif_offset`, `exif`, `sky`, `clock`) and `site_rule` (`flag`, `photo_file`, `folder_photo`, `hint`, `xmp`, `exif_gps`, `folder`, `none`), in the time and site steps' data. `time_source` keeps its meanings (`facet` = a set time, so a `[photos]` or XMP time is trusted like Facet's).

Standalone stops sending the photo's own GPS and the folder site as session hints: the engine reads EXIF GPS, XMP and the folder file itself (so the order above holds and the CLI gets the same result). `local._row` computes the same position for the list and the Location tab (`gps_source`: `note`, `xmp`, `photo`, `folder-config`).

## UI
- Solve works with nothing filled in. Steps 1 (Location) and 2 (Time) become one closed-by-default box **1. Folder info (optional: only for the Moon and planets)**: Notes (folder), Site (the old step 1 body), Time (the old step 2 table: real time or offset, one switch; For camera when the folder has several cameras). The page never opens it by itself.
- The mixed-folder warning stays but shows only when a solved photo of the folder shows the Sun, Moon or a planet.
- Viewer Location and Time tabs: the value used and the rule that produced it ("your time for this photo", "from the XMP file", "camera time + folder offset (NIKON D5500)", "dated from the planets", "this computer's clock", ...); **Set for this photo** (time; site) and **Notes** (per photo) with Clear per override; after a change "Solve again" in place. Notes show in the info box when present.
- Renumber: Facet panel 1 Folder info, 2 Plate solve, 3 Results, 4 Sky labels, 5 Export, (Culling unnumbered); standalone 1 Folder info, 2 Plate solve, 3 Export. Every "step N" text and link follows (`stepNo`, `openStep`, help texts, en.json).
- New server route `api/photo-info` (POST `{path, notes?, time?, clock_offset?, timezone?, site?, clear?: [keys]}`): standalone writes the photo's own `<photo>.astro-id.toml` (with `camera_time`; removed when empty; the folder must be granted); add-on mode writes the photo's `[photos]` entry in the folder's data-home file. Folder notes ride on `api/save-config` (`notes`). Rows carry `info` (the photo's `[photos]` entry and XMP values) so the viewer shows them before a solve.

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | TOML read/write, migration, per-photo file, every writer on `write_config` | `folderfile.py` (`to_toml`, `from_toml`, `photo_toml`), `config.py` (`CONFIG_NAME`, `LEGACY_NAME`, `find_config`, `read_config`, `load_config`, `config_problem`, `write_config`, `update_config`), `session.save_folder_config`, `local.set_location`, `serve._save_site`, `site.py` | Claude | none | done | whole-change review |
| 2 | XMP sidecar reader; EXIF GPS in `ExifInfo` | new `photoinfo.py` (`photo_file`, `load_photo_file`, `read_xmp`, `summary`, `list_site`), `imageio.read_exif` (`gps`) | Claude | none | done | whole-change review |
| 3 | Engine precedence and rule per frame; session hints; CLI | `config.resolve(photo=, exif=)`, `FrameConfig.time_rule/site_rule/notes`, `pipeline._frame_time`, `steps.time_steps/site_step`, `session._hint/preview_one`, `serve.session_opts` (no standalone site hints) | Claude | 1, 2 | done | whole-change review |
| 4 | Server: rows `info`, `api/photo-info`, folder notes and time in folder_config / save-config | `serve.photo_row`, `folder_config`, `save_config`, new `photo_info` handler, `local._row` | Claude | 1-3 | done | whole-change review |
| 5 | Page: Folder info box, renumbering, viewer Set for this photo / Notes / rule line, info box notes, mixed warning only with bodies | `index.html`, `bridge.js` if needed, `en.json`, `i18n-pending.md` | Claude | 4 | done | whole-change review |
| 6 | Version 0.13.0, PAGE_VERSION 2026-12-20.1; docs (GUIDE, README, CONTRACT, REFERENCE, user guide example, DETAILS, ISSUES); tests | | Claude | 1-5 | done | whole-change review |

## Review of the plan (before code)
Fable (read-only, 2026-12-20), each point adopted or not:

| # | Fable's point | Decision |
|---|---|---|
| 1 | XMP time: "differs" needs a ~2 s tolerance; "adds a zone" must not make it a real time (editors stamp their own zone); define which sidecar wins; both XML forms; size cap | adopted (`photoinfo.xmp_real_time`, `xmp_zone`, `xmp_path`) |
| 2 | Drop the folder `time` key: "earliest photo" is unstable and needs a folder-wide EXIF scan per photo | adopted: the page's Real time box saves `clock_offset`; a real time is per photo |
| 3 | `load_config` returns `{}` on a parse error, so one save destroys a hand-edited file | adopted: `read_config` raises, writers refuse, the page shows the problem |
| 3 | TOML datetimes, no null, nested dicts as sub-tables, escaping, fixed `[folder]` keys, `clock_offset = ""` kept, round-trip test, a lock | adopted |
| 4 | An older build still reading JSON: TOML wins and warn when a JSON is newer; rename only after a good write, never over a .bak | adopted |
| 4 | Add-on mode ignores a file beside the photos once a home entry exists | partly: the box shows the file it saves to (`#infoFile`); no warning for an ignored file beside the photos (TODO) |
| 5 | Session hints travel as `--site/--time` and would beat `[photos]` | adopted: hidden `--hint-time/--hint-site`, rank `hint`; `preview_one` and `moon._frame_time` use `config.resolve` too |
| 5 | Stack copies: a photo with its own time must not reuse the representative's bodies | not done: default `--stack-mode all` solves every frame; representative mode open in TODO |
| 5 | Zone for a photo with its own site; elevation lookup only for a typed `--site` | adopted |
| 6 | A closed box that never opens repeats "concept missing" | adopted: results line "N photos show the Sun, Moon or planets" opens it |
| 6 | Warn on held bodies too; "overrides Facet's date" next to Clear; XMP/Facet caption read only | adopted |
| 6 | Show the reference photo's name and camera time in Real time | already there (step 2 table "Camera says") |
| 7 | CONTRACT bump, `time_rule` to `time_source` mapping, writer list incl. `site.py`, `serve._save_site` | adopted |
| 7 | XMP cache on mtime; RAW/JPG twin keys in `[photos]`; notes in reports | not done (TODO); XMP is read per solve and per list row, no cache to invalidate |
| 7 | Public-safe examples | adopted (generic names and a public site) |

## GUI run (gui-tester, 2026-12-20, port 5016, a copy of the owner's 2026 folder, build astro-id-0.13.0-9b13f76+)
Pass: solve with nothing filled in (9 of 9); the bodies line opens Folder info; JSON migrated to TOML + .bak; per-photo time and notes (rule "your time for this photo (its astro-id.toml)", camera time kept, Clear restores "camera time + folder offset"); XMP GPS ("from the XMP file"); step numbers and links. Jupiter is confirmed (green, "Sky check agrees") with the folder site and Europe/Paris once the site save has finished.
Fixed after the run: Solve is disabled while a site is being written (a Solve during "writing..." solved with no site); Save location keeps 1. Folder info open; next-step texts and planet-fit warnings name 1. Folder info instead of "step 1 Location" / "step 2"; the "Saved in ... Solve again" line clears when the solve starts; the zone the page sends from the folder reads "set for the folder", not "for this run"; the step 1 status never turns amber. The rest is in TODO (panel polish line).

## Whole-change review
dev-notes-reviewer, changes needed, 2026-12-20, attempt 1: engine precedence and TOML/migration verified (tests 100 passed, JS 211 passed, check 0 errors). Findings and what was done:

| # | Finding | Done |
|---|---|---|
| F1 | Facet help flow still numbered Time (2) ... Export (6) | `help.f.flow.3`-`.7` renumbered (Time is inside 1. Folder info) |
| F2 | "2. Time" in `auto.below_hint_*`, `results.auto_tip`; "5. Sky labels" in `export.burns` | fixed; listed in i18n-pending |
| F3 | The lock did not cover the read-modify-write | `_WRITE_LOCK` is an RLock held over the whole of `update_config`, `save_folder_config` and the photo-file write in `api/photo-info` |
| F4 | A DEL (0x7f) wrote an unreadable TOML | `folderfile._tstr` escapes it and replaces lone surrogates; test |
| F5 | Add-on `api/photo-info` untested; missing lat/lon gave 500 | add-on test (write, remove, refuse a damaged file); lat/lon/elev must be finite numbers (400); test |
| F6 | Add-on: a photo file beside the photo outranks the `[photos]` entry the viewer writes | TODO |
| F7 | A photo's own site with no zone lookup skipped the folder zone | falls back to the folder zone (or EXIF) |
| F8 | CONTRACT said `site_rule` `none` | says `null`; the hint note says a session site outranks XMP/EXIF GPS |
| suggestions | `_row` config cache, stale comments, `run_site` on a damaged file | fixed; the fractional-seconds display left as is |

dev-notes-reviewer, changes needed, 2026-12-20, attempt 2: F1-F8 fixes verified (pytest 94 passed, check 0 errors); two panel-local assertions still held the old "5. Sky labels" and "2. Time" strings. Both updated; panel-local 83/83, so the review's condition for a pass is met.
