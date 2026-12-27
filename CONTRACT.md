# astro-id engine ↔ Facet plugin contract (v1.1)

Fixed before the engine and the plugin are built in parallel. Change it only with a version bump and both sides updated.

## Engine CLI (`uv run --project <repo> astro-id ...`)

```
astro-id solve <file-or-folder> [--min-confidence 65] [--offset +2559d11h08m]
               [--time ISO8601 [--timezone IANA]]
               [--time-tolerance 15m] [--site lat,lon[,elev_m]]
               [--overlay-dir DIR] [--json] [--no-overlay] [--no-fallback] [--no-results-file]
astro-id site <folder>          # interactive: Google Maps pin -> astro-id.toml
```

- Flags override the `astro-id.toml` (or an older `astro-id.json`) in each photo's own folder (parent folders are never searched), and a photo's own `<photo>.astro-id.toml` overrides the folder's for that photo.
- `--json`: print ONE JSON document to stdout: `{"contract": 1, "results": [<frame>, ...]}`. All logging goes to stderr.
- Exit code 0 when the run completed (even if some frames failed to solve); non-zero only for usage/environment errors.
- Inputs: JPG/JPEG/TIF/PNG directly; RAW (ARW, CR2, CR3, NEF, DNG...) is mapped to its same-stem JPG when present, otherwise decoded.

## Folder and photo info files (never in the repo)

`astro-id.toml` per photo folder and `<photo>.astro-id.toml` per photo.

0.13.1 (2026-12-21, plan 2026-12-21-facet-camera-time; non-breaking): Facet mode asks Facet for `date_taken_camera` and
`time_correction` / `time_correction_seconds` (or the former `time_offset`); a Facet that refuses them is asked again
without, as before. A corrected Facet date is the session hint `time` (rule `hint`, text "Facet's corrected time");
the hint also carries `camera_time` and `time_correction` for display, and the photo row gains `date_taken_camera` and
`time_correction` only when Facet corrected the time. Nothing is written to Facet.

