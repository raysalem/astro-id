# Debug a photo with an AI assistant

When astro-id names the wrong thing, misses something you can see, or does not solve a photo, an AI assistant (ChatGPT, Claude, Gemini or another) can read astro-id's own notes on that photo and tell you why and what to change. This page is written for you and for the assistant: give the assistant this page together with the notes.

## 1. Get the notes

Pick one of these:
- **In the page (`astro-id serve`):** click the photo's row to open it in the viewer, open the side panel's **Notes** tab (or click **Solver notes** beside the photo's name), and click **Copy solver notes**. The clipboard now holds the photo's notes as JSON in three tiers: `about` (what astro-id is), `what_happened` (the verdict, a summary, the most likely cause and the next step), `steps` (what it did, in order, each marked `ok`, `note` or `problem`) and `fine_details` (the raw numbers). The notes make sense on their own; this page adds the background. The viewer shows the same three tiers: What happened on top, Steps and Fine details as folds.
- **On the command line:** `uv run astro-id solve <photo>` prints the same trail, one line per step (`<file>: step N <stage>: <text>`). Copy the lines.
- **From the files:** each photo's sidecar `<photo>.astro-id.json` holds the labels and a `calibration` block; `astro-id-results.json` in the annotated folder holds the full result per photo (`steps`, `planet_fit`, `warnings` and more).

The notes hold no folder paths, only the photo's file name. Check the photo's name before you paste it if that matters to you.

## 2. Paste this prompt

Paste the prompt below, then the notes. Add a sentence about what you expected, for example "I can see the Andromeda galaxy in the corner but it has no label", and attach the photo if the assistant accepts images.

```text
You are helping me debug astro-id, a tool that plate-solves night-sky photos with ASTAP and names the stars,
constellations, deep-sky objects, Moon and planets in them with a 0-100 confidence. Below is its debug info
for one photo. Two separate measures, never mixed: the Solve check (solve_trust, solve_check, grade) is how
accurate the plate is; an object's confidence is how visible that object is in this photo. An object's
position_err_px (plate accuracy) says how far its label may sit from it; held "clock" means a Sun, Moon or planet
is not tagged because its place rests on an unconfirmed clock. Read "what_happened" first (summary, cause, next_step); "steps" is its decision trail in order,
each a plain sentence with a level (ok, note or problem); "fine_details" holds the numbers. The field guide is
the astro-id document "Debug a photo with an AI assistant" (docs/DEBUG-WITH-AI.md), which I paste too, or which
you can read in the astro-id repository.

Tell me, in plain words:
1. what astro-id did and where it went wrong or gave up (quote the step);
2. the most likely cause;
3. the one change I should make (a setting in the page, a command-line option, or a different photo), and what
   I should see after it.
If the notes are not enough to tell, say which extra fact you need (for example the photo itself, the place
it was taken, or the camera's time zone).

What I expected: <your sentence>

Debug info:
<paste here>
```

## 3. What the fields mean

### What happened (tier 1)
| Field | Meaning |
|---|---|
| `verdict` | `named` (solved, something named), `solved_nothing_named`, `not_solved` (the stars did not match the catalogue) or `failed` (stopped with an error) |
| `summary` | the verdict in one sentence |
| `cause_code`, `cause` | the single most likely reason for the result: `no_time`, `sky_below_horizon`, `below_threshold`, `empty_field`, `clock_corrected`, `time_off`, `time_unconfirmed`, `no_site`, `no_stars`, `few_stars`, `solve_hint` (the solver said what to change), `no_match`, `error`, or `none` (nothing went wrong) |
| `next_step` | the one thing to do. Notes made by an older astro-id that named nothing say "solve this photo again" first |
| `solve_trust`, `solve_check` | **plate accuracy**, one answer per photo: `trustworthy` (grade A or B), `weak_but_checked` (grade C) or `doubtful`. It is never folded into an object's confidence |
| object `confidence` | **visibility**: how visible that object is in this photo (detected at its spot, bright enough for this sky, not cut by the edge or the horizon). 0 means "it should be there but this photo does not show it", not "wrong place" |
| object `position_err_px`, `held` | plate accuracy per object: how far the label may sit from the object; `held: "clock"` = a body not tagged because the clock is not confirmed |

In the frame result and the sidecar's `calibration` the same keys sit beside `assumed_time` (the time Sun, Moon and planets were computed for) and `made_by` (the astro-id version). `fine_details` renames three solve keys for reading: `stars_matched` (`stars`), `fit_error_px` (`rms_px`), `faintest_star_mag` (`lim_mag`); the field is given once, as `field_deg`.

### Levels
`ok` is normal; `note` is worth knowing but often normal (the failed field sizes before the one that fits are normal searching; no site caps Sun, Moon and planets); `problem` is what stopped or limited the result.

### The steps, by stage

| Stage | What it says | Numbers in `data` |
|---|---|---|
| `detect` | How many light sources astro-id found, the star size, the brightest source and whether it looks like a disc (a planet or the Moon, or a bloated bright star) | `sources`, `psf_px` (star width in pixels), `brightest` `{x, y, flux, npix}`, `disc_like` |
| `solve` | Each plate-solve attempt (field size, star catalog) and its result; then the accepted solution | `attempts` `[label, fov, database, elapsed_s, result]`; the winner's `fov`, `database`, `radius_deg`; the solution's `grade`, `stars`, `rms_px`, centre, `fov_deg`, `narrow` |
| `time` | When the photo was taken, where that came from, the time zone used; with no photo time, the current clock it assumed | `exif_raw`, `offset_applied`, `zone`, `zone_source`, `utc_offset_min`, `true_time`, `tolerance_min`, `assumed_time` |
| `site` | Whether a location was set, and where it came from (never the position: 0.13.2) | `site_set`, `site_rule` |
| `correct` | A correction astro-id made or suggests: a planet not on its predicted spot, the Moon's best-fit time, a sky below the horizon | `pred` and `src` pixels, `delta_min`, `uncertainty_min`, `clear`, `guard`, `applied` |
| `limit` | What limited the result: how many names reached the minimum confidence, the faintest stars the photo shows, and why each of the Sun, Moon and planets was or was not named | `named`, `objects`, `lim_mag` (`faintest_star_mag` in the blob), `lim_method`, `bodies_considered` (for example "not in the field at the assumed time (95 deg away)") |

### The solve
- **Plate solving** matches the photo's star pattern to a star catalog. It needs no time or place: stars and deep-sky objects are placed from the photo itself.
- **Field (`fov`, `fov_deg`):** how wide the photo is on the sky, in degrees. A phone or wide lens is 40 to 90°, a 50 mm lens about 25 to 40°, a 300 mm telephoto about 4 to 7°, a telescope under 2°.
- **Catalog (`database`):** W08 is for wide fields (about 20° and up); D50 for narrow ones (about 0.2 to 10°). A narrow photo with only W08 installed will not solve.
- **Grade:** A is a strong match with many catalog stars; B fewer; C a narrow field checked by the narrow-field rule (at least 3 catalog stars to magnitude 11 sitting on detected sources, with a small chance of a false match, `false_rate`).
- **`stars`:** catalog stars matched. **`rms_px`:** the fit error in pixels; under 1 px is good.

### The time
- Planets and the Moon move against the stars, so **only their labels depend on the time**. A wrong clock or time zone moves their labels off the real planet or Moon; stars are unaffected.
- `zone_source` says where the time zone came from: `option` (you set it), `exif` (the camera wrote it), `site` (the location's zone) or `pc` (this computer's zone, a guess). A photo taken while travelling with `pc` is often hours off.
- `offset_applied` is the clock offset from step 2 (Time) or `astro-id.json`.
- `time_source`: `exif` (the photo's own time, camera clock not confirmed), `config` (the photo's own time plus a clock offset you set), `facet` (a time set for this photo), `sky` (the date the planets in the photo give) or `clock` (no photo time at all: the current clock was used, so the Sun, Moon and planets are almost certainly in the wrong place). Notes from before 0.12.8 wrote `config` for that last case; `config` with no `true_time` means `clock`.

### Corrections
- **Planet fit:** when a bright planet's label is near, but not on, a bright disc in the photo, astro-id works out how far the clock is off from the planet's motion (`delta_min`, with `uncertainty_min`). If the fit is clear and the clock was not confirmed by you, it places the planet on its disc and times the Moon and other planets from it (`applied`). `guard` names the check that stopped a fit from being applied (for example too near the Moon, on a catalog star, wrong brightness, too short a track).
- **Folder clock:** after a folder is solved, step 2 (Time) may offer **Use ...**: one clock offset for the whole folder from all its photos' planet and Moon fits, with outliers left out.
- **Sky below the horizon:** the stars in the photo were below the horizon at the photo's time and place, so the clock or location is wrong.

### The limits
- **Confidence:** each name scores 0 to 100; the viewer shows names at or above the viewer's slider (65 when it opens). The score is visibility only: without a confirmed time, planets and the Moon are held (shown, drawn gray, not tagged); without a location they are placed from the geocentre, which shows in their position error, not in the score.
- **`lim_mag`:** the faintest stars the photo shows (bigger = fainter = deeper). A deep-sky object much fainter than this is judged unlikely to be visible and scores low, unless astro-id sees an extended patch of light at its spot.

## 4. Common problems and fixes

| What you see | Likely cause | What to do |
|---|---|---|
| "Not solved", all attempts fail, field 2 to 10° | Narrow-field catalog missing | Install ASTAP's D50 catalog; `astro-id check` should then show "(also D50)" |
| "Not solved", very few sources | Clouds, haze, a bright Moon, a short exposure or a daytime photo | Use a longer exposure or a darker frame. Photos with a daytime shutter speed (faster than 1/30 s) are skipped by the page unless you click **Solve it** |
| "Not solved" on a very wide or fisheye photo | Lens distortion at the edges | Try a crop of the centre, or a photo taken with a longer lens |
| Planet or Moon label beside the real one, stars right | Camera clock or time zone wrong | Set the clock offset in 1. Folder info (Time) (or accept the planet fit's suggestion), then plate solve again |
| Planets gray and not tagged ("held") | No confirmed time for the photo | Set the time or clock offset (step 2) |
| Planets low, nothing at their spot | The time or location is wrong, so the planet is computed where the photo shows nothing | Set the time (step 2) and location (step 1) |
| A galaxy you can see has no label | Low confidence on a narrow field, or the minimum confidence too high | Lower the viewer's slider; check `lim_mag` and the galaxy's score |
| A nebula name on a bright Milky Way patch | Only possible on a narrow field (10° or less): a compact patch of light sits at the nebula's catalog centre with no bright star near it, so astro-id counts it as seen | Check the name's score and the photo; on a dense Milky Way field treat a nebula name as a guess |
| Labels on the wrong stars everywhere | A false match | Check `grade` and `stars`; a grade C with few stars may be wrong; report it with the debug info |

## 5. Report a problem

If the assistant thinks astro-id itself is wrong, open an issue in the astro-id repository with the debug info, the photo if you can share it, and what you expected.
