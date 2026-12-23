Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Golden reference for sky identification

Status: subtask 3 built (`tools/golden.py`, `tests/test_golden.py`), with the Astrometry.net step; 1, 2, 4, 5 open. 2026-12-15. Owner asks: "set your testing to be golden reference, across confidence and settings ...
a separate source ... or very careful manual review; then constantly run and measure success ... a band for success".

## Why
Hand-offs were checked against astro-id's own output (does the viewer draw what the solve saved?), so a wrong or
missing name passed whenever the solve and the viewer agreed. A reference must come from outside astro-id.

## Truth, from two sources independent of astro-id
1. **Astrometry.net** (nova.astrometry.net, the standard blind solver): per photo its WCS (centre, scale, rotation)
   and its list of named objects in the field. Needs a free API key (an account the owner creates).
2. **Careful manual review**: per photo, the objects plainly visible (bright stars, clusters, galaxies, planets),
   marked by position, with the photo's own source caption as a cross-check. The owner signs the list off once.

## Gold file (one per photo, kept with the photos, never in the repo)
`<photo>.gold.json`: solve truth (centre RA/Dec, field, rotation, from 1), and objects with
`{name, kind, x, y, class}` where class is `must` (plainly visible: must be named at the default settings),
`should` (visible but faint: named at a lower cut), `must_not` (not in the photo: never named).

## Gold file schema (as `tools/golden.py` reads it)
```json
{"photo": "<file name in the same folder>",
 "reviewed": "who and how (optional)",
 "solve": {"ra_deg": 0, "dec_deg": 0, "fov_deg": [w, h] or a number, "tol_arcmin": 10,
           "pixscale": 0, "orientation": 0, "source": "astrometry.net", "job_id": 0, "fetched": "UTC time"} or null,
 "astrometry_objects": ["names astrometry.net lists in the field"],
 "time": {"utc": "ISO time", "site": "lat,lon[,elev]"} or null,
 "objects": [{"name": "Pleiades|M45", "kind": "star|planet|moon|catalog|constellation",
              "class": "must|should|must_not", "x": 0, "y": 0, "tol_px": 20, "note": "optional"}]}
```
- Positions are full-size image pixels; `x`/`y` are null for constellations (and may be for `must_not`). `tol_px`
  defaults to 20. The centre is judged in pixels when `solve.pixscale` is known: `solve.tol_px`, else max(3 px, 1 % of
  the larger side) (plan 2026-12-15-golden-gaps, B-G5); `tol_arcmin` (default 10) only without a pixel scale.
- A gold object matches a drawn item only when both are constellations or both are not (B-G1).
- `name` may hold alternatives separated by `|`; any one matches. A repeated name is keyed `name#n` (file order).
- Name matching: case, accents and punctuation ignored, spaces dropped; a label's catalogue designation (M, NGC, IC,
  Mel ...) and its common name match on their own ("M45 Pleiades" matches "M45" or "Pleiades"; "Messier 45" is
  "M45"); parts in brackets or after `/` or `,` match on their own; a trailing "cluster", "nebula" or "galaxy" may
  be dropped; plus a short alias table in the tool.
- `time` is truth for the report (clock error in minutes); it is not passed to the engine, which runs as the page.

## Metrics per photo and run
- Solved; centre error against Astrometry.net (arcmin); field error (%).
- Recall: share of `must` named at 65, and of `must` + `should` at 50.
- False names: names at 65 that are `must_not`, or more than 3 star widths from any gold object of that name.
- Position error of each matched label (px); planet ring on its glow (yes or no).
- The viewer draws what was saved (the existing sky-viewer-check).

As built: the engine runs once per photo (`session.run_session`, `astro-id serve` defaults, the folder's
`astro-id.json`); the saved payload (`sync.annotation_payload`) is filtered per setting with `export.settings` and
`export.visible_items`, so the scores are of what the viewer draws. Per setting: solved, must and must+should hits
and recall, `must_not` named, unmatched names (drawn, no gold object of that name: reported only), position error
per matched object; per photo: centre error (arcmin) and field error (% of the larger side) against `solve`, clock
error against `time`, and the names `astrometry_objects` lists that astro-id does not draw at the loosest setting
run (reported only; a gold `must` fails through recall).

## Settings sweep
Confidence 50 / 65 / 80, Stars on / off, Faintest star 2 / 4.5. Expected: a lower cut never names fewer; Stars off
drops only stars; Faintest star cuts only stars.
As built: a member the viewer hides because its group item now shows (Alcyone under M45 once M45 passes a lower
cut) is not a loss; the first real run flagged exactly that.

## Bands
Per photo and metric, against the best run recorded: **green** equal or better, **amber** worse within the band
(recall -1 object, position +2 px), **red** beyond it, or any `must` lost, or any `must_not` named. History in a CSV
beside the gold files.