0.13.0 (2026-12-20, plan 2026-12-20-photo-notes; owner: "let astro id support both one file per image and one file
per folder! can be auto read"). Both optional, both plain TOML read with Python's `tomllib`, written by astro-id's own
writer (`astro_id/folderfile.py`), which keeps a fixed header comment and drops other comments.

Folder file, `astro-id.toml` beside the photos (add-on mode: in the folder's data-home entry):

```toml
# astro-id folder info. Optional: only used to name the Sun, Moon and planets.
# Stars, constellations and deep-sky objects are named without any of it.
#
# [folder]          for every photo in this folder
# [settings]        what the astro-id page saved (solve mode, labels, export ...)
# [photos."name"]   one photo (a file "<photo>.astro-id.toml" beside the photo wins over it)
#
# Time used, first that applies: the photo's own file or [photos] time > XMP sidecar time >
# camera time + clock_offset > camera time as is > dated from the planets > this computer's clock.
# A real time for one photo goes under [photos."name"] (time = "...") or in its own file.
# Site used: the photo's own file or [photos] site > XMP sidecar GPS > the photo's GPS > folder site > none.
# Zone of every time of a photo: its own timezone > the camera's EXIF offset > folder timezone > the site's zone.
#
# You can edit this file in any text editor. astro-id rewrites it when it saves:
# this header stays, other comments you add are not kept.

[folder]
notes = "Desert trip, new moon"
site = { lat = 32.6, lon = -116.3, elev_m = 1100 }   # lat, lon in degrees, elev_m in metres
timezone = "America/Los_Angeles"   # the zone the camera clock was set to (IANA name, UTC or +hh:mm); the camera's EXIF offset wins
clock_offset = "+3m"   # camera clock error added to every photo's camera time; "" = the clock was right
clock_camera = "NIKON D5500"   # the camera the clock correction is for (EXIF Make + Model)

[settings]
time_tolerance_min = 15
solve_mode = "full"

[photos."IMG_0102.JPG"]
notes = "Jupiter and moons, 300mm"
time = "2026-08-14T23:30:01-07:00"
```

- In code it is one flat dict (`config.load_config`): the `[folder]` keys (`notes`, `site`, `timezone`,
  `clock_offset`, `clock_camera`) and the `[settings]` keys at the top level, `[photos]` under `photos` (keys match
  the file name case-insensitively; each entry takes the per-photo keys below). `[folder]` wins over a duplicate in
  `[settings]`. A dict setting is written as a `[settings.<key>]` sub-table; `None` drops a key.
- `clock_offset` is added to EXIF `DateTimeOriginal` (camera local time) to get true local time in `timezone`;
  `""` = "the clock was right" (still a stated offset, `time_source` `"config"`). There is no folder `time` key: the
  page's **Real time** box computes and saves `clock_offset`; a real time for one photo is a `[photos]` or per-photo `time`.
- Migration: with no `astro-id.toml`, an `astro-id.json` in the same place is read. The first write writes
  `astro-id.toml`, then renames the JSON to `astro-id.json.bak` (never over an existing .bak; a failed rename is
  logged). When both exist the TOML wins and a JSON newer than it is logged as ignored.
- A TOML file that does not parse is never overwritten: `config.read_config` raises, `load_config` returns `{}` and
  logs; writers (`config.write_config`, `api/save-config`, `api/photo-info`) refuse with the parse error, and
  `api/folder-config` returns it as `problem`. Writes are atomic; `config.update_config`, `session.save_folder_config`
  and `api/photo-info` hold one lock over the read, change and write.

Photo file, `<photo file name>.astro-id.toml` beside the photo (never the results sidecar `<photo>.astro-id.json`;
never listed as a photo):

```toml
# astro-id info for one photo. Optional: only used to name the Sun, Moon and planets.
# It wins over the folder's astro-id.toml for this photo.
#
# time          the real time the photo was taken (with +hh:mm, or read in timezone / the site's zone)
# clock_offset  or: the camera clock error for this photo, added to camera_time (never both)
# camera_time   the camera's own time, copied from the photo for reference; astro-id does not read it back
#
# You can edit this file in any text editor. astro-id rewrites it when it saves:
# this header stays, other comments you add are not kept.

notes = "Jupiter and moons, 300mm"
camera_time = "2026-08-14T23:27:01"   # from the camera, for reference
time = "2026-08-14T23:30:01-07:00"   # the real time
site = { lat = 32.6, lon = -116.3 }   # lat, lon in degrees, elev_m in metres
```

Keys: `notes`, `time` (ISO 8601; with an offset used as is, naive = read in the photo's zone), `clock_offset` (never
with `time`), `timezone`, `site` (`lat`, `lon`, optional `elev_m`), `camera_time` (a copy of the EXIF time for the
reader; never read back). A damaged photo file is reported (`info.problem`) and ignored.

XMP sidecar, read only (`<photo>.JPG.xmp` before `<photo>.xmp`; DOCTYPE refused; 2 MB cap): `exif:DateTimeOriginal`
(else `photoshop:DateCreated`, 0.13.2: only in a sidecar Facet wrote (`facet:DateState` or `facet:CameraDateTimeOriginal`) and only as a full date and time that is not midnight; a date alone is never a time) counts as a real time only when it is at least 2 s from the EXIF wall time or the photo has no EXIF time (an XMP time
that only adds a zone gives the zone); `exif:GPSLatitude`/`GPSLongitude`/`GPSAltitude` (degrees-minutes or decimal);
`dc:description` (shown as notes, read only). 0.13.1, Facet branch `wip/time-correction` (PLUGIN_BOUNDARY v0.6.10): a
sidecar with `facet:DateState` = `set` makes `exif:DateTimeOriginal` a real time whatever the EXIF holds (the 2 s test
is skipped), rule `xmp`, but only while `exif:DateTimeOriginal - facet:CameraDateTimeOriginal` still equals the stated
correction within 2 s (0.13.2; else `info.xmp.stale` and it is a plain XMP time); `facet:CameraDateTimeOriginal` and
`facet:TimeCorrection` (`facet:TimeCorrectionSeconds` wins when present; the v0.6.10 name `facet:TimeOffset` is not
read since 0.13.2) are read for display (`api/photo-info` `info.xmp`: `corrected`, `stale`, `camera_time`,
`correction`). Facet times are naive local wall time: resolved in the photo's one zone (below), never as UTC. An older Facet export writes none of these and reads exactly as before.

Precedence, one rule (`config.resolve(..., photo=, exif=, hint_time=, hint_site=)`):

| | First found wins | `time_rule` / `site_rule` |
|---|---|---|
| time | `--time` > photo file > folder `[photos]` > hint (Facet's corrected date, session `--hint-time`) > XMP time > EXIF + clock offset (photo's own `clock_offset` > `--offset` > folder, if `clock_camera` matches) > EXIF as is > dated from the planets > PC clock | `flag`, `photo_file`, `folder_photo`, `hint`, `xmp`, `exif_offset`, `exif`, `sky`, `clock` |
| site | `--site` > photo file > folder `[photos]` > hint (Facet's GPS, session `--hint-site`) > XMP GPS > EXIF GPS > folder `site` > none | `flag`, `photo_file`, `folder_photo`, `hint`, `xmp`, `exif_gps`, `folder`; `null` = no site |
| zone (0.13.2: one per photo, used for every wall time of it: the set time, `[photos]`, Facet's date, XMP, EXIF) | the set time's own offset > `--timezone` > the photo's own `timezone` (photo file, `[photos]`) > EXIF OffsetTimeOriginal / OffsetTime > folder `timezone` (the zone the camera clock was set to) > the XMP copy's zone > the site's zone > system | `zone_rule`: `time`, `flag`, `photo_file`, `folder_photo`, `exif`, `folder`, `xmp`, `site`, `null` (= this PC); the time step's `zone_rule`, `zone_source` |

`time_source` keeps its values: `photo_file`, `folder_photo`, `hint` and `xmp` are `"facet"` (a set time, trusted);
`exif_offset` is `"config"`; `exif`, `sky`, `clock` as before. Nothing is looked up online for an elevation (0.13.2:
a `--site` without one is at 0 m). A `timezone` is an IANA name, `UTC` or a fixed offset (`+02:00`, `UTC-7`).

A wall time that does not exist in the zone (the hour the clocks skip) is read one hour later; one that exists twice
(the hour they repeat) is the first. Either adds a frame warning and `zone_note` (`gap` | `fold`) to the time step and
the `capture` block (0.13.2).

## Frame result

### `capture` (0.13.2, non-breaking)

The time, zone and site the frame was really solved with, and the rule behind each (`astro_id/capture.py`); the
same object goes to Facet in the annotation payload beside `quality` (ANNOTATIONS.md). `null` when the frame failed
before its time was set up.

```json
"capture": {"time_utc": "2026-11-08T13:15:00Z", "utc_offset_min": -480, "zone": "America/Los_Angeles",
            "time_rule": "exif_offset", "zone_rule": "folder", "camera_time": "2026-11-08T05:12:00",
            "correction_s": 180, "tolerance_min": 15, "confirmed": true, "site_rule": "folder"}
```

- `time_utc` the instant used (`null` without one); `utc_offset_min` and `zone` (an IANA name, else `+hh:mm`) the
  zone it was read in; `time_rule` / `zone_rule` / `site_rule` as in the precedence table (`time_rule` adds `sky` and
  `clock`); `camera_time` the EXIF wall time; `correction_s` = time used minus camera time in wall-clock seconds
  (`null` for a sky date or the PC clock); `confirmed` = a set time or camera time + a stated clock offset (the
  clock identify trusts); `zone_note` (`gap` | `fold`) only when the wall time is not one instant.
- `site` `{lat, lon, elev_m}` only when the folder opts in (`share_site = true` in its `astro-id.toml`; default off,
  privacy). Without it the block names the rule only, and the payload sent to Facet carries the site step of
  `calibration.steps` without its `lat`, `lon`, `elev_m` (`sync.calibration(keep_site=False)`); the standalone
  sidecar on this computer keeps them for the viewer.

```json
{
  "file": "C:/abs/path/DSC07610.JPG",
  "solved": true,
  "solver": "astap" | "astrometry.net" | null,
  "grade": "A" | "B" | "C" | null,
  "rms_px": 0.8,
  "stars": 143,
  "center_ra_deg": 300.1, "center_dec_deg": 40.2, "fov_deg": [84.0, 62.0],
  "true_time": "2026-11-07T20:34:00-08:00",
  "time_tolerance_min": 15,
  "time_source": "config" | "exif" | "facet" | "sky" | "clock",
  "best_fit_time": "2026-11-07T20:36:00-08:00" | null,
  "time_flag": null | "best_fit_outside_tolerance",
  "overlay": "C:/abs/path/astro-annotated/DSC07610_astro.jpg" | null,
  "error": null | "short message",
  "objects": [
    {
      "name": "M31 Andromeda Galaxy",
      "tag": "m31 andromeda galaxy",
      "kind": "galaxy" | "nebula" | "cluster" | "star" | "planet" | "moon" | "constellation" | "other",
      "confidence": 87,
      "tier": "high" | "likely" | "candidate",
      "x": 1234.5, "y": 678.9
    }
  ]
}
```

- `objects` lists EVERY identified object, all tiers; the consumer filters by `--min-confidence`.
- `tag` is already lowercase, no comma, ≤ 64 chars.
- `confidence` is an integer 0–100: **how visible the object is in this photo** (since 0.12.16; see "Confidence = visibility" below). Tiers: high ≥ 80, likely ≥ 65, candidate < 65 (the tier boundaries are fixed; `--min-confidence` only moves the tag cut). A tier is visibility only; it does not mean taggable: a held body can read `tier: "high"` with `taggable: false`.
- `x`, `y` are pixels in the full-resolution source image (origin top-left); `null` for constellations.
- Unsolved frame: `solved: false`, `objects: []`, `error` set.

A stub with realistic values lives at `tests/fixtures/contract_stub.json`.

### Confidence = visibility; plate accuracy is separate (0.12.16, 2026-12-18)

Owner: "we are mixing two things: plating accuracy vs object identification by a human eye, or sufficient pixels
and/or light pollution." Rule: **Solve check = how accurate the plate is; confidence = how visible the object is in
this photo.** Plate accuracy is never multiplied into `confidence`.

- `confidence` = 100 x detectability x margin, capped at 100; at most 79 when the photo does not detect the object at
  its spot (predicted only). The solve grade, the fit error at the object and the clock and site are no longer in it.
  A solve with no A/B/C grade names nothing (all 0).
- Plate accuracy per frame: `grade`, `stars`, `rms_px`, `solve_trust`, `solve_check` (unchanged).
- `objects[].position_err_px` (new, additive): plate accuracy at that object, pixels, 1 decimal: how far its label may
  sit from it (local fit error; for bodies also their motion over the clock tolerance and, without a site, the Moon's
  parallax; a stack copy adds its registration error). Absent for constellations and asterisms.
- `objects[].held` (new, additive): `"clock"` on a Sun, Moon or planet whose place rests on a clock that is not
  confirmed (`time_source` `exif` or `clock`, or a `time_hint`), unless the photo shows a bright planet on its own
  source or a clock or date fit placed it. A held object has `taggable: false`; its `confidence` is still its
  visibility. Annotation items carry `held` too, and the overlay and export draw a held object gray.
- Tags: a consumer still tags `taggable && confidence >= min_confidence`. At the default cut 65 nothing is tagged that
  was not before for an unconfirmed clock (the old 64 cap). Below 65 a body on an unconfirmed clock is no longer
  tagged (it was at 64 or under). Above 70 or 79 a Moon or planet without a site can now be tagged (the 70/79 caps
  are gone). Grade-C frames read higher (no 0.75 factor); grade-A frames change only by the removed position factor.
- The horizon margin stays in `confidence` (low sky is dimmer and behind trees) and is applied only with a confirmed
  time and site.
- CSV: `position_err_px` and `held` are new last columns; `taggable` is false for a held object.


## v1 additions (non-breaking, Facet as source of truth)

- `--time <ISO-8601>` (single file only; a folder is a usage error, exit 2): the true local time of that frame, overriding EXIF + offset. With an offset (`2026-11-07T20:34:00-08:00`) it is used as is; a naive value is read in `--timezone`, else the folder's `astro-id.json` timezone, else the zone inferred from the site, else the system zone. The result carries `"time_source": "facet"`; time-dependent IDs are not held (the time is trusted).
- `--site lat,lon` without elevation is computed at 0 m and never looked up (0.13.2; 0.15.1: no online elevation lookup anywhere, and the site step's `elev_m` is left out when none was given).
- Timezone: when `astro-id.toml` has no `timezone` (absent or null) it is inferred from the site lat/lon (timezonefinder), else the system zone. `astro-id site` and the page's site save write no zone (0.13.2: the folder `timezone` is the camera clock's zone and outranks a photo's own site, so the site's zone is never written as one; the solve infers it), never null.
- Consumers must treat unknown `time_source` values as opaque strings.

## v1 additions (non-breaking, 2026-11-10): tag hierarchy, tag policy, stacking sequences

Every object gains five fields; consumers must ignore fields they do not know.

```json
{"name": "Orion's Belt", "tag": "orion's belt", "kind": "asterism", "confidence": 90, "tier": "high",
 "x": 4100.0, "y": 2300.0,
 "level": 4, "magnitude": 1.69, "parent": "orion", "member_of": null, "taggable": true}
```

- `level`: 1 constellation, 2 Sun/Moon/planet, 3 catalog object (Messier/NGC/IC), 4 asterism (named star group), 5 named star.
- `kind` gains the value `"asterism"` (x/y = centroid of its member stars in frame). Consumers must treat unknown `kind` values as opaque.
- `magnitude`: V magnitude (asterism: its brightest member); `null` for constellations.
- `parent`: tag of the IAU constellation the object lies in (Roman 1987 boundaries); `null` for constellations and for asterisms spanning several constellations.
- `member_of`: tag of the cluster or asterism that subsumes the object (stars inside a cluster's radius and fainter than it; asterism member stars), else `null`.
- `taggable`: the engine's tag policy says this object should become a tag. A consumer tags `taggable && confidence >= min_confidence` and nothing else. Members of a group that is itself taggable and >= `--min-confidence` are not taggable.
- `tag`, `parent` and `member_of` follow the tag style: `plain` (`orion`, `jupiter`, `m45 pleiades`) or `kind` (`constellation/orion`, `planet/jupiter`, `moon`, `messier/m45 pleiades`, `ngc/...`, `asterism/orion's belt`, `star/sirius`).

Tag policy (flags override `astro-id.toml` `tag_policy` which overrides the defaults):

| Flag | json key | Default | Meaning |
|---|---|---|---|
| `--tag-levels 1,2,3,4` | `levels` | `[1,2,3,4]` | levels that may become tags |
| `--star-mag-limit M` | `star_mag_limit` | `null` (stars off) | turns level 5 on for named stars at least this bright (1.5 = the ~20 brightest) |
| `--max-catalog-mag M` | `max_catalog_mag` | `6.0` | faintest level-3 object to tag |
| `--tag-style plain\|kind` | `tag_style` | `plain` | tag spelling, see above |

Stacking sequences (folder runs; flags override `astro-id.toml` `stack_mode`, `stack_gap_s`, `stack_tolerance`):

| Flag | json key | Default | Meaning |
|---|---|---|---|
| `--stack-mode representative\|all` | `stack_mode` | `all` | `all` solves every frame (default since 0.12.1); `representative` solves the middle frame and reuses it |
| `--stack-gap S` | `stack_gap_s` | `120` | max seconds between consecutive frames of one sequence |
| (json only) | `stack_tolerance` | `0.02` | max pointing change, fraction of the frame diagonal |

A sequence = consecutive frames (EXIF time gap <= `stack_gap_s`) with the same lens, focal length, exposure and size. The middle frame is solved; each other frame is registered to it by star pattern (no ASTAP). When it registers within the tolerance it reuses the representative's objects (positions mapped through the registration) and its frame result has `"solver": "stack-copy"` and `"stack_of": "<representative file>"`; otherwise it is solved on its own.

- Every frame result gains `stack_of` (`null` unless `solver` is `"stack-copy"`). `solver` may be `"stack-copy"`; consumers must treat unknown `solver` values as opaque.
- Frame `stars` / `rms_px` of a stack-copy are the registration's matched-star count and residual; `grade` and `fov_deg` are the representative's; `true_time` is the frame's own.
- `astro-id-report.csv` gains columns `level, magnitude, parent, member_of, taggable, stack_of`. JSON, CSV and overlay keep listing every object (taggable or not).

## v1 additions (non-breaking, 2026-11-10): annotations, overlay label switch, solve source

- Every frame result gains `annotations`: the payload of `ANNOTATIONS.md` (version 1, source `astro-id`), or `null` when the frame is unsolved (or the build failed). All objects at all levels, stars to mag 6.5, stick figures as sampled, clipped, SIP-corrected `lines` segments in full-resolution pixels (0.1 px), `member_of` = id of the group item, under ~500 KB. A stack-copy frame carries its own payload (representative's solution mapped through the registration).
- Every frame result gains `solve_source`: `"jpg"` or `"raw"` (the pixels the solver read; `null` when unsolved before that point). Coordinates are always in the JPG (Facet photo) pixel space.
- New flags: `--overlay-scores` (overlay JPG labels carry the confidence; default off = plain names; the legend keeps the tier colour key) and `--solve-source jpg|raw|auto` (default `jpg`; also `astro-id.json` `solve_source`).
- Consumers must ignore unknown fields.

## v1.1 (non-breaking, 2026-11-11): quality metrics, culling, astro session

The JSON document keeps `"contract": 1` (the major version; v1.1 only adds fields). Consumers must ignore unknown fields.

### Frame result additions

- `quality`: per-frame metrics for culling, or `null` (`--no-quality`, or the image could not be read). Present on solved, unsolved and stack-copy frames. Measured on the frame's own pixels (the JPG, or a lone RAW), never on the solve source.
- `best_fit_delta_min`: `best_fit_time - true_time` in minutes (1 decimal), `null` when there is no best fit (today only a Moon in the frame pins the time).
- `--timezone` now also applies to the camera-local EXIF time + offset (before: only to a naive `--time`). Precedence since 0.13.2: see the zone row of "Folder and photo info files" (the camera's EXIF offset now outranks the folder's `timezone`).
- `steps` (2026-12-14, non-breaking): the frame's decision trail, in order, at most 12 entries `{"text": plain sentence, "stage": "detect" | "solve" | "time" | "site" | "correct" | "limit", "data": {numbers behind it}}`; the same lines go to the log at INFO. detect: sources, `psf_px`, `brightest` `{x, y, flux, npix}`, `disc_like`, EXIF focal lengths. solve: failed ASTAP attempts in one entry (`attempts`: `[label, fov, database, elapsed_s, result]`, at most 16, `more` = the rest; `radius_deg` 180, `downsample` ASTAP auto), the attempt that solved (`fov`, `database`, `radius_deg`, `tolerance`, `image`, `elapsed_s`), then the accepted solution (`grade`, `stars`, `rms_px`, centre, `fov_deg`, `narrow` with the narrow-field check's counts and false-accept rate). An unsolved frame ends with `Not solved: <error>`. time: `exif_raw`, `offset_applied`, `zone`, `zone_source`, `zone_rule` and `zone_note` (0.13.2), `utc_offset_min`, `true_time`, `tolerance_min`. site: `site_set`, `site_rule` and its rounded position (the text names the rule only; Copy solver notes drops the position, 0.13.2). correct: the planet fit (`pred` and `src` pixels, `delta_min`, `uncertainty_min`, `rate_px_h`, `clear`, `guard` = the first clear-guard that failed, `outside`, `applied`), the Moon's best fit, a sky below the horizon. limit: names at the minimum confidence, `lim_mag` and `lim_method` (`catalog stars detected` or `zero point of the matched stars`). A stack copy has one solve entry. File names only, no paths; under ~4 KB a frame. Text may change between versions; read `data` in code.
- `planet_fit` (2026-12-13, non-breaking): `null`, or the time a planet pins when a bright source sits within 0.25 deg of its predicted spot (fastest-moving planet in the frame; searched over +-14 h): `{"body", "best_fit_time", "delta_min" (best fit - true_time), "uncertainty_min" (the fit's position error as time along the planet's track), "outside" (off by more than that and the tolerance), "clear" (one source in the radius, far brighter than the frame's stars, a magnitude consistent with the planet's against the matched stars, not on a catalog star or next to the Moon, a track long enough to time), "applied"}`. `applied` (clear and outside, and only on an unconfirmed clock, EXIF or, since 0.12.12, the machine clock of a photo with no time: an offset, Facet's date or `--time` is never overruled): that planet's object is placed on the source and carries `"placed": "photo"`, and the Sun, Moon and other planets are computed at `best_fit_time`; stars and deep-sky objects never depend on the time. Not clear: labels stay at the clock's prediction. `null` without an EXIF or given time. `best_fit_delta_min` stays the Moon's.
- `date_fit` (2026-12-15, non-breaking): `null`, or the planet date search on a solved frame with no EXIF time (plan 2026-12-15-planet-date): `{"accepted", "reason", "time" (UTC, minutes), "bodies", "xy" (each body's disc core, px), "dist_px", "uncertainty_min", "tol_px", "sources" (disc-like sources searched), "landings" (every planet date found, at most 8), "elapsed_s", "trigger" ("no_time" | "set_time_contradicted"), "set_time" (2026-12-22, #23: the set time the planets overruled, ISO minutes; `null` with no set time or when the only time was the file's last change)}`. Accepted: `true_time` is that time, `time_source` is `"sky"`, the bodies in `bodies` are placed on their discs (`"placed": "photo"`), everything else time-dependent uses that time, `best_fit_delta_min` stays `null` (a sky date is not a clock) and a warning `date found from <bodies>: <date> ~<HH:MM> UTC (+/- N min); ...` is added in place of `no EXIF DateTimeOriginal`. A frame with an EXIF time is never searched; one with no disc-like bright source is skipped (`null`).
- `calibration.edit_time` (0.15.0, non-breaking): `true` when the time used is only when the file was last changed (`clock.note` `edit_time`); left out otherwise. Such a frame has `time_flag`, `time_hint` and `best_fit_delta_min` null: nothing judges the camera clock by it. In the CSV its `time_source` is `exif`.
- `steps[].level` and tier 1 (2026-12-17, 0.12.8, non-breaking; owner "the debug should be tiered, easy to read, more detail, then fine details"): every step gains `"level": "ok" | "note" | "problem"` (the failed field sizes before a solve are a `note`: normal searching). The no-photo-time step is stage `time` (was `limit`) and names `assumed_time`. The `limit` step's data gains `bodies_considered`: `{"Sun" | "Moon" | planet: plain reason}` ("named, confidence 88", "in the field, confidence 50: below 65, not named", "not in the field at the assumed time (95 deg away)"). Every frame gains `verdict` (`named` | `solved_nothing_named` | `not_solved` | `failed`), `summary`, `cause_code`, `cause`, `next_step`, `solve_trust` (`trustworthy` | `weak_but_checked` | `doubtful` | null), `solve_check` (plain sentence), `assumed_time` (the time Sun, Moon and planets were computed for, also the current clock when the photo has none; null when not solved) and `made_by` (the astro-id version); the text fields are English and may change between versions, read the codes in code. The saved sidecar's `calibration` carries the same keys beside its old ones (its shape is unchanged).
- `time_source` `"clock"` (2026-12-17, 0.12.8): the photo has no time (no EXIF, none set) and the current clock was used. Before 0.12.8 such a frame said `"config"` when the folder stated a clock offset; read `"config"` with no `true_time` as `"clock"`. `"config"` now means only: the EXIF time plus a stated clock offset. `session` previews say `"clock"` for a photo with no time (was null). Since 0.12.12 (B-E6) the engine also treats such a frame as unconfirmed (bodies held since 0.12.16, the candidate cap before; no horizon check) whatever the folder states; 0.12.8 to 0.12.11 still scored it as `"config"`.
- `objects[].confirmed` (2026-12-16, non-breaking, B-G9): only on a deep-sky object whose glow the photo itself confirms (its star-free footprint sits where the fit puts it, at the catalogue size, plainly bright): `"pair"` (a second confirmed object at the catalogue offset: scored at grade-A solve quality), `"shape"` (big, at least 10 % of the frame's short side, with the catalogue axis ratio and orientation: grade A), `"seen"` (at most grade B). Absent otherwise. A `correct` step in `steps` names them.
- `camera`, `clock`, `zone_guess` (2026-12-18, 0.12.19, non-breaking; plan 2026-12-18-site-time): every frame has `camera` (the photo's EXIF Make + Model as one name, or `null`), `clock` and `zone_guess`. `clock` is `null` unless the folder's `astro-id.json` names a `clock_camera`, then `{"camera", "clock_camera", "note": "camera_match" | "other_camera" | "camera_unknown"}` (not a match: the offset is not applied, `time_source` is `"exif"`); `zone_guess` is `true` when the EXIF time was read in this computer's zone (no zone in the file, none set, no site). The time step's `data` gains `camera`, and with a `clock_camera` also `clock_camera` and `clock_note`.
- `clock.note` `"edit_time"` (2026-12-21, 0.15.0, non-breaking): the photo has no capture time, only EXIF DateTime (tag 306), the time its file was last changed. `clock` is then set in any folder; `clock_camera` is `null` unless the folder names one. The time is used without the folder's offset or `--offset`, `time_source` is `"exif"`, a `warnings` entry says so, and the Sun, Moon and planets are held. A photo with its own time or its own `clock_offset` is not affected. The camera's time is then unknown: `capture.camera_time` and the preview's `camera_time` are `null`, a standalone photo row has `edit_time: true`, and the planet date search runs as for a photo with no time.
- `orientation` (2026-12-21, 0.15.0, non-breaking): on every frame, the photo's EXIF Orientation, 1 to 8 (1 when it has none); a stack copy has its own, and a frame solved from its RAW twin has the JPG's.
- Pixel coordinates are pixels of the photo as stored; EXIF Orientation is not applied (docs/DETAILS.md "Pixel space"). Since 0.15.0 this also holds for a portrait RAW file. `error` of an unsolved frame can name ASTAP's exit code or a black photo; the text is for people, not a fixed list.
- New flag `--no-quality`.

```jsonc
"quality": {
  "version": 2,             // 1 before B-E3 (2026-11-16): half-size detection, per-star median elongation
  "detected": 12298,        // stars detected (5 sigma, work image: the solve's scale, half size from a 6000 px edge)
  "matched": 1043,          // plate-solve catalog matches; stack-copy: registration pairs; null when unsolved
  "measured": 150,          // isolated, unsaturated stars measured for size and shape
  "detect_scale": 2.0,      // detection smoothing (work-image px) whose kernel matched the stars; > 2 = large discs
  "fwhm_px": 6.99,          // median half-flux diameter, full-resolution px (= FWHM for a Gaussian; the disc for defocus)
  "fwhm_arcsec": 470.3,     // fwhm_px x pixel scale at the centre (null when unknown)
  "elongation": 1.163,      // major/minor axis ratio of the stars' shared shape (1 = round; trailing / wind raise it)
  "roundness": 0.86,        // 1 / elongation
  "background": 41.0,       // sky level, 8-bit DN on the work image (cells holding stars only)
  "noise": 4.45,            // sky noise (robust sigma), same units
  "grade": "B",             // A: fwhm <= 6 px, elongation <= 1.35, >= 500 stars; B: <= 10 px, <= 1.8, >= 100; else C
                            // stars = max(detected, matched): a frame the solve matched in has at least that many
  "measured_on": "jpg"      // "jpg" | "raw"
}
```

Size and shape use stars within 60 % of the half diagonal when there are at least 15 (wide-angle corner coma is not trailing), and prefer stars with a peak at least 30x their local noise when there are 25 or more (faint stars read too large). Of the three detection scales, the finest holding at least 30 % of the best-supported scale's stars is used when its stars are compact (HFD at most 1.35x its kernel FWHM: a sharp frame); otherwise the scale whose kernel is closest to the stars' size wins (defocus discs). Stars are detected after subtracting a background mesh interpolated from its cell centres, so a twilight sky gradient is not read as noise. `elongation` is the axis ratio of the median ellipticity vector in each region of a 3 x 3 grid, then the median over regions: a direction the stars share (trailing, wind) counts; the random shapes noise gives faint stars cancel. The grade is absolute and lens-dependent; session-relative verdicts are the cull rule's job.

### Culling (`astro_id/cull.py`, pure functions)

Rule, from (first found) the session's `--cull-rule`, the folder's `astro-id.toml` `"cull"`, or the defaults (the Facet plugin validates the same shape under `astro_id.cull` for the session page):

```json
{"enabled": true, "order": ["focus", "trailing", "stars"],
 "thresholds": {"focus_ratio": 1.5, "focus_px": null, "trailing_review": 1.6, "trailing_reject": 3.0,
                "stars_ratio_review": 0.4, "stars_min": 20}}
```

| Check | Verdict |
|---|---|
| `focus` | `fwhm_px >= focus_ratio x reference.fwhm_px` (or `>= focus_px`) -> `review`. **Never `reject`**: defocused frames are kept for stacking. |
| `trailing` | `elongation >= trailing_reject` -> `reject`; `>= trailing_review` -> `review` |
| `stars` | stars `< stars_min` -> `reject`; `< stars_ratio_review x reference.detected` -> `review`. Stars = max(`detected`, `matched`): the plate solve's matches are evidence too |
| `solve` | frame not plate-solved -> `review` (off by default) |

`order` lists the checks that run, most important first; reasons come out in that order. A threshold set to `null` is off. Missing metrics -> `review` ("no quality metrics"). `reference` (session baseline) = lower quartile of `fwhm_px` (the best-focused frames) and median star count (max of `detected` and `matched`) over the session's frames.

`cull_rank(metrics, rule, reference, solved)` ->

```json
{"decision": "keep | review | reject",
 "reasons": ["focus: star size 86.3 px is 15.2x the session best 5.7 px (defocused; kept for stacking)"],
 "checks": [{"check": "focus", "level": "review", "value": 86.26, "threshold": 8.5, "reason": "..."}],
 "enabled": true}
```

Nothing in the engine writes a library's cull/reject flags; a caller applies verdicts after the user confirms.

### Astro session (`astro_id/session.py`, `astro-id session`)

Library functions (no photo-library access; per-photo facts come in as `hints`):
`SessionOptions(offset, tolerance_min, source, site, tz, min_confidence=65, hints={path: {"site", "time"}}, cull, overlay_dir, no_overlay, no_fallback, no_quality, overlay_scores, stack_mode, stack_gap, extra_flags, include_results)`,
`time_preview(paths, opts, emit)`, `run_session(paths, opts, emit, save_config=False)`, `save_folder_config(folders, opts)`, `recull(metrics_by_path, rule, solved_by_path)`, `plan_jobs(paths, opts)`.

```
astro-id session (PATH ... | --paths-file F) [--hints-file F] [--preview]
                 [--offset +2559d11h08m] [--tolerance-min 5] [--source jpg|raw|auto]
                 [--site lat,lon[,elev_m]] [--tz America/Los_Angeles] [--min-confidence 65]
                 [--save-folder-config] [--cull-rule JSON|@file] [--results]
                 [--overlay-dir DIR] [--no-overlay] [--no-fallback] [--no-quality] [--overlay-scores]
                 [--stack-mode representative|all] [--stack-gap S] [-v]
astro-id cull --metrics-file F [--cull-rule JSON|@file]
```

- `--paths-file`: JSON list of paths, or `{"paths": [...], "hints": {path: {"site": "lat,lon[,elev]", "time": "ISO-8601"}}}`. `--hints-file`: the hints object alone. A hint `time` is that photo's true local time (naive = read in the session timezone); a hint `site` is that photo's own position.
- Precedence (0.13.0): the table under [`astro-id.toml`](#folder-and-photo-info-files-never-in-the-repo); a session hint or the session `--site` goes to the engine as the hidden flags `--hint-time` / `--hint-site` (rank `hint`), never as `--time` / `--site`: a session site outranks the photo's XMP and EXIF GPS and gets no online elevation lookup. Tolerance, source, cull rule = flag > `astro-id.toml` > default (15 min, jpg, built-in rule).
- `--save-folder-config` writes `clock_offset`, `time_tolerance_min`, `timezone` (the ones given) into each photo folder's own `astro-id.toml` before solving (merged into the folder's own file if it has one, otherwise a new file; a parent's file is never read or copied). Event `config_saved` per file written.
- Jobs: photos are grouped per (folder, site) and solved together (stacking sequences intact); a photo with a hint time runs alone with `--time`. A RAW path is solved through its same-stem JPG and reported under the RAW path.
- stdout = JSON lines, one event per line, flushed; logs on stderr. Exit 0 when the session ran (frames may fail), 2 for a bad option (after an `error` event `{"event": "error", "error": "..."}`).

Events, `--preview`:

```json
{"event": "start", "mode": "preview", "total": 18, "session": 1}
{"event": "preview", "index": 0, "path": "...", "camera_time": "2019-11-05T09:31:59", "offset": "+2559d11h08m",
 "offset_source": "session | config | null", "true_time": "2026-11-07T20:39:59-08:00",
 "window_start": "2026-11-07T20:34:59-08:00", "window_end": "2026-11-07T20:44:59-08:00", "tolerance_min": 5,
 "time_source": "config | exif | facet", "timezone": "America/Los_Angeles",
 "tz_source": "session | config | site | system",
 "site": {"lat": 32.6, "lon": -116.3, "elev_m": 1128.8, "name": "..."},
 "site_source": "photo | session | config | none", "raw_companion": ".../DSC07610.ARW",
 "solve_source": "jpg | raw", "config": ".../astro-id.toml", "site_rule": "...", "time_rule": "...", "warnings": ["..."], "error": null}
{"event": "done", "mode": "preview", "total": 18, "errors": 0, "elapsed_s": 0.4}
```

Events, solve:

```json
{"event": "start", "mode": "solve", "total": 18, "session": 1}
{"event": "config_saved", "path": ".../astro-id.toml"}
{"event": "photo", "index": 3, "path": "...", "file": "...", "status": "solved | failed | stack-copy",
 "objects": 15, "grade": "A", "stars": 2452, "rms_px": 0.4, "solve_source": "jpg", "stack_of": null,
 "true_time": "...", "time_source": "config", "tolerance_min": 5, "best_fit_time": null, "best_fit_delta_min": null,
 "time_flag": null, "quality": {}, "overlay": "...", "error": null, "result": {}}
{"event": "done", "mode": "solve", "total": 18, "solved": 14, "stack_copies": 1, "failed": 3, "elapsed_s": 412.0,
 "time": {"tolerance_min": 5, "best_fit_frames": 0, "max_abs_delta_min": null, "suggest_tolerance_min": null,
          "outside_tolerance": 0},
 "cull": {"reference": {"fwhm_px": 5.7, "detected": 7066, "frames": 18}, "rule": {},
          "frames": {"<path>": {"decision": "review", "reasons": ["..."]}}}}
```

- `photo` events come as frames finish (a sequence's representative first); `index` = position in the input. `objects` = taggable objects at or above `--min-confidence`. `quality` = the frame's `quality` object; `result` (the full frame result) only with `--results`.
- `folder_clock` (2026-12-14, non-breaking; `astro-id solve` on a folder logs it at INFO as `folder clock: ...`; `--json` and the results file are unchanged): `null`, or one clock offset for the photos from every frame's evidence: `{"delta_min" (add to the offset the solve used), "uncertainty_min", "n" (photos), "confident", "estimates", "sources" ({body: count}), "files", "rejected" ([{file, body, delta_min}]), "text"}`, e.g. "the photos' clock looks -9.7 h +/- 0.4 h off (from 5 photos: Jupiter in 3, Moon in 2)". Evidence: clear planet fits (their own uncertainty) and Moon best fits (2 min); stack copies and photos with a set time are left out. Centre = median; an estimate beyond max(3 sigma, 3 x scaled MAD, 5 min) is rejected; the rest are averaged by inverse variance; uncertainty = max(formal, scatter / sqrt(n), 5 min, the smallest kept fit's own). `confident` = at least 2 photos; with 1 the text ends ", unconfirmed)".
- `time.suggest_tolerance_min` = ceil(max |best_fit_delta_min| + 2) when that is tighter than the tolerance used; `null` otherwise (no Moon-pinned frame).
- `astro-id cull` prints one JSON document `{"reference", "rule", "frames": {path: <cull_rank result>}, "warnings": [...]}` (a warning when the metrics mix `quality.version` values) from `{path: quality}` or `{"metrics": {...}, "solved": {...}}`; nothing is solved.

### Tolerance and solving cost

The tolerance never changes what ASTAP or the refit does (the plate solve is blind and time-free); identification samples the window at 5 points whatever its width, so cost is flat. A tighter window only sharpens time-dependent scoring: worst-case altitude over the window (horizon margin), planet/Moon position spread, and the `best_fit_outside_tolerance` flag. `--time-tolerance` / `--tolerance-min` is honoured end to end (frame `time_tolerance_min`, legend `±5 min`, CSV `tolerance_min`, session events).

## Facet sidecar commands (2026-11-11, docs only; the contract above is unchanged)

The consumer of this contract is now the sidecar in `astro_id/facet/` (it imports `astro_id.session` in process),
not an in-process Facet plugin; the plugin and its `plugins.astro_id` config block were removed, so mentions of
"the Facet plugin" above describe history. The sidecar talks to Facet only over HTTP (`facet_plugin/README.md`).

```
astro-id facet sync  [--facet-url URL] [--path-prefix P] [--category astro|''] [--tag T] [--album ID]
                     [--since YYYY-MM-DD|last] [--force] [--limit N] [--spool FILE] [--dry-run] [--json]
                     [--legacy-db PATH --facet-dir DIR] [--no-annotations] [--ledger FILE] [--path-map FACET=LOCAL]
                     [--min-confidence 65] [--offset ...] [--tolerance-min M] [--tz ZONE] [--source jpg|raw|auto]
                     [--site lat,lon[,elev]] [--overlay-dir DIR] [--no-overlay] [--no-fallback]
                     [--stack-mode representative|all] [--engine-flag FLAG ...]
astro-id facet serve [--facet-url URL] [--port N] [--no-browser] [--legacy-db PATH --facet-dir DIR] [--ledger FILE]
astro-id serve [--source local|facet] [FOLDER ...] [--port N] [--no-browser]   # local folders, no Facet
astro-id facet status [--facet-url URL] [--ledger FILE]
astro-id facet undo   [--facet-url URL] [--path-prefix P] [--dry-run] [--legacy-db PATH --facet-dir DIR]
astro-id facet adopt  --legacy-db PATH [--path-prefix P] [--dry-run]     # TEMPORARY one-time migration
```

- Credential (environment only): `FACET_EDITION_PASSWORD`, or `FACET_USERNAME` + `FACET_PASSWORD` (multi-user),
  or `FACET_TOKEN` (bearer, used as is); `FACET_URL` (default `http://127.0.0.1:5000`). Without one, nothing is
  written.
- Per photo the sidecar passes Facet's facts as session `hints`: its GPS as `site`; its capture date as `time` only
  when `date_manually_set` (a corrected date). Tags written = `plate-solved` / `plate-solve failed` + every object
  with `taggable` and `confidence >= --min-confidence`, by level, under Facet's 50-tag cap (other tags first).
- `sync --json` prints the session events (above) plus `{"event": "sync_start", ...}`, one
  `{"event": "written", "path", "status", "add", "remove", "kept", "skipped", "dropped", "annotation"}` per photo and
  `{"event": "sync_done", ...}`. Exit 0 when the run completed, 2 for a usage, login or connection error.
- Ledger (`%LOCALAPPDATA%\astro-id\facet-ledger.sqlite`, `$XDG_DATA_HOME/astro-id/` elsewhere, or
  `$ASTRO_ID_LEDGER`): per Facet URL and photo path the tags astro-id added, the annotation payload hash and how it
  was stored, the last status and the Facet version; plus the `--since last` watermark (newest Facet capture date
  seen). A re-run removes only ledger tags; a tag someone else put on the photo is never claimed or removed.
  1.0.1 (GitHub #42, non-breaking): `intents` (schema 4) holds what a save is about to write, committed before each
  `add_tags` and each sky-label write; the next save or undo takes back a pending tag only if Facet now holds it,
  so a save stopped half way is finished or undone cleanly.
- `facet undo` (1.0.1, GitHub #41): runs the panel's undo (`sync.undo`): one JSON line per photo (its report plus
  `remove`, the tags removed, and `annotation`, `deleted` or `none`), then one summary line (`photos`,
  `object_tags`, `status_tags`, `sky_labels`, `not_removed`, `errors`, `recorded`). Exit 0; per-photo errors are in
  the lines.

## Facet add-on (2026-11-11, PLUGIN_BOUNDARY.md v0.2; the engine contract above is unchanged)

astro-id is the first Facet add-on. The boundary spec is the contract; this section records astro-id's side of it.

```
astro-id facet install   --facet-data DIR [--supervisor [--uv PATH] [--project DIR] [--older-facet]] [--capture-write]   # writes DIR/addons/astro-id/addon.json only
astro-id facet uninstall --facet-data DIR                               # deletes it (and the empty folder)
astro-id facet serve --addon [--ledger FILE] [--no-annotations] [--path-map FACET=LOCAL]   # started by Facet
```

**Manifest** (spec §4; `argv[0]` and `--project` are absolute, resolved at install time):

```json
{"id": "astro-id", "name": "Astro", "version": "<package version>", "icon": "star", "facet_api": 1,
 "start": {"argv": ["<abs>/uv.exe", "run", "--project", "<abs>/astro-id", "astro-id", "facet", "serve", "--addon"],
           "port": "auto", "health": "/health"},
 "ui": {"path": "/ui/"},
 "slots": ["sidebar", "import_hook"],
 "permissions": ["photos.read", "tags.write", "annotations.write", "gps.write"]}
```

**Process (spec §5):**

- Environment in: `FACET_URL`, `FACET_TOKEN`, `FACET_ADDON_ID`, `FACET_LAUNCH_SECRET` (>= 16 chars), optional
  `FACET_PORT`. Missing URL / id / secret = exit 2. `--legacy-db` is refused in add-on mode.
- Credential: `addon_credentials(id)` in `astro_id/facet/client.py`. `FACET_TOKEN` is used as the bearer as is.
  TEMPORARY (fork prototype, spec §5): without it, a password from `$ASTRO_ID_ADDON_ENV` or
  `%LOCALAPPDATA%\astro-id\addon-credentials.env`, then the process env; otherwise read-only. The sidebar shows which.
- Binds `127.0.0.1:0` (or `FACET_PORT`) and writes exactly one stdout line, `FACET_ADDON_PORT=<n>\n`, flushed,
  before it contacts Facet. All logging goes to stderr.
- `GET /health?c=<1..512 chars>` (no launch header needed) -> `{"addon": FACET_ADDON_ID, "ack": hex
  HMAC-SHA256(FACET_LAUNCH_SECRET, c)}`; no `c` -> 400.
- Every other request needs `X-Facet-Launch == FACET_LAUNCH_SECRET` (constant-time) -> else 403. Host must be
  loopback (403). The path is decoded once and refused (400) on `..` / `.` segments, `\`, NUL or an empty segment.
- Routes: `GET /ui` -> 308 `Location: ui/` (relative); `GET /ui/` the page (bridge script inlined);
  `GET|POST /ui/api/<name>` the page's API; `OPTIONS` -> 204; PUT/DELETE/PATCH -> 405; anything else 404.
  `X-Forwarded-Prefix` matching `/addons/<id>` is recorded (shown in `api/state` as `mount`); all URLs are relative,
  so nothing depends on it.
- Response headers: `Cache-Control: no-store`, `nosniff`, `Referrer-Policy: no-referrer`, a CSP equal to the
  proxy's (`sandbox allow-scripts; default-src 'none'; ...`). Never `Set-Cookie`; no cookie is read.
- Files: the add-on writes nothing beside the photos. A folder's setup (`astro-id.toml`, with per-photo values under `[photos]`) and the solve report
  (`astro-id-report.csv`) go to `<ledger folder>/folders/<folder name>-<hash>/` (with `folder.txt` naming the
  folder); an `astro-id.toml` or `astro-id.json` already beside the photos is read when that entry has none, never written. Only
  Export writes files near the photos (labeled copies in `<folder>-annotated`, on request).
- Lifetime: the add-on exits when uv (the process Facet spawned) or Facet ends (`astro_id/facet/lifeline.py`;
  on Windows terminating uv.exe does not end its children). POSIX: `killpg` from Facet, plus a `getppid` check.

**Page API (`/ui/api/...`, JSON; the standalone page uses the same names under `/`, with its access cookie):** `state`, `albums`,
`job?after=N` (GET); `photos` (manual loader), `scope`, `gps`, `preview`, `save-config`, `solve`, `recull`,
`review-tags` (POST); `thumb?path=&size=` (GET, image bytes).

- `POST scope` maps the bridge scope to the step-1 photo set:
  - `{"kind": "import", "run_id": "<[A-Za-z0-9_.:-]{1,128}>", "category": "astro"|""}` ->
    `GET /api/photos?scan_run=<run_id>[&category=...]` (all frames);
  - `{"kind": "view", "query": "<query string <= 2 KB>" | {key: value}}` -> `GET /api/photos` with that query minus
    `page`, `per_page`, `sort`, `dir`, `nonce` and the `hide_*` / `collapse_stacks` toggles (astro-id wants every
    frame, in capture order);
  - `{"kind": "selection", "paths": [<= 500]}` -> `GET /api/photo` per path (unknown paths dropped).
  - At most 2000 photos. Returns the step-1 listing plus `scope`.
- `GET thumb` serves Facet's `GET /thumbnail?path=&size=` (size 16..640) for a photo in the current set only (404
  otherwise), fetched with the add-on token.

**Writes:** tags via `POST /api/photos/batch_manual_tags` / `DELETE /api/photo/manual_tags` + the ledger.
`POST /api/photos/plugin_tags` is feature-detected first (an empty-body probe; 422 = present); while its body is
not pinned in the spec, a present route only produces a sidebar note. Annotations via `PUT /api/photo/annotations`
when the probe answers 422 (with an add-on token a 403 means "not granted" and counts as absent), else skipped with
a sidebar note. GPS via `PUT /api/photo/gps`. Never the cull or reject flags.

**Bridge (spec §8, `astro_id/facet/static/bridge.js`):** the nonce comes from `?nonce=` (8..256 chars of
`[A-Za-z0-9_.~-]`), lives in memory only and goes out as `X-Addon-Nonce` on every fetch (`credentials: "omit"`,
relative URLs only). On load the panel posts `{type: "ready", v: 1, nonce}` to `window.parent` (target `"*"`). It
accepts only `{type: "context", v: 1, nonce}` from `window.parent` with that nonce and keeps `route`, `album_id`,
`photo`, `selection` (<= 500), `scope` and `theme`. `theme` (`"dark"` or `"light"`) is optional: Facet may send it in the context, or alone as `{type: "theme", v: 1, nonce, theme}`; the panel then sets `data-theme` on its root and its colors follow, otherwise it follows `prefers-color-scheme`. The first context loads step 1; a later context with a different scope
only offers "Load the new photos", so a session in progress is never wiped. Panel -> host:
`show_photos {paths}`, `open_photo {path}`, `refresh {paths}` (after GPS, solve writes and review tags), `close`;
each carries `v: 1` and the nonce. No storage, cookies, popups, downloads, form submits or modal dialogs.

## CLI gaps closed (2026-11-15, non-breaking; the contract number stays 1)

### Results file

`astro-id solve` writes `astro-id-results.json` beside `astro-id-report.csv` (in `<folder>-annotated`, or `--overlay-dir`; never next to the photos): `{"contract": 1, "results": [<frame>, ...]}`, exactly the document `--json` prints, one entry per frame. Like the CSV it is merged across runs: a run replaces only the entries of the files it solved and keeps the others (sorted by `file`). `--no-results-file` turns it off. The log line `results: <path>` follows `report: <path>`. `astro-id session` and the Facet sidecar / add-on call the engine in process and never write it (they get the same data as events); nothing new appears in their output folders.

### Frame `warnings`

Every frame result gains `warnings`: a list of strings (empty when there is nothing to say). Consumers must ignore unknown fields as before. Each distinct message is also logged once per run on stderr.

- `no clock offset configured: ...`: `time_source` is `"exif"`, so the EXIF time is used as is and Sun, Moon and planets are held (0.12.16; before: capped at candidate).
- `no site (position): ...`: see the next section.
- `no EXIF DateTimeOriginal: ...`: the current clock time is used (see below), unless the planets give the date (`date found from ...`, see `date_fit`).
- `this frame's sky was below the horizon at the recorded time (<time>, field centre <alt> deg): ...`: see `time_hint`.
- `<Planet> sits where it was about N h earlier|later than the photo's clock says: ...` / `<Planet> was placed on its disc in the photo: the camera clock or its time zone looks about N h off ...`: see `planet_fit` (`outside`, `applied`).
- `narrow field: the plate solution was checked against only N catalog stars (grade C)`: a telephoto or telescope field Hipparcos is too sparse for (B-E4).

### Frame `time_hint` (2026-11-15, non-breaking)

`null` (always for a photo with only an edit time), or `{"code": "sky_below_horizon", "time": "<ISO time used>", "field_alt_deg": -47.2, "stars_below_fraction": 1.0}`
when a site is known and the frame's own solved stars were below the horizon at the time used: 25% or more of the
stars the fit matched are below -2 deg at every sampled time (fewer than 3 matched stars: the field centre below
-10 deg). The clock (or the site) is wrong for that frame. Effects: a `warnings` entry; no horizon check at all
(stars, constellations, asterisms and deep-sky objects keep exactly the confidence they get with no site); the Sun,
Moon and planets are held (0.12.16; before: capped at 64) even with a configured offset. The session `photo` event carries it too, and the
add-on's `time_fit` (job `done`) adds `sky_below` (count) and `sky_below_files`.

**Horizon rule (all frames).** Objects placed by the plate solve are never dropped or lowered because of a time that
is not confirmed: the horizon check runs only with a confirmed time (`time_source` `config` or `facet`), a site, and
no `time_hint`. Even then a star the fit matched is never dropped or lowered (it is in the photo); unmatched catalog
objects below the horizon are dropped (behind the ground) and those within 3 deg of it lowered, and bodies below it
are dropped. `alt_min_deg` (CSV) is empty when the horizon is not checked.

### Sun, Moon and planets: what happens without a trustworthy time or a site (verified in `identify.py`, `config.py`)

- **No clock offset** (no `--offset`, no `clock_offset` in `astro-id.toml` or the photo's own file, no per-photo `time`, no `--time`; `time_source` `"exif"`): Sun, Moon and planets are still identified, at the raw EXIF time, without a horizon check, and are held: `held: "clock"`, `taggable: false`, their `confidence` still their visibility (0.12.16; before, a cap at 64). A body with no source at its predicted spot has its detectability halved and scores 50 at most, which is what a wrong clock usually gives. They stay in the JSON, the CSV and the labeled JPG (drawn gray) and never become object tags. Any `clock_offset` key counts as configured, even a blank one ("the camera clock is right"), and then the hold is lifted. `--time` (`time_source` `"facet"`) also lifts it. The photo lifts it too: a bright planet on its own source (B-G4), or a body placed by a clock fit or a date fit.
- **No EXIF capture time and no `--time`**: the frame is solved and the same bodies are computed for the current clock time of the machine (they are not dropped), held (`held: "clock"`, `taggable: false`; before 0.12.16, the candidate cap) and with no horizon check, whatever `clock_offset` the folder states (0.12.12, ISSUES B-E6: before, a stated offset made the machine clock count as confirmed). A clear planet fit may overrule that clock, as it does an EXIF clock. Both a `warnings` entry and `error` say so.
- **No site** (no `--site`, no `site` in `astro-id.toml`, no per-photo site, XMP or EXIF GPS, no per-photo position from Facet): the bodies are computed from the geocentre, so the Moon can be up to about 1 degree off, and no altitude or horizon check is made (a body below the horizon is not ruled out; the horizon margin counts as 1). Since 0.12.16 this is plate accuracy only: the Moon's parallax is added to its `position_err_px`, and no confidence is capped (before: planets and the Sun at 79, the Moon at 70). The `no site (position)` warning says the positions come from the geocentre. Stars, constellations, asterisms and deep-sky objects are unaffected. With a site (`--site`, `astro-id.json`, or the per-photo position the Facet add-on passes) the bodies are computed from it and checked against the horizon.
- **No default site is ever assumed or written** (changed: the old Tierra del Sol suggestion is gone). `astro-id site <folder>` suggests, in order: the folder's own saved site, then the site this user last saved on this machine (`last_site.json` in the per-user data folder, `ASTRO_ID_DATA` or `%LOCALAPPDATA%\astro-id\data`, written only after a confirmed save), else nothing: the coordinates prompt then requires coordinates or a Maps URL and Enter alone saves nothing. The map opens on a neutral world view when no site is known.
- The timezone is separate: with no site and no `timezone` it falls back to the system zone.

### Exit codes (read from the code that returns them)

Every subcommand also exits 2 when the command line itself cannot be parsed. The same table is printed in each command's `--help`.

| Command | Exit | Meaning |
|---|---|---|
| `astro-id solve` | 0 | the run completed (frames that did not solve are in the report, not an error) |
| `astro-id solve` | 2 | usage error: target not found, a bad flag value, or no images in the folder |
| `astro-id label` | 0 | labeled (or every photo already had its output) |
| `astro-id label` | 1 | nothing labeled (no photo solved) |
| `astro-id label` | 2 | setup or usage problem: target not found, a bad option, no photos, or ASTAP not found |
| `astro-id check` | 0 | all required checks passed |
| `astro-id check` | 1 | a required check failed (marked with x) |
| `astro-id site` | 0 | saved |
| `astro-id site` | 1 | not saved (you answered no at the Save? prompt) |
| `astro-id site` | 2 | the folder does not exist |
| `astro-id setup` | 0 | reference data is ready and ASTAP was found |
| `astro-id setup` | 3 | ASTAP was not found (set ASTAP_PATH) or a reference dataset is not ok |
| `astro-id session` | 0 | the session ran (frames may have failed; see the events) |
| `astro-id session` | 2 | a bad option or no photos (after an error event on stdout) |
| `astro-id cull` | 0 | verdicts printed |
| `astro-id cull` | 2 | bad metrics file or cull rule |
| `astro-id moon` | 0 | a Moon disc was found in at least one photo |
| `astro-id moon` | 1 | no Moon disc found in any photo |
| `astro-id moon` | 2 | usage error: target not found, no photos, or a bad --time/--site |
| `astro-id serve` | 0 | stopped normally (Ctrl+C) |
| `astro-id serve` | 2 | a FOLDER that does not exist or a bad option; with --source facet, a missing environment or a connection error |
| `astro-id facet sync` | 0 | the run completed |
| `astro-id facet sync` | 2 | usage, login or connection error |
| `astro-id facet status` | 0 | ledger printed |
| `astro-id facet status` | 2 | usage, login or connection error |
| `astro-id facet undo` | 0 | done (or dry run) |
| `astro-id facet undo` | 2 | usage, login or connection error |
| `astro-id facet adopt` | 0 | done (or dry run) |
| `astro-id facet adopt` | 2 | usage, login or connection error |
| `astro-id facet serve` | 0 | stopped normally (Ctrl+C, or Facet ended) |
| `astro-id facet serve` | 2 | missing or bad environment / connection error |
| `astro-id facet install` | 0 | manifest written |
| `astro-id facet install` | 2 | Facet data folder not found; with --supervisor also uv not found or a bad --project |
| `astro-id facet uninstall` | 0 | manifest removed (or there was none) |
| `astro-id facet uninstall` | 2 | Facet data folder not found |

### `facet install`

1.0.1 (GitHub #44): by default the manifest is a stock Facet's (master with #714): `id`, `name`, `version`, `facet_api` and `permissions` (`photos.read`, `tags.write`, `annotations.write`, `gps.write`; `capture.write` too with `--capture-write`), and stderr says to mint an add-on token and run `facet sync` with it. `--supervisor` (a Facet build with the add-on supervisor, Facet #505) adds `icon`, `start` (absolute uv and checkout), `ui`, `slots` and `network`; with it, `network` is left out under `--older-facet`, and since whether a Facet accepts it cannot be known offline the command prints one line on stderr: `If Facet refuses the add-on, run again with --older-facet`.

Stock Facet master with #714 (1.0.1, GitHub #40, #41, #43): `gps.write` is the tool `set_location` (folder or album as `filters` with every frame, `expected_count` from `search_photos` `photo_total`, `only_missing` = not overwrite, a dry run then the real run with its `confirm`); `set_gps` is still used when Facet does not list `set_location`. `add_tags` / `remove_tags` go one call per photo with all its tags (at most 10 tags per call; photos with the same set share one). Facet allows an add-on token 30 writes a minute: `rate_limited` is waited out (Facet's `retry_after_s`, at most 60 s each, 600 s per call). The Facet version comes from `status`, else from `GET /api/config` sent without the token.

## Standalone serve (2026-11-18, non-breaking; the contract number stays 1)

`astro-id serve [--source local|facet] [FOLDER ...]` serves the same panel page and `/api/...` routes (address `http://127.0.0.1:<port>/`, access by an HttpOnly SameSite=Strict cookie set on a typed visit) as `astro-id facet serve`, over a photo source (`astro_id/sources/base.py`) instead of a Facet. `state.source` is `{kind, name, features, roots, start}`; `state.facet` stays for old pages.
Routes only a source that owns folders answers (404 otherwise): `api/pick` (list sub folders and a photo count for the shown folder; never grants; the page stopped using it on 2026-11-20), `api/pick/native` (open the system folder window, then grant and load the choice), `api/pick/use` (grant and load a folder), `api/local/albums` (create, add, remove, rename, load), `api/local/sites` (saved locations: GET the list, POST `{action: "remove", name}`; a confirmed `api/location` adds the named site, and for an album also stores it in the album's setup), `api/recent`, `api/recent/load`. `api/location {scope: {folder}, remove: true}` (2026-12-22, #21) removes that folder's saved site (the `site` of its `astro-id.toml`) and answers `{scope, removed, written}`; nothing else changes (other settings, the photos' own GPS, the saved locations list). The Facet add-on refuses it (400): there the site is each photo's GPS in Facet, which `batch_gps` sets but cannot clear. Local photo rows carry `photo_gps` (EXIF GPS, `[lat, lon]` or `[lat, lon, elev]`) only when the photo has one; it is never the solve's site. Reads and writes stay inside folders granted by a command-line FOLDER or an explicit action in the page. Sky labels and tags are stored as `<photo file name>.astro-id.json` ([ANNOTATIONS](ANNOTATIONS.md#local-sidecar-standalone-mode-2026-11-18)). Exit codes: 0 normal stop, 2 bad folder or option.

- Writes on a folder no longer open (2026-12-23, GitHub #31, non-breaking): a write route (`api/solve`, `api/save-config`, `api/save`, `api/undo`, `api/export`, `api/review-tags`, `api/photo-info`, ...) sent while the server holds no folder (after a restart, before the page loads one) whose `paths` or `path` names a photo outside the folders granted to the source answers 409 `{"error": <words asking for F5>, "reload": true}` and starts and changes nothing. Grants are kept in memory, so after a restart only the command-line folders are granted until the page loads its folder again. With a folder held, the answers are as before (409 `behind`, or 403 outside the chosen folders).
- Undo on a local folder (2026-12-23, GitHub #32, non-breaking): `api/undo {paths}` removes every tag and the astro-id sky labels in each photo's `<photo>.astro-id.json`, whichever run wrote them (the file is astro-id's own), photos this ledger never recorded included; the counts in the answer are what was removed. Facet mode is unchanged: only what the ledger (and model D's own summary tags) say astro-id wrote.

## Solve speed (2026-12-15, 0.12.0, non-breaking; the contract number stays 1)

- New flag `astro-id solve --solve-mode full|fast|coarse_fine` (`coarse-fine` is accepted too); also `astro-id.json`
  `solve_mode` and the session/panel setup key `solve_mode`. Default `full` (the results before 0.12.0). The frame
  result shape is unchanged; `fast` and `coarse_fine` can change `stars`, `rms_px`, the objects and their scores
  (measured in [REFERENCE](docs/REFERENCE.md#solve-speed-solve_mode)).

## Folder info and per-photo notes (2026-12-20, 0.13.0, non-breaking; the contract number stays 1)

- The folder setup file is `astro-id.toml`; `astro-id.json` is still read and becomes `.bak` on the first save
  (section [`astro-id.toml`](#folder-and-photo-info-files-never-in-the-repo)).
- New per-photo file `<photo>.astro-id.toml`; XMP sidecars read; one precedence rule.
- Frame result gains `time_rule`, `site_rule` (values in the table above) and `notes` (the photo's own notes, from its file or its
  `[photos]` entry; absent when none). The time step's `data` gains `exif_raw`, `time_rule`,
  `photo_offset`; the site step's `data` gains `site_rule`.
- Hidden `astro-id solve` flags `--hint-time ISO` and `--hint-site lat,lon[,elev]` (used by `astro-id session`).
- Panel API: rows carry `info` (`{time: {rule, time | clock_offset}, site: {rule, lat, lon, elev_m}, notes: {rule,
  text}, timezone, camera_time, problem, xmp: {file, time, gps, notes}}`) and `site_rule`; `gps_source` gains `note`
  (set for this photo) and `xmp`. `api/folder-config` gains `notes`, `photos`, `problem`; `api/save-config` takes
  `notes`. New `POST api/photo-info` `{path, notes?, time?, clock_offset?, timezone?, site?: {lat, lon, elev_m?},
  clear?: [keys]}` -> `{file, info}`: standalone writes the photo's own file (with `camera_time`; removed when it
  holds nothing else), add-on mode the `[photos."name"]` entry of the folder's data-home file; 409 when that file
  does not parse.
- In standalone the page sends no site or time hints: the engine reads EXIF GPS, XMP and both files itself, so the
  CLI and the page give the same result. Facet mode keeps Facet's corrected date and GPS as hints.
