# Debug a photo with an AI assistant

When astro-id names the wrong thing, misses something you can see, or does not solve a photo, an AI assistant (ChatGPT, Claude, Gemini or another) can read astro-id's own notes on that photo and tell you why and what to change. This page is written for you and for the assistant: give the assistant this page together with the notes.

## 1. Get the notes

Pick one of these:
- **In the page (`astro-id serve`):** click the photo's row to open it in the viewer, click **Debug notes** beside the photo's name (or open the fold under the photo), and click **Copy debug info**. The clipboard now holds the photo's notes as JSON, headed by a short note that tells the assistant what astro-id is.
- **On the command line:** `uv run astro-id solve <photo>` prints the same trail, one line per step (`<file>: step N <stage>: <text>`). Copy the lines.
- **From the files:** each photo's sidecar `<photo>.astro-id.json` holds the labels and a `calibration` block; `astro-id-results.json` in the annotated folder holds the full result per photo (`steps`, `planet_fit`, `warnings` and more).

The notes hold no folder paths, only the photo's file name. Check the photo's name before you paste it if that matters to you.

## 2. Paste this prompt

Paste the prompt below, then the notes. Add a sentence about what you expected, for example "I can see the Andromeda galaxy in the corner but it has no label", and attach the photo if the assistant accepts images.

```text
You are helping me debug astro-id, a tool that plate-solves night-sky photos with ASTAP and names the stars,
constellations, deep-sky objects, Moon and planets in them with a 0-100 confidence. Below is its debug info
for one photo. "steps" is its decision trail in order; each step has a plain sentence ("text"), a stage, and
the numbers behind it ("data"). The field guide is the astro-id document "Debug a photo with an AI assistant"
(docs/DEBUG-WITH-AI.md), which I paste too, or which you can read in the astro-id repository.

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

### The steps, by stage

| Stage | What it says | Numbers in `data` |
|---|---|---|
| `detect` | How many light sources astro-id found, the star size, the brightest source and whether it looks like a disc (a planet or the Moon, or a bloated bright star) | `sources`, `psf_px` (star width in pixels), `brightest` `{x, y, flux, npix}`, `disc_like` |
| `solve` | Each plate-solve attempt (field size, star catalog) and its result; then the accepted solution | `attempts` `[label, fov, database, elapsed_s, result]`; the winner's `fov`, `database`, `radius_deg`; the solution's `grade`, `stars`, `rms_px`, centre, `fov_deg`, `narrow` |
| `time` | When the photo was taken, where that came from, the time zone used | `exif_raw`, `offset_applied`, `zone`, `zone_source`, `utc_offset_min`, `true_time`, `tolerance_min` |
| `site` | Whether a location was set | `site_set`, rounded position |
| `correct` | A correction astro-id made or suggests: a planet not on its predicted spot, the Moon's best-fit time, a sky below the horizon | `pred` and `src` pixels, `delta_min`, `uncertainty_min`, `clear`, `guard`, `applied` |
| `limit` | What limited the result: how many names reached the minimum confidence, and the faintest stars the photo shows | `lim_mag`, `lim_method` |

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

### Corrections
- **Planet fit:** when a bright planet's label is near, but not on, a bright disc in the photo, astro-id works out how far the clock is off from the planet's motion (`delta_min`, with `uncertainty_min`). If the fit is clear and the clock was not confirmed by you, it places the planet on its disc and times the Moon and other planets from it (`applied`). `guard` names the check that stopped a fit from being applied (for example too near the Moon, on a catalog star, wrong brightness, too short a track).
- **Folder clock:** after a folder is solved, step 2 (Time) may offer **Use ...**: one clock offset for the whole folder from all its photos' planet and Moon fits, with outliers left out.
- **Sky below the horizon:** the stars in the photo were below the horizon at the photo's time and place, so the clock or location is wrong.

### The limits
- **Confidence:** each name scores 0 to 100; the viewer shows names at or above the viewer's slider (65 when it opens). Without a location, planets and the Moon are capped; without a time, they are only candidates.
- **`lim_mag`:** the faintest stars the photo shows (bigger = fainter = deeper). A deep-sky object much fainter than this is judged unlikely to be visible and scores low, unless astro-id sees an extended patch of light at its spot.

## 4. Common problems and fixes

| What you see | Likely cause | What to do |
|---|---|---|
| "Not solved", all attempts fail, field 2 to 10° | Narrow-field catalog missing | Install ASTAP's D50 catalog; `astro-id check` should then show "(also D50)" |
| "Not solved", very few sources | Clouds, haze, a bright Moon, a short exposure or a daytime photo | Use a longer exposure or a darker frame. Photos with a daytime shutter speed (faster than 1/30 s) are skipped by the page unless you click **Solve it** |
| "Not solved" on a very wide or fisheye photo | Lens distortion at the edges | Try a crop of the centre, or a photo taken with a longer lens |
| Planet or Moon label beside the real one, stars right | Camera clock or time zone wrong | Set the clock offset in step 2 (or accept the planet fit's suggestion), then plate solve again |
| Planets "candidate" only, low scores | No time in the photo, or no location | Set the time (step 2) and location (step 1) |
| A galaxy you can see has no label | Low confidence on a narrow field, or the minimum confidence too high | Lower the viewer's slider; check `lim_mag` and the galaxy's score |
| A nebula name on a bright Milky Way patch | Only possible on a narrow field (10° or less): a compact patch of light sits at the nebula's catalog centre with no bright star near it, so astro-id counts it as seen | Check the name's score and the photo; on a dense Milky Way field treat a nebula name as a guess |
| Labels on the wrong stars everywhere | A false match | Check `grade` and `stars`; a grade C with few stars may be wrong; report it with the debug info |

## 5. Report a problem

If the assistant thinks astro-id itself is wrong, open an issue in the astro-id repository with the debug info, the photo if you can share it, and what you expected.
