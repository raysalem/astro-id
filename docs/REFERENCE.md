# astro-id reference

The detail behind the [README](../README.md): every command, option and rule. For a guided walk-through see the
[user guide](GUIDE.md); for the machine formats see [CONTRACT.md](../CONTRACT.md) (JSON output, session events, Facet
add-on wiring) and [ANNOTATIONS.md](../ANNOTATIONS.md) (the overlay payload). Minimum versions are in
[REQUIREMENTS.md](REQUIREMENTS.md).

**Contents:** [ASTAP and reference data](#astap-and-reference-data) ·
[Command-line usage](#command-line-usage) · [astro-id.toml](#per-folder-settings-astro-idtoml) ·
[Time and tolerance](#time-and-tolerance) · [Annotations payload](#annotations-payload-for-the-facet-viewer) ·
[Quality and culling](#quality-metrics-and-culling) · [Astro session](#astro-session-astro-id-session) ·
[RAW as solver input](#raw-as-the-solver-input-solve_source) · [Solve speed](#solve-speed-solve_mode) · [All options](#all-options) ·
[Facet sidecar](#facet-sidecar-astro-id-facet-) · [Facet add-on](#facet-add-on-sidebar-inside-facet) ·
[How it solves](#how-it-solves) · [Confidence scale](#confidence-scale) ·
[Tag hierarchy and tag policy](#tag-hierarchy-and-tag-policy) · [Stacking sequences](#stacking-sequences) ·
[Moon features](#moon-features-astro-id-moon) · [astrometry.net fallback](#optional-fallback-astrometrynet)

## ASTAP and reference data

astro-id uses the [ASTAP](https://www.hnsky.org/astap.htm) command-line solver (MPL-2.0, by Han Kleijn) and its
star databases. **W08** covers fields of roughly 20 degrees and up (wide-angle lenses). For telephoto frames (field
under ~20 degrees, e.g. 85-200 mm on full frame) also install **D50**. Install steps per platform are in the
[user guide](GUIDE.md#install-astap-and-its-star-database).

astro-id finds ASTAP through the `ASTAP_PATH` environment variable (the executable or its folder), then
`%LOCALAPPDATA%\astap`, `%ProgramFiles%\astap` and `%ProgramFiles(x86)%\astap` (Windows), then `astap_cli` or
`astap` on `PATH`, then `/opt/astap` (where the Linux packages install). The star database is taken from `ASTAP_DB`
or the folder of the executable (a database is present when its `*_0101.*` file is there). On macOS set both:
`ASTAP_PATH=/Applications/ASTAP.app/Contents/MacOS/astap` and `ASTAP_DB=/usr/local/opt/astap`.

`uv run astro-id setup` downloads the reference catalogs and reports the ASTAP path and databases (exit 3 when ASTAP
or a dataset is missing); `uv run astro-id check` compares the whole setup with the stated minimums
([REQUIREMENTS.md](REQUIREMENTS.md)) and exits 0 when every required check passes. The catalogs are cached in
`%LOCALAPPDATA%\astro-id\data` on Windows and `~/.cache/astro-id/data` elsewhere (override with `ASTRO_ID_DATA`).
Each file is checked when it arrives and when it is read; a damaged one is downloaded again.
Sources and licenses: [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## Command-line usage

```powershell
uv run astro-id solve <file-or-folder> [--min-confidence 65] [--offset +2559d11h08m]
                     [--time-tolerance 15m] [--site lat,lon[,elev_m]]
                     [--overlay-dir DIR] [--json] [--no-overlay] [--no-fallback] [--no-results-file] [-v]
                     [--tag-levels 1,2,3,4] [--star-mag-limit M] [--max-catalog-mag 6.0]
                     [--tag-style plain|kind] [--stack-mode representative|all] [--stack-gap 120]
                     [--solve-source jpg|raw|auto] [--solve-mode full|fast|coarse_fine] [--overlay-scores]
uv run astro-id label <photo-or-folder> [--out labeled|sidecar|both] [--to DIR]   # the simplest way
uv run astro-id site <folder>     # pick the observing site on Google Maps -> astro-id.toml
uv run astro-id setup             # download data, check ASTAP
uv run astro-id check             # check the minimum requirements (--facet URL, --offline, --json)
uv run astro-id --offline solve <file-or-folder>   # never use the internet in this run
uv run astro-id --version         # the version id, the same as the page header (for tickets)
```

`astro-id label` ([guide](GUIDE.md#the-simplest-way-labeled-copies)) writes `<name>_astro.jpg` next to each photo (or `--to DIR`), or with
`--out sidecar` a `<name>.astro.json`; `astro-label.cmd` (drag and drop, Windows) and `astro-label.sh` wrap it.
Exit codes of every command: [CONTRACT.md](../CONTRACT.md#exit-codes-read-from-the-code-that-returns-them).

**Offline.** `ASTRO_ID_OFFLINE=1`, or `--offline` before the command, blocks everything that uses the internet: the
catalogue downloads, the upload to nova.astrometry.net and the place lookup (there is no elevation lookup, 0.15.1). (`0`, `false`, `no`, `off`
or empty = not offline.) A catalogue file that is missing is named in the error: run `astro-id setup` once with the
internet on. A Facet library and the `astro-id serve` page are not affected. `astro-id check --offline`, after the
command, skips only the internet check, as before.

**Values that start with a minus** work with a space and with `=`: `--site -33.8,151` and `--site=-33.8,151`,
`--offset -1h` and `--offset=-1h`. The same holds for `--time` and `--north-angle`.

- A folder is scanned for JPG/JPEG/TIF/PNG and RAW. A RAW file is replaced by its same-stem JPG when
  there is one (RAW+JPG pairs count once); a lone RAW is decoded.
- Overlay labels are plain names ("Uranus"); `--overlay-scores` adds the confidence ("Uranus 100"). The legend keeps
  the tier colour key. The live, filterable overlay is drawn by the Facet viewer from the `annotations` payload
  (see below); the JPG is the static copy.
- Overlays (`<stem>_astro.jpg`, 3000 px wide), `astro-id-report.csv` and `astro-id-results.json` (the `--json`
  document, merged across runs per file; `--no-results-file` skips it) go to `--overlay-dir`, default the sibling
  folder `<folder>-annotated`. Originals are never written to. Facet add-on and sidecar runs do not write the
  results file; the add-on writes its report to its own data folder (see `astro-id.toml` below), never in
  `<folder>-annotated`.
- `--json` prints one document `{"contract": 1, "results": [...]}` to stdout (see [CONTRACT.md](../CONTRACT.md));
  logs go to stderr. Each frame carries `warnings` (no clock offset, no site, no EXIF time). Exit code is 0 when
  the run completed, even if some frames did not solve.

### Per-folder settings: `astro-id.toml`

One optional, plain-text TOML file per folder (`[folder]`: `notes`, `site`, `timezone`, `clock_offset`,
`clock_camera`; `[settings]`: the page's choices; `[photos."name"]`: one photo's own `time`, `clock_offset`,
`timezone`, `site`, `notes`), and one optional `<photo>.astro-id.toml` per photo beside it (the same per-photo keys
plus `camera_time`, a copy of the camera's time). Examples of both, and the one rule for which time and site are
used, are in the [user guide](GUIDE.md#remember-it-one-file-per-folder-one-file-per-photo) and
[CONTRACT](../CONTRACT.md#folder-and-photo-info-files-never-in-the-repo).
An XMP sidecar (`<photo>.JPG.xmp`, `<photo>.xmp`) is read for its capture time, GPS and description, never written. A Facet-exported sidecar (`facet:DateState`, `facet:CameraDateTimeOriginal`, `facet:TimeCorrection` / `facet:TimeCorrectionSeconds`) gives the corrected time, trusted only while it still equals the camera time plus the correction, and keeps the camera time for display. `photoshop:DateCreated` is a lower fallback, read only in a Facet-written sidecar and only as a full date and time that is not midnight (0.13.2: a date alone is never a capture time). Folder setting `share_site = true` (default off; the Folder info checkbox "Send the site's coordinates with the labels", 0.15.1) puts the position into the `capture` block sent to Facet (CONTRACT "capture"). `timezone` takes an IANA name, `UTC` or a fixed offset (`+02:00`). `astro-id facet install --capture-write` adds Facet's `capture.write` permission (PLUGIN_BOUNDARY v0.6.12) so "Set for this photo" writes the time and position to Facet; leave it off for a Facet without it (an unknown permission refuses the manifest).
A folder with only an older `astro-id.json` is read as before; the first save writes `astro-id.toml` and renames
the JSON to `astro-id.json.bak`. A file that does not parse is never overwritten.

Only the `astro-id.toml` in each photo's own folder applies (parent folders are never searched); command-line flags
override it (and a photo's own file overrides it for that photo). Loading a folder lists only the photos directly in it, never its subfolders.
The Facet add-on (`facet serve --addon`) keeps this file in its own data folder instead, never beside the photos:
`<ledger folder>/folders/<folder name>-<hash>/astro-id.toml` (one photo's own values go under its `[photos]`) (the ledger folder is `%LOCALAPPDATA%\astro-id\` by
default, or the folder of `--ledger` / `$ASTRO_ID_LEDGER`), with `folder.txt` naming the photo folder and the
solve's `astro-id-report.csv` beside it. An `astro-id.toml` or `astro-id.json` already beside the photos is still read by the add-on
when its own entry has none, and is never changed.
`clock_offset` is added to EXIF `DateTimeOriginal` (camera local time) to get the true local time in
`timezone` (system zone when absent). With `clock_camera` set, it is added only to photos from that camera (matched on
EXIF Make + Model, case ignored); a photo from another camera, or one that names no camera, keeps its EXIF time as is
(time source `exif`, Sun, Moon and planets held) and its time step says why (`clock_note`: `camera_match`,
`other_camera`, `camera_unknown`). A zero offset (`+00m` or empty) shifts nothing, so `clock_camera` has no
effect with it: every photo keeps the folder-wide "clock right". Offsets read like `+2559d11h08m`, `-1h30m`, `90m` or `2559d 11:08`.

`astro-id site <folder>` opens Google Maps in Chrome at the folder's site (a neutral world view when none is
known), asks you to paste
`lat, lon` (right-click the spot in Maps and click the first line to copy it) or a Maps URL, asks for the
elevation in metres (optional: blank = unknown, never looked up online; 0.15.1), asks for a name, confirms, and
writes/merges `astro-id.toml` (keeping any clock offset, tolerance and timezone already there). The suggested
site is the folder's own, else the last site saved on this machine (`last_site.json` in the data folder, written
only after a confirmed save); with neither it suggests nothing and asks for coordinates. No default site is ever
assumed or written.

### Time and tolerance

Camera clocks drift. Every time-dependent check (planet and Moon positions, above-horizon, horizon
margin) is evaluated across `[t - tolerance, t + tolerance]` and the **worst case** is scored.
The horizon is checked only when the time is confirmed (an offset, even `+0m`, `--time` or a Facet-corrected date),
a site is known and the photo agrees: a solved frame is its own proof that the stars the fit matched were up, so if
25% or more of them are more than 2 deg below the horizon at every sampled time (fewer than 3 matched: the field
centre below -10 deg), the clock or the site is wrong. Then the frame gets a `warnings` entry ("this frame's sky
was below the horizon at the recorded time ...") and `time_hint` (`code` `sky_below_horizon`, `time`,
`field_alt_deg`, `stars_below_fraction`), no horizon check is made, and the Sun, Moon and planets are held
(`held: "clock"`, not taggable). A star the fit matched is never dropped or lowered by the horizon; with a trusted time the check still
rules out unmatched catalog objects below the horizon (behind the ground) and lowers them within 3 deg of it. When the
Moon is found in the frame its position pins the time (it moves ~0.5 deg per hour against the stars):
`best_fit_time` is reported and `time_flag` is set if it falls outside the tolerance. Without a clock
offset (`--offset`, or a `clock_offset` key in `astro-id.toml` or the photo's own file, even `0`) or a true time
(`--time`, a photo's own `time`, an XMP time other than the camera's, or a date corrected in Facet), EXIF time is used as-is (`time_source: "exif"`) and the Sun, Moon and planets are held (`held: "clock"`,
`taggable: false`): shown with their confidence, drawn gray, never tagged, unless the photo shows a bright planet on
its own source or a clock or date fit placed it. They are still identified, never dropped. Without a site (no
`--site`, no `site` in `astro-id.toml`, no per-photo site, XMP or photo GPS, no per-photo position from Facet) the bodies are computed from the geocentre
with no horizon check; the Moon's error (up to about 1 deg) is in its `position_err_px`. Neither lowers a confidence
since 0.12.16: they are plate accuracy, not visibility ([Confidence scale](#confidence-scale)). Stars,
constellations and deep-sky objects are unaffected by either. A body predicted in the frame with no source at that
spot has its detectability halved, so it scores 50 at most (with a wrong clock, the usual case).

## Annotations payload (for the Facet viewer)

Every solved frame result carries `annotations` (null when unsolved): the overlay as data, in the format fixed in
`ANNOTATIONS.md`. All objects at all levels are in it (planets, Moon, Sun, Messier/NGC/IC, asterisms, constellations,
named stars to magnitude 6.5) with their confidence and magnitude, so the viewer filters live by confidence, group
and magnitude without re-solving. Constellation and asterism stick figures are `lines` items: each segment is
sampled along the sky great circle (about every 1.5 degrees), projected through the SIP-corrected solution so it
bends with the lens, clipped to the frame, in full-resolution pixels rounded to 0.1 px. `member_of` is the id of
the group item a star belongs to. The payload stays under 500 KB (lowest-confidence items are dropped first if not).
The legend reads like `2026-11-07 21:57 PST +-15 min . ASTAP grade A . 2452 stars`.

**Label placement.** Every renderer (the labelled copy, Export, `astro-id moon`) and the payload place labels with
one routine (`astro_id/core/labels.py`): planets first, then constellation and asterism names, then the rest by
confidence. A label tries right of its marker, left, above, below, the diagonals, then a little further out; it
must stay inside the image and touch no other label, marker or the legend box, so near an edge the text goes inward
(on the right edge: text, then circle). A constellation name starts at its figure's centre and slides along the
figure. When nothing fits, a shorter form is tried (`M45`, `NGC 869`, `M. Nectaris`), else the label is left off and
only the marker drawn. The payload records this as `label_at`, `label_hidden` and `label_text`
([ANNOTATIONS.md](../ANNOTATIONS.md)).

## Quality metrics and culling

Every frame result carries `quality` (CONTRACT.md v1.1): detected and matched star counts, focus as the median
half-flux diameter of isolated unsaturated stars (`fwhm_px`, full-resolution px; equals the FWHM for a sharp star
and measures the disc of a defocused one), trailing as the elongation (major/minor axis) of the direction the
stars share, sky background and noise, and an A/B/C quality grade. Stars are detected at three smoothing scales:
a sharp frame is measured at the finest, a badly defocused one on whole discs, not fragments. `--no-quality` skips it
(about 5-15 s per 61 MP frame, mostly JPEG decoding).

Detection works at the solve's scale (the frame's own pixels below a 6000 px long edge, half size above) after
subtracting a background mesh interpolated from its cell centres, so the steep sky gradient of a twilight frame is
not taken for noise. Size and shape prefer clean stars (peak at least 30x the local noise). When the finest
well-supported scale finds compact stars the frame is sharp and that scale is used, so Milky Way clumps found at a
coarse scale cannot read as defocus; otherwise the scale whose kernel best fits the stars wins. Elongation counts
only the direction the stars share, per region of a 3 x 3 grid: trailing and wind shake have one; the grain of a noisy
frame does not. The grade and the `stars` check count max(detected, matched), so a frame the plate solve matched
hundreds of stars in is never "too few stars". Twilight frames still hold fewer stars than dark ones: in a mixed
session they can be `review` for stars (the reason says so), never `reject` when they solved well. Metrics carry
`version` 2; re-culling a session that mixes versions warns that the numbers are not comparable.

`astro_id/cull.py` turns the metrics into `keep | review | reject` with reasons against the session's own
baseline (best-focus quartile, median star count). Defocused frames are `review`, never `reject` (stacking).
The rule is configurable: `{"enabled", "order": ["focus", "trailing", "stars", "solve"], "thresholds": {...}}`
in `astro-id.toml` `cull` or `--cull-rule`. Nothing writes a photo library's cull flags.

## Astro session (`astro-id session`)

The confirm-then-solve flow for a night's photos, as JSON lines on stdout (schema in CONTRACT.md v1.1):

```powershell
uv run astro-id session --paths-file photos.json --preview --offset +2559d11h08m --tolerance-min 5 --tz America/Los_Angeles
uv run astro-id session --paths-file photos.json --offset +2559d11h08m --tolerance-min 5 --source jpg --save-folder-config
uv run astro-id cull --metrics-file quality.json --cull-rule '{"order": ["focus", "stars"]}'
```

`--preview` reports per photo the EXIF camera time, the corrected time and its window, where the site and
timezone come from, and whether a RAW twin exists, without solving. The solve run emits `start`, one `photo` event
per frame as it finishes (status, objects, grade, quality, best-fit time), and `done` with the session's cull
verdicts and a suggested tighter tolerance when the Moon pinned the time. Per-photo facts a photo library holds
(its GPS, a corrected capture time) are passed as `hints`; the session never reads a library itself. The same
functions are importable (`astro_id.session`).

## RAW as the solver input (`solve_source`)

`jpg` (default) solves the JPG. `raw` solves the same-stem RAW (linear demosaic, camera white balance, no
auto-brightness, half size, channel mean), `auto` uses the RAW when a twin exists. Results always stay in the
JPG pixel space: the RAW is cropped to the JPG frame first. For the Sony A7R IV the decoded area (9568 x 6376)
is cropped to the JPG (9504 x 6336) at the centre (32 px left, 20 px top); that offset was measured by solving
both and agrees to 0.2 px. When a RAW does not map onto its JPG with certainty (different size and no matching
camera crop) the JPG is solved instead and a warning is logged. A lone RAW is always decoded. Measured on
DSC07625 (A7R IV, 14 mm): JPG 1889 matched stars, rms 0.34 px, grade A; RAW 481 stars, rms 0.34 px, grade A;
same 77 objects (41 at >= 65), Jupiter within 0.2 px. RAW is slower (about 26 s vs 20 s) and not better here.

## Solve speed (`solve_mode`)

A choice per folder (panel: 2. Plate solve > Speed; `--solve-mode`; `astro-id.toml` `solve_mode`). Photos under 3000 px
on the long edge are always solved at full resolution, whatever the choice.

- `full` (default): stars are found on every pixel at 4 smoothing scales; the most accurate.
- `fast`: the whole solve runs on a 2 x 2 binned copy. **Loses accuracy**: measured on the 6 gold test photos of
  3000 px or more, 3 no longer solved (a defocused frame, a crowded Hyades frame, a Milky Way frame), one lost Venus
  and one lost M31 (2 names gained); the golden check went from 1 red to 6 red.
- `coarse_fine`: the owner's idea, "decimate, plate solve crudely, then use a subset of the full image (with the
  best stars) to get full alignment". Stars are found and solved (ASTAP) on a 2 x 2 binned copy and fitted crudely
  (TAN-SIP over the whole frame); then, at the photo's own resolution, only small windows are measured: the 200
  brightest compact stars and every Hipparcos star to V 7.5 the crude fit puts in the frame, at the one smoothing
  scale whose crude fit was best; the normal refit runs on those, starting from the crude fit. The sources the
  identification reads are those stars plus the other binned detections. It falls back to `full` (the full result
  exactly) when the binned copy does not solve, no crude fit holds 20 stars, or the fine fit is not grade A or B.

Measured 2026-12-15 on the 9 gold photos and the 5 examples, one photo at a time (`ASTRO_ID_WORKERS=1`, quality
metrics on, a machine shared with other runs); "solve" is the plate solve alone, "total" the whole photo:

| Photo (px) | full: grade, stars, fit px, solve / total s | coarse_fine | fast |
|---|---|---|---|
| gold 02 (5691) | C, 3, 8.31, 30.6 / 42.1 | fallback: same, 52.3 / 63.5 | C, 3, 5.81, 23.6 / 35.1 |
| gold 03 (4288) | A, 275, 0.16, 8.4 / 15.9 | A, 263, 0.17, **3.1 / 10.2** | A, 243, 0.18, 2.5 / 9.8; Venus lost |
| gold 04 (4320) | A, 148, 0.29, 12.8 / 21.1 | A, 127, 0.28, **7.0 / 15.6** | not solved |
| gold 06 (4288) | C, 17, 0.98, 21.6 / 31.9 | fallback: same, 36.4 / 46.9 | not solved |
| gold 07 (4331) | C, 15, 2.88, 8.6 / 16.7 | fallback: same, 14.1 / 21.8 | not solved |
| gold 08 (4560) | A, 1774, 0.25, 12.3 / 23.8 | A, 1784, 0.25, **4.2 / 15.4**; NGC 129 lost | A, 1712, 0.33, 3.7 / 15.0; M31 lost |
| gold 01, 05, 09, examples 01-05 (2368-2600) | | full (too small), same | full (too small), same |
| All 14, one at a time | 218 s total | 239 s | 177 s |
| 9 gold, 4 at a time (golden run) | 76 s | 96 s | 62 s |

Where `coarse_fine` keeps its result (03, 04, 08) the solve is about 1.8 to 2.9 times faster (the whole photo about a third),
with the same grade, centre (to the 0.001 deg the result reports) and fit error, 4 % fewer to 1 % more matched stars (14 % fewer on the
defocused 04), the same names at 65+ except NGC 129 on 08, and one golden amber (03: Aldebaran 1.1 px from the
reference against 1.0). A fallback costs the binned pass and its ASTAP run (5 to 22 s here), so on this set the
total is slower than `full`: it pays on folders of large, well-focused frames that solve at grade A or B.
Quality metrics (3 full-resolution passes) are the same in every mode. Plan:
`docs/archive/plans/2026-12-15-coarse-fine.md`.

## All options

One table for the engine and `astro-id.toml`. Precedence: **command-line flag > the folder's own `astro-id.toml` > default**.
Time and site are per photo as well (0.13.0): the photo's own file and `[photos]` entry beat Facet's corrected date
and GPS (passed as hints), which beat the XMP, the photo's EXIF and the folder (one rule, in the
[user guide](GUIDE.md#remember-it-one-file-per-folder-one-file-per-photo)). The standalone page passes no hints.

| Option | Flag | `astro-id.toml` | Default |
|---|---|---|---|
| Report cut | `--min-confidence` | - | 65 |
| Camera clock offset | `--offset` | `clock_offset` | none |
| Camera the offset is for (0.12.19) | - | `clock_camera` (EXIF Make + Model, e.g. `NIKON D5500`) | every photo |
| True time of one frame | `--time`, `--timezone` | - | EXIF |
| Time tolerance | `--time-tolerance` | `time_tolerance_min` | 15 min |
| Timezone (0.13.2: one per photo) | `--timezone` (also for EXIF + offset, v1.1) | `timezone` = the camera clock's zone; the photo's own `timezone` and the camera's EXIF offset outrank it | inferred from the site, else system |
| Site | `--site lat,lon[,elev]` (no elevation = 0 m, never looked up) | `site` | none (never assumed) |
| Results file | `--no-results-file` | - | on (`astro-id-results.json`) |
| Overlay folder | `--overlay-dir` | - | `<folder>-annotated` |
| Overlay scores | `--overlay-scores` | - | off |
| Skip overlay JPG | `--no-overlay` | - | off |
| Astrometry.net fallback | `--no-fallback` | - | on (needs key; off when offline) |
| No internet (0.15.0) | `--offline` before the command, or `ASTRO_ID_OFFLINE=1` | - | off |
| Solver pixels | `--solve-source jpg\|raw\|auto` | `solve_source` | `jpg` |
| Solve speed | `--solve-mode full\|fast\|coarse_fine` | `solve_mode` | `full` |
| Tag levels | `--tag-levels` | `tag_policy.levels` | 1,2,3,4 |
| Star tag limit | `--star-mag-limit` | `tag_policy.star_mag_limit` | off |
| Catalog tag limit | `--max-catalog-mag` | `tag_policy.max_catalog_mag` | 6.0 |
| Tag spelling | `--tag-style` | `tag_policy.tag_style` | `plain` |
| Stacking mode | `--stack-mode` | `stack_mode` | `all` (every photo on its own) |
| Stacking gap | `--stack-gap` | `stack_gap_s` | 120 s |
| Stacking tolerance | - | `stack_tolerance` | 0.02 |
| Cull rule | `--cull-rule` (session) | `cull` | built-in (CONTRACT.md) |
| Quality metrics | `--no-quality` | - | on |

## `astro-id serve` (the panel on local folders)
`astro-id serve [--source local|facet] [--port N] [--no-browser] [-v] [FOLDER ...]`
- `FOLDER ...`: folders or single photos to open; more are chosen in the page. They must exist.
- `--source local` (default): folders on disk; sky labels and tags in `<photo>.astro-id.json`; albums and recent loads in `local-library.sqlite`, the sync ledger in `local-ledger.sqlite` (`ASTRO_ID_LOCAL_DB`, `ASTRO_ID_LOCAL_LEDGER` override the paths). `--source facet` equals `astro-id facet serve` (`FACET_URL`, `FACET_TOKEN`); FOLDER is not allowed there.
- `--port N`: port (default a free one). `--no-browser`: only print the address. `-v`: verbose log.
- Listens on 127.0.0.1 only and accepts only loopback Host headers. The address is the bare port, `http://127.0.0.1:PORT/` (printed so). The access secret is an HttpOnly, SameSite=Strict cookie `astro_id`, set only on a top-level page load the user started (typed, bookmarked or refreshed: the browser's `Sec-Fetch-Site: none`; or a link on a page of this computer, `same-site`, such as a dev page on localhost); every other request needs it (403 without), and writes also refuse any Origin other than this server's own (a loopback name on its port: another app on another localhost port counts as the same site for the cookie, so the port is checked). The secret is kept in `panel-secret` beside the ledger, so a page refreshed after a restart still opens. A link, frame or script from another site never gets the cookie. The `/<secret>/` address of older versions forwards to the bare port with the cookie. A local process can forge the headers; accepted, as it is loopback only and such a process can already read your files.
- Exit codes: 0 stopped normally (Ctrl+C); 2 a FOLDER that does not exist, a bad option, or with `--source facet` a missing environment or a connection error.
- Page routes only in local mode (404 for Facet): `api/pick` (the folder lister; the page no longer uses it since 2026-11-20, kept for scripts), `api/pick/use` (`{path, load?}`: a full path only; a relative one is refused with 400 and asks for the full path), `api/pick/native` (opens the system folder window, File Explorer on Windows, on this computer; the chosen folder is granted and loaded, cancel grants nothing), `api/local/albums`, `api/local/sites` (GET the saved locations; POST `{action: "remove", name}`; a confirmed `api/location` adds one), `api/recent` (each folder entry recounted now: `count`, `solved` (step 3's count since 0.12.12: the photos a load lists whose label file holds sky labels and whose latest solve did not fail), `site`, `time`, `missing`, `photo` for a missing single photo; Export folders left out), `api/recent/load`, `api/recent/remove` (`{id}`: off the list, nothing on disk changes), `api/local/view` (`{path, width, view?}`: the saved sky labels laid out for that display width with Export's collision pass), `api/stop` (end the solve after the current photo), `api/local/at` (`{at}`: where the page is, folder and open photo, kept beside the ledger in `panel-at.json` and returned as `state.at`, so F5 after a restart opens the same place; the page uses it only on a reload), `api/local/geocode` (`{text, near?: [lat, lon]}` -> `{places: [{name, short, lat, lon}]}`: OpenStreetMap Nominatim with the typed text only and a generic application name; `near` ranks a ~1000 km box first; a failed lookup is a plain 400), `api/local/tab` (the holding tab's heartbeat: the page names its tab in `X-Astro-Tab`; a load from another tab while the holder was seen in the last 180 s, and a write from a tab that lost the hold, are refused with 409 and `tab: true`; `{release: <tab>}`, sent by the page as it closes, lets that tab go at once). In local mode a solve saves each solved photo as it finishes and adds a `row` event per photo to `api/job`; `api/job` also names the run's `paths` and `label`; a load while a solve runs is refused (409, naming the folder and the count). `api/photos` on a folder adds `subfolders` (`[{name, path, count, setup, solved, below}]`, `below` = photos further down when it has none of its own; export folders left out), `last_run` (`{done, rows}`: the folder's last run, kept in `<ledger folder>/runs/`, for the photos whose label files are still there) and `export_folder` for a `<name>-annotated` folder. Local rows also carry `photo_gps` (`[lat, lon]` or `[lat, lon, elev]` from the photo's EXIF) when the photo has GPS; it is offered on the page, never used by the solve. See [CONTRACT](../CONTRACT.md).

## Facet sidecar (`astro-id facet ...`)

astro-id runs beside Facet as its own process and uses only Facet's HTTP API, with its own credential. Nothing is
installed into Facet and Facet's database is not opened (one temporary exception for annotations, below).

```powershell
$env:FACET_URL = "http://127.0.0.1:5000"           # your Facet viewer
$env:FACET_EDITION_PASSWORD = "<edition password>" # or FACET_USERNAME + FACET_PASSWORD (multi-user), or FACET_TOKEN
uv run astro-id facet sync --path-prefix "D:\Photos\2026\trip\astro" --dry-run   # what would be written
uv run astro-id facet sync --path-prefix "D:\Photos\2026\trip\astro"             # solve + write
uv run astro-id facet sync --since last                                            # poll: new astro photos only
uv run astro-id facet serve                                                        # the session web UI
uv run astro-id facet status                                                       # what astro-id wrote where
uv run astro-id facet undo --path-prefix "D:\Photos\2026\trip\astro"             # remove astro-id's tags
```

- **Which photos:** `GET /api/photos` with `--category` (default `astro`; `''` = any), `--path-prefix`, `--tag`,
  `--album`, every frame of a burst included. Photos the ledger already holds are skipped unless `--force`.
  `--since YYYY-MM-DD` narrows by Facet's capture date; `--since last` uses the newest capture date the previous
  sync saw. Facet's API exposes no scan time, so polling = "photos the ledger has not seen yet".
- **What is written:** tags through `POST /api/photos/batch_manual_tags` (`plate-solved` or `plate-solve failed`
  plus the taggable objects, under Facet's 50-tag cap, other tags counted first), stale astro-id tags removed with
  `DELETE /api/photo/manual_tags`, and the annotation payload (`ANNOTATIONS.md`). Facet's reject/cull flags are
  never written. A Facet without object tags stores the objects as ordinary tags; the meaning is the same.
- **Ledger:** `%LOCALAPPDATA%\astro-id\facet-ledger.sqlite` (Windows) or `$XDG_DATA_HOME/astro-id/` records per
  Facet URL and photo the tags astro-id added, the annotation hash and the Facet version. A re-run removes only
  those tags; a tag someone else put on the photo is never claimed or removed. Re-running on unchanged results
  writes nothing.
- **When the ledger is behind** (no record, a record from an older version or another machine): a save first takes
  back the rows astro-id wrote, so a save at a new confidence converges to exactly the object tags at that cut. A
  Facet whose `get_photo` says who wrote each tag (`manual_tag_sources`) has those rows adopted; on model D the plain
  rows with a name astro-id could have written are offered once to `remove_tags`, which removes only the add-on's
  own. An older Facet that says neither keeps every unattributed row (its `remove_tags` would delete any row with
  that text); the save reports them as `tags_unknown_owner`. Counts (`tags_added`, `tags_removed`,
  `old_tags_removed`) are what Facet holds after the save, not what was planned.
- **Annotations:** `PUT /api/photo/annotations` when Facet has it (feature-detected). On a local Facet stack that
  has the `photo_annotations` table but not the route yet, `--legacy-db <db> --facet-dir <facet checkout>` writes
  them with Facet's own `db/annotations.py` (TEMPORARY). Otherwise they are skipped with a warning.
- **Paths:** the sidecar opens the files at the paths Facet stores; `--path-map FACET_PREFIX=LOCAL_PREFIX` when it
  sees them elsewhere (Facet in Docker).
- **Optional notifier:** `facet_plugin/astro_notify.py.example` appends scored astro paths to a spool file for
  `sync --spool`; not needed.
- **Moving from the old in-process plugin:** `astro-id facet adopt --legacy-db <db>` (TEMPORARY, read-only) puts
  the tags it wrote (`created_by='astro-id'`) and its annotation rows into the ledger once, so the sidecar can
  replace or remove them. A photo the ledger already has keeps its record and gains only the rows it lacks
  (`merged` in the summary).

`astro-id facet serve` starts a page on `http://127.0.0.1:<port>/` (loopback only; the access secret is a cookie set
on a typed visit, see `astro-id serve`): pick photos (Facet path prefix / album / tag), check each photo's location (Facet GPS, the folder's
astro-id.toml site, or none; set one by pasting `lat, lon` or a Google Maps URL, or open the photo in Facet), confirm
the time (camera time, corrected time, offset, tolerance, timezone, JPG/RAW source; optionally save them to the
folder's astro-id.toml), plate solve with live progress, then cull: per-frame quality, keep/review/reject with
reasons, an editable rule and re-cull without re-solving. Tagging review/reject frames `astro-review` is optional
and off by default.

## Facet add-on (sidebar inside Facet)

With a Facet that supports add-ons (the add-on boundary spec, `PLUGIN_BOUNDARY.md` v0.2), the same session runs in a
sidebar inside Facet. Facet starts and stops the astro-id process itself; you never run a command, set an env var
or type a password after the one-time install.

**Install (once):**

```powershell
# Windows (PowerShell)
cd <path to astro-id>
uv run astro-id facet install --facet-data "$env:LOCALAPPDATA\Facet\data"
```

```sh
# Linux / macOS
cd <path to astro-id>
uv run astro-id facet install --facet-data /path/to/facet/data
```

`--older-facet` leaves the manifest's `network` key out, for an older Facet that refuses keys it does not know.
This writes `<facet data>\addons\astro-id\addon.json` and nothing else. The manifest holds the absolute path of
`uv` (from `$env:UV`, else `uv` on PATH; `--uv` overrides) and of this checkout (`--project` overrides), so Facet
can start `uv run --project <checkout> astro-id facet serve --addon` without a PATH lookup. Re-run it after moving
the checkout or uv. Then, in Facet's `scoring_config.json`, the operator switch `"addons": {"enabled": true}` must
be on (Facet's setting, off by default; astro-id never edits Facet's config). Facet lists "Astro" on its Add-ons
page after a restart or a config reload.

**Uninstall:** `uv run astro-id facet uninstall --facet-data "$env:LOCALAPPDATA\Facet\data"` (deletes the
manifest and its folder). The ledger and astro-id's tags stay; `astro-id facet undo` removes the tags.

**Use:**

- **After an import:** in Facet's import dialog choose "After import, open: Astro". When the scan finishes, Facet
  offers "Open Astro for N photos"; the sidebar opens on exactly the photos that run saved (the load box is filled in,
  filtered to category `astro` by default; clear the category box and Reload for every photo of the run).
- **By hand:** open Astro from the Add-ons page or the sidebar; it works on the current view, or on the selected
  photos (up to 500). The load box also keeps the manual folder / album / tag loader.
- **The steps** collapse as you go (1 Folder info: notes, location, time ± tolerance, all optional and closed; 2 plate solve
  and RAW/JPG; 3 results and Save to Facet; 4 sky labels; 5 export; culling) so they fit the narrow sidebar; hover a row for detail. A requirements line
  under the title names anything missing (the same checks as `astro-id check`). "In Facet" links and the "Show keep / review / reject" buttons ask
  Facet to open or show those photos. After every write, Facet refreshes the photos that changed.
- **What it writes:** object tags and status tags (with astro-id's ledger; an older Facet without object tags
  stores them as ordinary tags and the sidebar says so), the sky labels if Facet has `PUT /api/photo/annotations` (else a
  note in the sidebar says annotations are skipped; there is no `--legacy-db` in add-on mode), and GPS through
  `PUT /api/photo/gps`. Never Facet's cull or reject flags. **Undo what Astro saved…** (step 3) removes
  astro-id's object tags, status tags and sky labels from the ticked or all loaded photos after a dry run and one
  inline confirmation; your own tags and old tags written outside the add-on stay.
- **Sky labels on this photo: Off/On** (step 4) shows or hides the labels while the panel is open (it starts Off);
  **Only names at confidence ≥** filters what is shown and exported, never what is saved.
- **Updates:** the add-on restarts itself on new code (Facet never notices), keeping the session. It tries the new
  version first: once the `.py` files have been unchanged for a few seconds, a throwaway probe starts them on a
  private port and must answer; only then does the panel switch. If the probe fails, the add-on keeps running the
  previous version and the panel says "An update to Astro is not ready yet; still running the previous version."
  until the files change again. Details: `astro_id/facet/keeper.py` and [the guide](GUIDE.md#the-panel).

**How it is wired (for the curious):** Facet passes `FACET_URL`, `FACET_TOKEN` (a per-launch add-on token),
`FACET_ADDON_ID` and `FACET_LAUNCH_SECRET`. astro-id binds `127.0.0.1` on a free port, prints
`FACET_ADDON_PORT=<n>` (the only line it ever writes to stdout), answers Facet's health challenge with
`HMAC-SHA256(secret, c)` and refuses every other request without `X-Facet-Launch: <secret>`. The page lives at
`/ui/` behind Facet's proxy (`/addons/astro-id/`), in a null-origin sandboxed iframe: no cookies or storage, the
per-open nonce in memory only, thumbnails fetched by astro-id's backend (never straight from Facet). It exits by
itself when Facet stops it or Facet exits. Details: `CONTRACT.md`, section "Facet add-on".

`astro-id facet serve` without `--addon` (the standalone page above) still works: it serves the page against a Facet
library, and is the dev harness for the page. For no Facet at all use [`astro-id serve`](#astro-id-serve-the-panel-on-local-folders).

## How it solves

1. The JPG is converted to grayscale, at half size when its long edge is 6000 px or more (a 60 MP frame),
   else at its own size: a downscaled copy already has 1-2 px stars, and halving it again would lose the
   faint ones. Stars are detected at several smoothing scales (sharp stars and defocused discs both work).
2. Wide fields (> 35 deg tall): a central ~30 deg crop is binned to ~2 arcmin/px (never finer than the
   image itself) and solved blind by ASTAP with W08 and the field size from EXIF. Small or coarse images
   (coarser than 100"/px, e.g. a 20 mm frame under ~4000 px) then try the same crop at their own scale
   and smoothly upsampled 2x, both with a looser ASTAP quad tolerance (`-t 0.014`). If that fails,
   larger/offset crops are tried. Narrow fields are solved whole.
3. The crop solution is grown to the whole frame: catalog stars are matched outward from the center
   and a TAN-SIP model (up to 4th order) is fitted, with outlier clipping each round, so the corners of
   a 20 mm frame are usable. Projections where the polynomial cannot be trusted are discarded.
   The fit must also be unlikely to be a chance match: bright catalog stars have to sit on the photo's bright
   sources more often than a wrong plate would manage (limit 1 in 100,000). Otherwise the photo is not solved.
4. Grade: **A** = 100+ matched stars and RMS <= 1 px; **B** = 30+ stars and RMS <= 2 px; **C** otherwise
   (RMS in full-resolution pixels).

**Small photos.** Downscaled copies solve from about **2400 px** on the long edge (measured on 20 mm
full-frame night and twilight frames: all solve at grade A from 2400 px and keep ~92 % of the full-size
high-confidence objects; dark-sky frames often solve down to 1600-2000 px, but small clusters and nebulae
drop out). A failed solve below 2400 px says so: "too few stars at this size ...; use a larger copy".

**Why a photo did not solve.** The error names the reason where it is known:

| Error | Meaning |
|---|---|
| `too few stars: the photo is black or nearly black (N sources stand out)` | stopped before ASTAP |
| `ASTAP could not read the picture astro-id gave it (exit code 16)` | a problem on this computer, not the photo |
| `ASTAP found no star database (exit code 32)` | install W08 or D50, or set `ASTAP_DB` |
| `ASTAP could not read its star database (exit code 33)` | install the database again |
| `stopped: cancelled`, `stopped: time limit reached` | the calling program ended the solve |
| `no plate solution` | no field size matched, or no match was good enough |

**Several photos at once.** A folder is solved on a pool of worker processes, 4 photos at a time on a
PC with 16 or more logical cores (fewer cores, fewer workers). The results are the same as one at a time;
only the order they finish in changes. Set `ASTRO_ID_WORKERS=1` to solve one photo at a time (or another number
to change the pool). Stacking sequences are solved in turn. Binning the image before star detection loses accuracy on
defocused and crowded frames (plan `docs/archive/plans/2026-12-15-parallel-solve.md`), so it is only the `fast` choice of
[Solve speed](#solve-speed-solve_mode).

## Confidence scale

Two separate answers, never multiplied (owner, 2026-12-18): **Solve check = how accurate the plate is; confidence =
how visible the object is in this photo.**

`confidence = 100 x detectability x margin` (integer, capped at 100; at most 79 when the photo does not detect the
object at its spot)

| | Plate accuracy (not in the confidence) | Visibility (the confidence) |
|---|---|---|
| Question | Is the sky match right, and how far may a label sit from its object? | Can this object be seen in this photo? |
| Per photo | Solve check: grade A (100+ stars, fit error 1 px or less), B (30+, 2 px or less), C (fewer or looser, or a narrow field passing the chance-match check); a solve with no grade names nothing | limiting magnitude (the faintest 0.25-mag bin where half the catalog stars are detected: light pollution, twilight, exposure) |
| Per object | `position_err_px`: fit residual of the nearest matched stars at that spot (inflated when extrapolating); for the Sun, Moon and planets also their motion over the clock tolerance, and without a site the Moon's geocentric parallax (up to about 1 deg); a stack copy adds its registration error | Detectability: 1 when the photo detects the object at its spot (a star the fit matched, a bright star on a bright source's blob, a deep-sky object whose glow or extended detection the photo shows, a planet on its own source); else magnitude versus the limiting magnitude, logistic with 0.6 mag softness (extended objects dimmed 2.5 mag per decade of size beyond the star image plus 1.5 mag) and at most 79 |
| Edges | | Margin: partly out of frame (down to 0.4); worst-case altitude within 3 deg of the horizon (0.6 at 0 deg, 0.4 below; only with a confirmed time and site that the photo agrees with, never for a star the fit matched): low sky is dimmer and behind trees |
| Sun, Moon, planets | `held: "clock"` when the clock is not confirmed (no offset, no `--time`, or a sky the photo puts below the horizon): shown with their confidence but not taggable, unless the photo shows a bright planet on its own glow or source, or a clock or date fit placed it | shown when on their own source (the Moon on a bright source near its spot, a planet on a source that is not a catalog star within the fit error): 100 x margin; not shown: half the detectability; a bright body with no detection near its spot: 0 |
| Constellations | | in frame when 2+ stick-figure stars are. With 3+ in frame: share of the in-frame figure stars detected x coverage (1 from 65 % of the figure's stars in frame, falling with the square below that). Fewer in frame: share of all figure stars detected |

| Tier | Confidence |
|---|---|
| high | >= 80 |
| likely | 65-79 (default `--min-confidence`) |
| candidate | < 65 |

All objects are listed in the JSON and CSV whatever their tier; consumers apply `--min-confidence` and `taggable`
(a held body is not taggable whatever its confidence; the overlay draws it gray).
The overlay colors labels green (high), amber (likely) and gray (candidate); faint NGC/IC candidates
are left off the picture to keep it readable.

## Tag hierarchy and tag policy

A 20 mm frame holds dozens of named stars; tagging all of them buries the interesting objects. Each
object therefore carries a `level`, its `magnitude`, the constellation it lies in (`parent`), the group
that subsumes it (`member_of`) and a `taggable` flag computed from the tag policy:

| Level | What | Tagged by default |
|---|---|---|
| 1 | constellation | yes |
| 2 | Sun, Moon, planet | yes |
| 3 | Messier / NGC / IC object | yes, if magnitude <= `max_catalog_mag` (6.0) |
| 4 | asterism (Orion's Belt, Big Dipper, Summer Triangle, Winter Hexagon, Sickle of Leo, Teapot, W of Cassiopeia, ...) | yes |
| 5 | named star | no; `--star-mag-limit 1.5` tags the ~20 brightest |

- Members are never tagged next to their group: stars inside a tagged cluster's radius (the Pleiades
  stars under `m45 pleiades`) and asterism stars (`orion's belt`, not Alnitak/Alnilam/Mintaka).
- An asterism is found when at least 80 % of its member stars are in frame and detected; its
  confidence is that share x horizon margin.
- `--tag-style kind` spells tags `constellation/orion`, `planet/jupiter`, `messier/m45 pleiades`,
  `asterism/orion's belt`, `star/sirius`.
- Per folder: `"tag_policy": {"levels": [1,2,3,4], "star_mag_limit": null, "max_catalog_mag": 6.0, "tag_style": "plain"}`
  in `astro-id.toml`; flags override it.
- The JSON, CSV and overlay still list every object. On the overlay asterisms get pink stick figures and
  subsumed member stars a small unlabeled mark.

Asterisms are defined in `astro_id/core/tagpolicy.py` as lists of Hipparcos ids, written for this project.

## Combining photos into one
`python -m astro_id.combine FOLDER --out FOLDER --name M45` makes one picture from many photos of the same field, also from
a camera that does not follow the sky. It writes a `.jpg` to look at and a `.fits` with linear light and sky coordinates,
never over an existing file, and prints which photos it left out and why (out of focus, blurred by movement, few stars).
Programs use `astro_id.combine.PhotoStack`: photos go in one at a time, the picture can be shown after each, and a person can
overrule each verdict. After `finish()`, `note` says when satellites and planes could not be taken out. The result is at most 4800 px long; larger photos are halved. Photos are read, never changed.

RAW files work too and give real linear light with more depth. In a folder that has both, the JPEGs are used; `--raw` takes
the RAW files instead (they are also used when there is nothing else). The two kinds are never mixed in one picture. The sky
coordinates are solved from the JPEG next to the RAW file when there is one of the same size, else from the RAW file. The
`.fits` file says in a comment which kind it was made from. A RAW file that is not completely written is left out.

What is done to the light:

| Step | `.jpg` picture | `.fits` file |
|---|---|---|
| Red and blue moved onto green, as measured on the stars of each photo (at least 12 clear stars; 40 to also follow the lens outward) | yes | yes |
| Level and slope of each photo's sky matched to the first photo | yes | yes |
| Smooth sky glow (city light, lens shading) taken off per colour | yes | no: it is still in the file |
| Brightening; colour taken over a few pixels; faint noise drawn gray; no green stars | yes | no |

The picture's glow is measured on open sky only; house and trees are found by their uneven surface. They are brightened like
the rest and look smeared, because the stars are held still. Light that fills most of the picture evenly is taken for glow:
use the `.fits` file for such a nebula. Shadows of dust on the sensor stay visible as soft dark spots (no flat photos are used).

## Looking for dust on the sensor
`python -m astro_id.dust FOLDER_OR_PHOTOS` lists dark round spots that stay at the same place in photos of different parts
of the sky. It needs at least 3 different views, for example the photos of a telescope alignment; photos of one view count
as one, also when the stars have drifted. With fewer than 10 stars, or many hot pixels, it may ask for more views. Three photos full of leaves can give a false spot: take more, with open sky. `--map FILE.jpg` saves the first photo that was used, with the spots circled, never over an existing file, `--json` prints the report as JSON. Photos are read,
never changed. It cannot tell dust on the sensor from dirt at the back of the lens (try another lens), and dirt on the front
of the lens does not show as spots. "No spots found" is no proof of a clean sensor: small or faint spots show better at a
small aperture. Trees or a roof near a place make it uncertain: such places are listed with "?" (and as `unsure` in
`--json`), not as spots; more photos with open sky at that place tell.

Programs use `astro_id.dust.DustCheck`: `add(photo, new_view=None)` for each photo (a path or an open PIL image; returns
"" or why the photo was left out), then `report()`.
- `new_view=True`: the camera now looks at another part of the sky (for example the first photo after a slew to the next
  alignment star); the photo starts a view of its own.
- `new_view=False`: one more photo of the same view as the last photo used.
- `new_view=None` (default): tell by looking (stars, or a tree or roof at the same place). A camera that does not move with
  the sky, or the same roof line in every photo, can make all directions one view: say True then.

`report()` gives a `DustReport`: `spots` (deepest first; each `Spot` has `x`, `y` as shares of the stored photo from the
top left, `width`, `depth`, `seen` and `views`), `unsure` (places near trees or a roof that dust or leaves could explain;
never in `spots`), `views`, `photos`, `enough` (False: fewer than 3 different views, nothing said) and `text` for the screen.

## Stacking sequences

By default (`stack_mode: all`, owner 2026-12-16) every photo is solved on its own. With `--stack-mode representative`:
astro shooting comes in bursts. In a folder run, frames taken back to back (gap <= 120 s, same lens,
focal length, exposure and size) form a sequence. The middle frame is plate-solved; every other frame is
registered to it by its star pattern (seconds, no ASTAP). If its pointing moved less than 2 % of the frame
diagonal it reuses the representative's objects, moved into its own pixel frame, and is reported as
`solver: "stack-copy"` with `stack_of`; otherwise it is solved on its own. Soft-focus or otherwise
"bad" frames are not skipped: a frame that registers gets the tags, one that does not is solved alone.
`--stack-mode all` (the default, or `stack_mode = "all"` in `astro-id.toml`) solves every frame; `--stack-gap`
changes the 120 s window.

## Moon features (`astro-id moon`)

A photo of the Moon has no stars to solve, so the Moon is read from its own face. First version (plan, evidence and
what is left: [PLAN-moon.md](PLAN-moon.md)).

```powershell
uv run astro-id moon <photo-or-folder> [--time ISO] [--site lat,lon[,elev_m]] [--timezone ZONE]
                     [--north-angle DEG] [--mirror] [--no-fit] [--to DIR] [--no-overlay] [--overlay-scores]
                     [--tag-style plain|kind] [--json]
```

1. **Disc.** Thresholds from the dim (eclipsed) level up to the sunlit level; a RANSAC circle on each blob's edge
   that penalises blob pixels outside it (so the limb wins over a terminator or shadow edge); then the circle is
   refitted to the points where each ray falls half way from the disc to the sky. Quality from the arc coverage
   and the RMS.
2. **State.** Sunlit = above 22 % of the bright level (the maria are 30-50 % of the highlands). A phase always lights
   exactly half of the limb (all of it at full Moon); a lit limb under 140 deg or between 230 and 320 deg is the
   Earth's shadow. A dim, red unlit part (above 3 % of the lit level, R/G > 1.15) is the umbra; a whole disc with
   R/G > 1.5 is totality. With `--time`, a partial disc when the Sun lights all of it is an eclipse too. States:
   `full`, `gibbous`, `half`, `crescent`, `eclipse-partial`, `eclipse-total`.
3. **Orientation** (where the Moon's north pole points on the picture), first that applies: `--north-angle` plus the
   axis angle for the time (certainty 1.0; 0.6 without a time); time + site with the camera roll assumed level
   (up in the upright photo = zenith, EXIF Orientation applied since 0.15.0, celestial north at minus the parallactic angle; certainty 0.75, or 0.5 with a raw EXIF time
   that no `clock_offset` or `--time` confirms); an albedo fit (a crude
   map of the maria correlated with the disc, the lighting flattened region by region, 2-deg steps; certainty from
   the peak's margin over the best angle more than 30 deg away, at most 0.9; not tried under 40 px). On NASA SVS
   frames turned and shrunk to 65-650 px, the fit was right within 5 deg in all 50 full-Moon cases (25 with a
   synthetic eclipse shadow) and in 24 of 25 gibbous ones (the other was 9 deg off).
4. **Libration and axis** (Meeus, *Astronomical Algorithms*, ch. 53, physical libration ignored): from the Moon's
   apparent position (DE421). Agrees with NASA SVS within 0.03 deg (libration) and 0.15 deg (axis angle).
5. **Features:** a curated 92 (28 maria and bays, 48 craters, 10 mountain ranges, 6 Apollo sites) from the IAU/USGS
   Gazetteer of Planetary Nomenclature, projected orthographically. A feature is named when it is at least 6 px on
   the image (Apollo sites count as 40 km) and on the visible part of the disc.
6. **Confidence** = `100 x disc quality x orientation certainty x size factor x illumination`; size factor
   `1 - exp(-(size/6 px)^2)`; illumination = the sunlit share of the spot, a spot in a visible umbra at 0.6.
   Names under 20 stay in the JSON but are not drawn.

Output: `<name>_moon.jpg` (next to the photo or in `--to`), a summary line per photo on stderr, and with `--json`
one document `{"contract": 1, "moon": [...]}`: per photo `found`, `message`, `disc` (`cx`, `cy`, `r`,
`diameter_px`, `rms_px`, `coverage`, `quality`), `state`, `orientation` (`method`, `certainty`, `pole_angle_deg`,
`mirrored`, ...), `ephemeris` (sub-Earth point, axis and parallactic angles) when a time is known, `features`
(name, kind, lat, lon, x, y, size_px, confidence, tag) and `annotations` (the [overlay payload](#annotations-payload-for-the-facet-viewer)
with one group, `moon`). Exit 0 when a disc was found in at least one photo, 1 when none, 2 for a usage error.
Not yet in the Facet add-on.

## Optional fallback: astrometry.net

Only when ASTAP fails **and** the environment variable `ASTROMETRY_API_KEY` is set, a downscaled
grayscale JPG is uploaded to nova.astrometry.net as a private submission
(`publicly_visible: n`, `allow_commercial_use: n`). The key is read from the environment only and
never written anywhere. `--no-fallback` or `--offline` disables it. A program that calls `solve_image` uploads only with
`use_fallback=True`.

## Use from a program

```python
from astro_id.solve import solve_image

sol = solve_image("frame.jpg", time_limit_s=30, near=(83.8, -5.4))
```

`solve_image(path, exif=None, use_fallback=False, epoch=2026.0, source=None, raw_crop=None, mode="full", *,
time_limit_s=None, cancel=None, near=None)` returns a `Solution` (`solved`, `error`, `grade`, `wcs` ...).

| Argument | Meaning |
|---|---|
| `path` | a photo file, or the bytes of a JPG, PNG or TIFF (not RAW) |
| `exif` | size and lens (`imageio.read_exif`); read from the photo when left out |
| `use_fallback` | may upload a small copy to nova.astrometry.net when ASTAP finds nothing (needs the key, and not offline). Off by default since 0.15.0 |
| `time_limit_s` | ends the solve after this many seconds, loading the photo included. With `use_fallback`, a network call gets at most the time left, but a server that sends slowly can hold it a little longer |
| `cancel` | a `threading.Event`; setting it ends the solve, a running ASTAP too; a network call of the upload is waited for first |
| `near` | (RA, Dec) in degrees where the camera points. The search starts there; a wrong position costs time but no solution |

A stopped solve is an unsolved `Solution` whose `error` starts with `stopped:`. `core.plate_solve`
([core](../astro_id/core/README.md)) takes the same `time_limit_s`, `cancel` and `near`. Coordinates are
[stored pixels](DETAILS.md#pixel-space).