As built: the history CSV is long format (run, time, photo, setting, metric, value), default
`golden-history.csv` beside the gold files; the best value of each (photo, setting, metric) over all runs is the
reference. Red also for a monotonic violation and a centre error over its tolerance (pixels, see the schema); band for centre +1 arcmin, field
+2 points. A `must` that no recorded run found (at the default setting) is an **open gap**: amber and listed, never
red, so known gaps do not block every build; once a run finds it, losing it is red. Output: one line per photo
(colour, worst finding), a JSON report (default `golden-report.json`), exit 1 on any red.

## Astrometry.net
`golden.py <gold dir> --astrometry [local|web]` (with `--refresh` for every photo, `--fetch-only` to stop before
the engine). Local first (owner 2026-12-15: the website timed out); the website is the fallback.
- **local** (default): `solve-field` 0.93 with the Tycho-2 index files in the WSL distro `astrometry` (set up with
  `wsl --install Ubuntu-24.04 --name astrometry`, then `apt install astrometry.net astrometry-data-tycho2`). No
  account; nothing leaves the PC. Each photo is copied to a temp folder (solve-field writes many files), solved with
  `solve-field --overwrite --no-plots --downsample 2 --cpulimit 120`, read with `wcsinfo` (ra_center, dec_center,
  pixscale, orientation, imagew/imageh) and `plot-constellations -w <wcs> -N -B -C -L` (one object per line, " / "
  alternatives become gold `|` alternatives, "M 81" becomes "M81"). Paths go to WSL as /mnt/<drive>/..., converted
  in the tool. `solve.source` is "astrometry.net local <version>". Without WSL or the distro: one line, skipped.
- **web**: nova.astrometry.net over urllib (no new dependency). Key only from the environment variable
  `ASTROMETRY_API_KEY`, never a file or an argument; without it: one line, skipped. Log in, upload with
  `publicly_visible=n`, `allow_commercial_use=n`, `allow_modifications=n` (uploads are private), poll the
  submission and the job, read the job's calibration and `objects_in_field`.
- Both write `solve` (ra_deg, dec_deg, fov_deg, pixscale, orientation, source, job_id, fetched; `tol_arcmin` kept or
  10) and `astrometry_objects`. A photo with no gold file gets one with no objects.
- Cache: `<gold dir>/.astrometry-cache/` (`<photo>.local.json`, `<photo>.json` for web) keeps every answer and
  failure. A solved photo is never solved or uploaded again (`--refresh`: local solves again, web re-reads its
  job); a cached failure is retried only with `--refresh`; a web photo still queued resumes on the next run.
- Tests mock both: a fake web client and a fake `subprocess.run`; no network, no WSL.

## When it runs
On every build before a hand-off (a red blocks the hand-off), and on demand. The report lists per photo: green,
amber or red, and what changed.

## Steps
| # | Subtask | Owner |
|---|---|---|
| 1 | Astrometry.net solves of the 9 sky photos (API key from the owner) | lead |
| 2 | Manual object lists from the photos and their captions; owner sign-off | lead, owner |
| 3 | `tools/golden.py`: run, score, bands, CSV history, report, Astrometry.net step (built 2026-12-15) | builder |
| 4 | Gate: `golden.py` red blocks a hand-off (TESTING) | lead |
| 5 | Grow the set with copies of the owner's own night photos | lead |

## Cross-photo checks: only within one shooting session (owner 2026-12-15)
Owner: "need to consider if photos are from the same set, must be same location and similar time frame, could be
days or hours". Today `session.folder_clock` pools every photo in the folder, so a mixed folder (the sky tests:
nine photos, nine places and years) gets one clock from photo 01. Wrong.

Algorithm:
1. **Camera first.** A clock error belongs to a camera body (EXIF Make, Model, BodySerialNumber). Photos from
   different cameras never share a clock.
2. **Place.** EXIF GPS, else the folder's site. Photos more than 5 km apart are different sessions; a photo with no
   place joins only when the time and camera match.
3. **Time.** Per camera, sort by EXIF time; a gap over 6 h starts a new session (a new night).
4. **Sky agreement.** Within a session each photo's clock evidence (planet fit, Moon fit, sky below the horizon)
   must agree within its uncertainty; a photo that does not is split off and named.
5. **Combine** within a session only: weighted, outliers out; 2 or more agreeing photos = confident, 1 = suggestion.
6. **Across sessions** (same camera, other nights): offered as "from another night", never applied by itself,
   wider tolerance (a time-zone error persists, the drift is seconds a day).
7. **Shown per session:** "Session A: 5 photos, 21:10 to 23:40, same place, camera X: clock -9.7 h +/- 0.4 h
   (3 photos agree)".

Gold cases: the mixed sky folder must give one session per photo and no shared clock; a two-night folder from
one camera gives two sessions, the second offered the first's offset as a suggestion only.
