# astro-id user guide

astro-id looks at a night-sky photo, works out where in the sky it points, and names what is in it. This guide is
for the photographer first. Part 1 gets you from install to labeled photos. Part 2 explains how it works and what
the numbers mean.

![A 20 mm photo of Orion rising, before and after astro-id: constellation figures and names drawn on the copy](img/hero.jpg)

**Part 1, for the photographer**

1. [What it does](#1-what-it-does)
2. [Requirements and one-time setup](#2-requirements-and-one-time-setup)
3. [Your first photo](#3-your-first-photo)
4. [Reading the result](#4-reading-the-result)
5. [Time and place](#5-time-and-place)
6. [Moon close-ups](#6-moon-close-ups)
7. [Bigger libraries: Facet (experimental)](#7-bigger-libraries-facet-experimental)
8. [When it goes wrong](#8-when-it-goes-wrong)
9. [Privacy](#9-privacy)

**Part 2, details for the curious**

10. [How it works](#10-how-it-works)
11. [What confidence really means](#11-what-confidence-really-means)
12. [Limits and known issues](#12-limits-and-known-issues)
13. [Open source](#13-open-source)
14. [Thank you](#14-thank-you)
15. [Languages](#15-languages)

Commands are shown as `uv run astro-id ...`, run from the astro-id folder. They are the same on Windows, Linux and
macOS; only the paths differ.

**Supported in 1.0.0:** a desktop or laptop computer running Windows, macOS or Linux: the command line, the page in
a desktop browser (`astro-id serve`) and the Facet add-on. Phones and tablets are not supported in 1.0.0, and the
Android app and its bridge in this repository are experimental and not part of the release. What changed:
[CHANGELOG.md](../CHANGELOG.md).

# Part 1, for the photographer

## 1. What it does

- It finds where a night-sky photo points by matching its stars to a star catalog. This is called plate solving.
- It names what is in the frame: constellations, the Sun, Moon and planets, named stars, asterisms (Orion's Belt,
  the Sickle of Leo) and Messier, NGC and IC objects.
- Every name gets a confidence from 0 to 100.
- It draws the names on a copy of the photo (sky labels). Your original photo is never changed.
- It runs from the command line, as a page in your browser on one folder at a time, or inside the
  [Facet](https://github.com/ncoevoet/facet) photo library.
- A separate command, `astro-id moon`, names the maria, craters, ranges and Apollo sites on a close-up of the Moon.

It is not a telescope controller, a star-chart app or a photo organizer. A simple stacker for JPEGs of one field is included (`python -m astro_id.combine --help`).

## 2. Requirements and one-time setup

### What you need

| What | Minimum | Notes |
|---|---|---|
| Computer | Windows, macOS or Linux | a desktop or laptop; phones and tablets are not supported in 1.0.0 |
| Python | 3.12 | |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | any recent | installs astro-id and runs it |
| ASTAP command-line solver | 2026.10.30 | the plate solver, by Han Kleijn. ASTAP versions are dates |
| ASTAP star database W08 | required | wide fields, about 20 degrees and up |
| ASTAP star database D50 | optional | telephoto fields under about 20 degrees (for example 85-200 mm on full frame); D20, D05, V50, H18 or G05 also work |
| Internet | first run only | the reference catalogs download once |
| Photo size | long edge about 2400 px or more | smaller copies may not solve |

The minimums are kept in one place in the code; [REQUIREMENTS.md](REQUIREMENTS.md) repeats them with how each is
detected.

### Install astro-id

```sh
git clone https://github.com/raysalem/astro-id.git
cd astro-id
uv sync
```

### Install ASTAP and its star database

ASTAP and its databases are on the [ASTAP page](https://www.hnsky.org/astap.htm) and
[SourceForge](https://sourceforge.net/projects/astap-program/files/).

**Windows** (per user, no admin rights): unzip `astap_cli.exe` from `astap_command-line_version_win64.zip` into
`%LOCALAPPDATA%\astap\`, then install W08 into the same folder:

```powershell
.\w08_star_database_mag08_astap.exe /VERYSILENT /SUPPRESSMSGBOXES /SP- /DIR="$env:LOCALAPPDATA\astap"
```

**Linux** (Debian/Ubuntu; ASTAP also offers .rpm, Arch and .tar.gz builds):

```sh
sudo apt install ./astap_amd64.deb ./w08_star_database_mag08_astap.deb   # both install to /opt/astap
```

**macOS:** install `astap.pkg` (Intel) or `astap_M1.pkg` (Apple silicon) and `w08_star_database_mag08_astap.pkg`
(right-click, Install; on macOS 15.1 and later allow them under System Settings, Privacy & Security). On Apple
silicon sign ASTAP once, then tell astro-id where both are:

```sh
codesign --force -s - /Applications/ASTAP.app/Contents/MacOS/astap
export ASTAP_PATH=/Applications/ASTAP.app/Contents/MacOS/astap
export ASTAP_DB=/usr/local/opt/astap
```

If you shoot with a telephoto lens, install the D50 database too.

### Download the catalogs and check

```sh
uv run astro-id setup
uv run astro-id check
```

`setup` downloads the reference data once (it needs internet) and prints where it found ASTAP and its databases.

**In the field.** Run `setup` at home first; after that no internet is needed. To be sure nothing goes online, put
`--offline` before the command (`uv run astro-id --offline solve <folder>`) or set `ASTRO_ID_OFFLINE=1`. A missing
data file is then named instead of downloaded.
It exits 3 when ASTAP or a dataset is missing.

`check` prints one line per requirement: a check mark is fine, a cross is required and failing (with what to do),
`!` is optional or unknown. It exits 0 when every required check passes, 1 otherwise. If your copy answers
`invalid choice: 'check'`, update it with `git pull`.

astro-id looks for ASTAP in `ASTAP_PATH` (the program or its folder), then `%LOCALAPPDATA%\astap`,
`%ProgramFiles%\astap`, then `PATH`. The star database comes from `ASTAP_DB` or the program's folder.

## 3. Your first photo

### The simplest way: labeled copies

- **Windows:** drag a photo, several photos or a folder onto `astro-label.cmd` in the astro-id folder.
- **Linux or macOS:** `./astro-label.sh photo.jpg`.
- **Any system:** `uv run astro-id label <photo-or-folder>`.

Each photo gets `<name>_astro.jpg` next to it: a copy with the constellation figures and names drawn in.

- `--out sidecar` writes `<name>.astro.json` instead (the objects, confidence, positions and annotations).
- `--out both` writes both.
- `--to <folder>` puts the results elsewhere.

Running it again skips photos that already have their output. Exit code 0 means labeled (or already done), 1
nothing labeled, 2 a setup or usage problem.

Time and place are optional here. Stars, constellations and deep-sky objects are named without them; see
[Time and place](#5-time-and-place).

### Try the examples

The repository ships five sky photos in `examples/`:

```sh
uv run astro-id solve examples/
```

Results go to `examples-annotated/`: a labeled copy per photo, `astro-id-report.csv` (one row per object) and
`astro-id-results.json` (the full results). Compare with [the examples page](../examples/README.md).

### The page in your browser: `astro-id serve`

For a folder from one night, the page is the easiest way to work:

```sh
uv run astro-id serve "<folder>"
```

It opens the page in your browser at `http://127.0.0.1:<port>/`. The address works only on this computer. Give no
folder to choose one in the page ("Browse with File Explorer...", "Previous runs", or type a path). `--no-browser`
only prints the address; `--port N` picks the port.

The page walks three steps. **Plate solve needs nothing filled in**: load a folder and press Solve.

| Step | What you do |
|---|---|
| 1. Folder info (optional) | Closed until you open it. Only for the Sun, Moon and planets: folder notes, a site (paste coordinates or a Google Maps or Google Earth link, or type a place name, then **Preview** and **Save location**; **From photo GPS** offers the photos' own GPS; **Remove site** takes a folder's saved site away again, standalone only) and the camera clock (the **Real time** of the reference photo or an **Offset**). See [Time and place](#5-time-and-place). |
| 2. Plate solve | One button. Each photo is saved beside it as soon as it is solved, and its row shows what was found. **Stop** ends the run after the photo in hand. Click a row to open the photo in the viewer. |
| 3. Export labeled copies | Optional: JPG copies with exactly the labels the viewer shows, in `<folder>-annotated`. |
| Culling | Optional, last: suggests keep, review or reject per photo (sharpness, trailing, star count). Advice only. |

There is no save button. The setup is saved with the folder whenever you change it, and every solved photo is saved
as it finishes.

Good to know:

- **One folder at a time.** Only the photos directly in the folder are read; subfolders are not loaded. The page
  names subfolders that hold photos, one click each.
- **Where results live.** Each photo gets `<photo>.astro-id.json` beside it (its tags and sky labels). The folder
  gets `astro-id.toml` (notes, location, clock offset and choices; plain text you can edit). Move or copy the folder and its labels go with it.
  The list of previous runs lives in two small databases in `%LOCALAPPDATA%\astro-id` (Windows) or your system's
  user data folder; deleting them loses only that list.
- **Daytime photos are skipped.** A photo with an exposure shorter than 1/30 s is marked "skipped: not a night-sky
  photo". Each row has **Skip** or **Solve it**.
- **Speed.** Step 2 offers Full resolution (default, most accurate), Fast (a half-size copy; in tests 3 of 6 large
  photos no longer solved) and Coarse-to-fine. A folder is solved about 4 photos at a time on a PC with 16 or more
  logical cores.
- **Undo what Astro saved...** (step 2) removes Astro's tags and labels for the folder, also those an earlier run
  (another computer, an older version) left in the `.astro-id.json` files. Your photo files are never changed.
- **One tab.** The page works from one browser tab at a time. Refresh (F5) always works, also after astro-id was
  restarted. After a restart the page asks for F5 before it solves or saves anything in a folder you chose in it.
- **The version** shows in the header as `astro-id-X.Y.Z-sha`: the version, then the git commit (`+` means
  uncommitted code). Hover it for the release date.

### The command line: `astro-id solve`

```sh
uv run astro-id solve <photo-or-folder>               # name the objects, write labeled copies + CSV
uv run astro-id solve <folder> --offset +1h05m        # the camera clock was 1 h 05 min slow
uv run astro-id site <folder>                         # pick the observing site on a map -> astro-id.toml
uv run astro-id solve <folder> --json > results.json  # full results as JSON
```

Results go to `<folder>-annotated` (change it with `--overlay-dir`). `--overlay-scores` adds the confidence after
each name; `--no-overlay-lines` leaves out the stick figures; `--no-overlay` makes no copies.

`--solve-source raw` solves from the RAW file with the same name instead of the JPG (`auto` uses the RAW when there
is one). Labels always line up with the JPG. RAW is slower and usually not better.

`solve` exits 0 when the run finished, even if some photos did not solve (they are in the report), and 2 for a
usage error. Every option is in the [reference](REFERENCE.md#all-options); the file formats and exit codes are in
[CONTRACT.md](../CONTRACT.md).

## 4. Reading the result

> **Two numbers.** Solve check = how accurate the plate is; confidence = how visible the object is in this photo.
> The Solve check is one answer per photo (grade A, B or C: is the sky match right?). The confidence is one number
> per name (can you actually see it here: bright enough over this sky, big enough in pixels, not cut by the edge or
> the horizon?). One is never multiplied into the other. Details in [section 11](#11-what-confidence-really-means).

### Colours and tiers

| Tier | Confidence | Label colour | Meaning |
|---|---|---|---|
| high | 80 and up | green | plainly visible in this photo |
| likely | 65 to 79 | amber | probably visible, or only predicted where it should show; 65 is the default cut |
| candidate | under 65 | gray | faint, small or hidden by this sky; check it yourself |

A Sun, Moon or planet on an unconfirmed clock is drawn gray and not tagged whatever its confidence (it is "held"):
the photo may show it, but its place rests on a time nobody checked ([section 5](#5-time-and-place)).

### The report

Open `astro-id-report.csv` in a spreadsheet. The columns you will use most:

| Column | Meaning |
|---|---|
| `file` | the photo |
| `solved` | whether the photo solved |
| `grade` | how well the whole photo matched the star catalog: A, B or C (see [section 11](#plate-accuracy-how-sure-the-sky-match-is)) |
| `object`, `kind` | the name and what it is |
| `confidence`, `tier` | 0-100 and the tier above |
| `taggable` | whether it would become a tag under the tag policy (false for a held body) |
| `position_err_px` | plate accuracy at that object: how far its label may sit from it, in pixels |
| `held` | `clock` when a Sun, Moon or planet name rests on a clock that is not confirmed |
| `true_time`, `time_source` | the time used and where it came from |
| `error` | why a photo did not solve |

Every object is listed whatever its confidence; you decide where to cut.

### In the page

- **Counts.** Step 2 shows, per photo, how many Stars, Constellations, Moon & planets and Deep sky objects it named.
  The note above the table says the cut it counts at ("Counts are names at confidence ≥ 65, saved with this
  folder") and carries a slider to change it. The cut is saved with the folder (`min_confidence` in its
  `astro-id.toml`, 65 unless set).
- **The viewer.** Click a row to open the photo with its labels. The side panel has six tabs; click one (or focus
  the tab bar and use the arrow keys). The page remembers the last tab.
  - **Labels:** **Plate accuracy** (how well the photo's stars matched the catalogue, one answer per photo, for
    example "weak but checked: 15 stars, fit 2.88 px"), then **Show names with confidence ≥** (confidence = how
    visible each object is in this photo), the show scores and Info on photo ticks, Label priority and the colour key.
  - **Location:** this photo's site (its name, or latitude and longitude), the elevation when known, and where it
    came from (the rule: "your site for this photo", "from the XMP file", "the photo's own GPS", "the folder's site"
    or none). A photo that records its own GPS shows it as **Photo GPS**, with "not used by this solve: solve again"
    when it was solved before astro-id used it. **Set for this photo** gives this photo its own site (saved in its own
    file, see [Per photo](#remember-it-one-file-per-folder-one-file-per-photo)); **Clear** removes it. **Site for all photos: Folder info** opens step 1.
  - **Time:** **Camera says** the time in the photo (always kept); **Camera** the camera that took it; **Your offset** the folder's
    correction and the time used, or "not applied" when the offset is for another camera; **Rule** which rule gave
    the time ("your time for this photo", "from the XMP file", "camera time + folder offset (NIKON D5500)", "dated
    from the planets", "this computer's clock", ...); **Set for this photo** the real time of this one photo (and its
    zone), with **Clear**;
    **Time zone** and where it came from (the photo, the site, the folder or this computer); **Sky check** whether the Moon or a planet on this photo agrees or suggests
    another time, what dated it, or that nothing in this photo pins the time (with the folder's Auto words
    when another photo pins it); **Folder** the warning when the folder mixes cameras or nights (shown only when a
    photo of the folder shows the Sun, Moon or a planet). **Time for all photos: Folder info** opens step 1. After a
    change, **Solve again** sits right there.
  - **Plate:** Plate accuracy, stars matched, fit error, the centre (RA and Dec), the field size and the scale in
    arcseconds per pixel, and **Solve again** with its result line.
  - **Export:** the step 3 ticks (stick figures, confidence numbers, info box; changing them here changes them
    there) and **Export this photo**, which writes one labeled copy into the "-annotated" folder. **More in step 3**
    opens step 3 (step 5 in Facet).
  - **Notes:** the Solver notes and **Copy solver notes**.

  Under the photo, **Photo notes** holds your notes for this photo (saved in its own file); they also show in the
  info box. An XMP file's description is shown beside them, read only.

  The info box on the photo (date, site, plate, camera) folds to a small **Info** chip with its × button; in a window
  narrower than about 560 px it starts folded so it does not cover the labels. Tap **Info** to open it; **Info on photo** (or I) hides it.

  The slider decides which names are drawn; it changes nothing saved. The header says how many names are shown at
  that confidence and, when it differs, the confidence the photo list counts use (what is saved). **Faintest star** shows only stars at least that bright (1 = the brightest
  few, 4.5 = every named star). Export draws what the viewer shows.
- **Label priority.** One list in the side panel (and in the Facet panel's step 4) holds every label group in the
  order its names are placed. Each row has a tick that shows or hides the group (Stick figures sits under
  Constellations, Faintest star under Stars); an unticked row is dimmed and keeps its place. Drag a row by its grip
  or its empty space to reorder (or focus it and use the arrow keys); clicking a tick or a name only toggles it.
  Higher groups win. Inside a Messier, NGC or IC circle the higher group keeps its names: put Messier / NGC / IC
  above Stars to see "M45 Pleiades", or Stars above it to see the cluster's stars. The ticks and the order are saved
  with the folder.
- **Minimize panel.** The **»** chevron at the top of the side panel, the **Minimize panel** button in the
  viewer's header or the **P** key shrinks the panel to a thin strip on the right that keeps the **«** chevron and
  the tab letters; the photo takes the rest. Click the chevron, a tab letter, **Expand panel** or press P to bring
  it back. The page remembers the choice. In a window about 760 px wide or less the panel sits under the photo, its tab bar
  scrolls sideways, and minimizing leaves only the tab bar.
- **Info on photo.** A small box in the photo's top-left corner gives the time used and where it came from (from
  the photo, photo + folder offset, set for this photo, dated from the planets, or assumed: this computer's clock),
  the site (its name, else latitude and longitude, else "no site set"), the plate (centre RA and Dec, field size),
  the Plate accuracy and the shot settings (focal length, f-number, ISO, exposure). Each line shows only when
  known. The **Info on photo** tick in the side panel (or the **I** key) hides it; the page remembers that too.
  Its small button folds it to an **Info** chip; I or the tick bring the whole box back.
  Export never draws it.
- **Zoom.** Roll the mouse wheel over the photo (or pinch on a trackpad) to zoom in about that point,
  up to 8x; drag to move around. Double-click zooms in 2.5x, and again back to the whole photo. The **+**, **−** and
  **Fit** buttons in the photo's bottom-right corner and the **+**, **-** and **0** keys do the same. The labels grow
  with the photo. A new photo starts whole; at the whole photo, rolling the wheel down scrolls the page and rolling it up zooms in.
- **Solve again.** In the viewer's header and in the Plate tab: solves only the photo on screen again with the
  folder's current settings (time, site, solve mode), saves it like any solve and redraws its labels, box and notes.
  It waits while the folder is solving.
  On a photo not solved yet it reads **Solve this photo** (and the photo says "Not solved yet"): no labels are
  missing, there are none yet.

## 5. Time and place

**You never need to enter time or place; add them only if a photo shows the Moon or planets.** Stars,
constellations and deep-sky objects come from the plate solve alone. A wrong clock or no site never removes them.
When a solved photo shows the Sun, Moon or a planet, a line above the results says so and opens 1. Folder info.

The Sun, Moon and planets are always computed. A missing time or place is a question of accuracy (where the body
is), not of how visible it is, so it never lowers their confidence:

| Missing | What happens |
|---|---|
| a clock offset or a confirmed time | the body is **held**: shown with its confidence, drawn gray, never tagged |
| a site | the body is placed from the Earth's centre (the Moon can be about 1 degree off; its `position_err_px` says so) and nothing is checked against the horizon |

Any offset, even an empty one ("the clock was right"), lifts the hold. So does the photo itself: a bright planet it
plainly shows on its own disc, or a body a clock or date fit placed, is not held. No default site is ever assumed.

### The camera clock

The offset is how much to add to the camera's time to get the true time. `+2559d11h08m` means add 2559 days, 11
hours and 8 minutes; `-1h30m`, `90m` and `2559d 11:08` also work. The tolerance (default 15 minutes) says how well
you know it; a wide window lowers the confidence of planets and of objects near the horizon.

In the page, the Time part of 1. Folder info is one small table for the folder's reference photo (the first by camera time):

| Row | What it shows |
|---|---|
| Camera says | the time the camera wrote, or "no time in the photo" |
| Your correction | one box with a switch: **Real time** (the true date and time of the reference photo) or **Offset**. Both save the same offset. Empty means the clock was right. In a folder with photos from more than one camera, **For camera** says which camera the offset is for (see below) |
| Sky fine-tune (Auto) | after a solve, what the Moon or a bright planet measured on top of your correction (the photo named when it is one). Too loose to refine your time (wider than the folder's tolerance): said so, no button. Agrees: said so. A fit from a photo whose time zone is only this computer's guess (no site, no zone in the photo): said so, no button, because it measures the zone difference and not the clock. Otherwise **Use**, which then says what it changed (the offset, the tolerance, the camera) and to solve again |
| Used | the time the reference photo is solved with |

**An offset is for one camera clock.** Two cameras are rarely off by the same amount, and a fit on one camera's
photo says nothing about another's. When a folder holds photos from more than one camera, Folder info shows **For camera**
(the camera with the most photos first, or the one saved) and the offset applies only to that camera's photos; the
others keep the time their camera wrote (their Sun, Moon and planets are held) and the viewer's Time tab says "not
applied". Auto only fits from the photos the offset is for, and **Use** sets the camera it came from. A folder that
mixes cameras or nights gets a warning in Folder info and in the Time tab, when one of its photos shows the Sun,
Moon or a planet: put each outing in its own folder (below), or give the odd photos their own time.

Don't know the real time? **Read the camera's clock now** lets you type what the camera shows right now (if its
clock has not been changed since) and computes the offset.

A photo with no time at all whose brightest sources are planet discs gets its date from the planets (between 1990
and 2040). The notes say so, for example "date found from Mars and Jupiter".

If a photo's own stars were below the horizon at the recorded time, the clock or the site is wrong. The photo gets
a warning, its stars stay named, and the Sun, Moon and planets stay held until you fix the offset.

### The site

Give a site in 1. Folder info, with `--site lat,lon[,elev_m]`, or with `uv run astro-id site <folder>` (it opens
Google Maps; right-click the spot, copy the coordinates, paste them). An estimate is enough. The elevation is
optional: type it after the coordinates (`lat, lon, elev`), or a Google Earth URL carries it; without one it is
unknown, computed at 0 m, and never looked up online (0.15.1).

Tick **Send the site's coordinates with the labels** in 1. Folder info only if you want the position in the labels
sent to Facet (`share_site`, off by default): anyone who sees those labels can then see where you were.

A photo that records its own GPS (a phone, a camera with GPS or a phone link) is solved at that position, with the
altitude it records (else 0 m; a photo's own position is never looked up online). The folder's site is for the
photos without one. The site also gives the time zone when nothing better does (next section).

### The time zone: one per photo

Every wall time of a photo (its camera time, a time you set, Facet's corrected date, an XMP time) is read in one
zone, the first that applies: a time you typed with its own offset (`+02:00`), the photo's own `timezone`, the
camera's own EXIF offset (OffsetTimeOriginal, written by phones and newer cameras), the folder's **camera clock zone**
(`timezone`), the zone of an XMP copy of the camera time, the site's zone, this computer's zone. The Time tab names
the one used.

A camera left on UTC or on your home zone while you travel is a zone, not a clock error: put that zone (`UTC`,
`Europe/Paris` or `+02:00`) in the folder's **Camera clock zone**, and keep **Clock offset** for a clock that is
actually wrong. A time in the hour the clocks skip in spring does not exist and is read one hour later; one in the
hour they repeat in autumn happened twice and the first is used. Both are flagged (Time tab "Clock change" and a
warning).

### Facet mode: Facet owns the time and the place

With Facet, **Set for this photo** (Time and Location tabs) writes to Facet when Facet lets astro-id do it (the
add-on installed with `astro-id facet install --capture-write` on a Facet that has the "Capture time and place"
permission), so the photo has one time and one position, Facet's. Facet keeps no zone: a time typed with an offset is
sent as the camera clock's time (the photo's zone, else the camera's EXIF offset, else the folder's zone); with none
known it stays in astro-id's file. Facet keeps a position the photo's camera recorded: then yours stays in astro-id's file and the message
says so. Without that permission it is kept in astro-id's file as before, and when Facet holds a different correction
the tab shows **Yours / Facet's**, "using yours". Clear removes astro-id's own copy; it never resets Facet's.

### Remember it: one file per folder, one file per photo

Two plain-text files, both optional and both read automatically. **The folder file holds what is common to the
folder; a photo's own file holds what is true for that one photo and wins over the folder's.** The page writes
them as you change things; you can also write or edit them in any text editor.

#### Per folder: `astro-id.toml`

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

`clock_camera` limits the offset to that camera's photos; without it the offset applies to every photo. Only the
file in the photo's own folder applies; parent folders are never read. Command-line flags override it. A folder
that still has an older `astro-id.json` keeps working: it is read, and the first save writes `astro-id.toml` and
renames the old file to `astro-id.json.bak`. A file with a typing mistake is never overwritten: the page shows the
problem and saves nothing until it is fixed. Comments you add are not kept when the page saves the file.

#### Per photo: `<photo>.astro-id.toml`

Beside the photo, named after it (`IMG_0102.JPG.astro-id.toml`). The viewer's **Set for this photo** writes it; it
is not the results file `<photo>.astro-id.json`.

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

An XMP file beside the photo (`<photo>.xmp` or `<photo>.JPG.xmp`, as darktable and Lightroom write them) is read
too, never written: its capture time (only when it differs from the camera's), its GPS position and its description
(shown as notes). A sidecar that Facet exported after you corrected a photo's time there says so (`facet:DateState` =
`set`): the corrected time counts as the real time even in a standalone folder, and the camera's own time (and the
correction, such as `+3m`) is shown beside it. In Facet mode the same corrected time comes from Facet itself, and the
photo's Time tab shows "Camera says", "Corrected in Facet" and the rule "Facet's corrected time". Facet times are the
camera's local wall time (no zone), read with the folder's or the site's zone like the camera's EXIF time.

**Which value is used, one rule** (the viewer's Rule line says which one applied):

| | First found wins |
|---|---|
| Time | the photo's own file > the folder file's `[photos]` entry > Facet's corrected date (in Facet) > the XMP time > camera time + the folder's clock offset (if the camera matches) > camera time as is > dated from the planets > this computer's clock |
| Place | the photo's own file > the folder file's `[photos]` entry > Facet's location (in Facet) > the XMP GPS > the photo's own GPS > the folder's site > none |

The time zone comes from `--timezone`, else the photo's own `timezone`, else the folder file, else the zone the
photo records, else the site's zone, else your computer's; a photo with its own site uses the zone it records, then
that site's zone, before the folder's.

### One folder per outing, or one folder for all

astro-id sets the location and the camera clock per folder, and lets one photo override both. How to sort your
photos depends on your camera:

- **Photos carry GPS and the right time** (most phones; cameras with GPS or a phone link): keep them in one folder,
  even across outings. Each photo uses its own GPS and time.
- **No GPS, or a wrong camera clock** (most cameras): make one folder per outing, so each can have its own location
  and offset. 30 photos from 10 spots become 10 folders.
- **Two cameras on one outing:** give each camera its own folder; their clocks are usually off by different amounts.
  If they stay in one folder, the offset applies only to the camera chosen under **For camera**.

Mixing outings without GPS in one folder puts every photo at that folder's place and clock: planets and the Moon
land in the wrong place and drop to low confidence (nothing at their spot) or go missing. Star and deep-sky names are not affected.
For a few odd photos, **Set for this photo** in the viewer is enough.

## 6. Moon close-ups

A close-up of the Moon has no stars to solve, so it has its own command:

```sh
uv run astro-id moon <photo> --time 2026-11-20T06:00Z --site 32.6,-116.3
```

It finds the disc, tells a phase from an eclipse, works out how the Moon is turned, and writes `<name>_moon.jpg`
with the maria, large craters, mountain ranges and Apollo sites named on the lit part, each with a confidence.

![Part of a NASA Moon frame labeled by astro-id moon](img/moon-labeled.jpg)

- **Size matters most.** The disc in pixels is about `focal length (mm) x 9.1 / pixel pitch (µm)`. Maria need about
  60 px across; big craters like Tycho about 250 px; 40 km craters about 550 px. When the disc is too small the
  command says what it can name.
- **How the Moon is turned** comes from `--north-angle DEG` (where celestial north points, degrees
  counter-clockwise from up; add `--mirror` for a star diagonal), else the photo's time and site with the camera
  assumed level, else a fit of the dark maria (needs a clean, large disc).
- **Limits.** This is a first version. An eclipsed or thin-crescent Moon needs the photo's time. The Moon must be
  whole in the frame. It is not in the Facet panel yet.

`--json` prints everything. Four NASA test frames with results are in
[examples/moon](../examples/README.md#moon-photos-moon); details in the
[reference](REFERENCE.md#moon-features-astro-id-moon).

## 7. Bigger libraries: Facet (experimental)

**Which Facet works how (checked 2026-12-26):**

| Facet | `astro-id facet sync` with a login | `astro-id facet sync` with an add-on token | `astro-id facet install` and the Astro panel |
|---|---|---|---|
| Released Facet 1.34.0 / 1.35.0 | works: solve, tags, sky labels on Facet's photo page, Undo | does not work: its add-on tokens grant only reading photos and setting GPS | does not work: no add-on panel |
| Facet master with #714 (not released yet) | works | works (astro-id 1.0.1): tags, sky labels, GPS and Undo with a token that holds only astro-id's rights | the manifest installs; the panel still needs the add-on supervisor (Facet #505) |
| A Facet build with the supervisor (below) | works | works | works, with `facet install --supervisor` |

With a released Facet, run `uv run astro-id facet sync` and sign in with your Facet password. With Facet master
(#714): run `uv run astro-id facet install --facet-data ...`, turn add-ons on, mint an add-on token for astro-id on
Facet's Add-ons page, then run `uv run astro-id facet sync` with `FACET_URL` and `FACET_TOKEN` set to it. A stock
Facet allows an add-on token 30 writes a minute: a big save slows down to that pace and loses nothing. The Astro
panel waits for a Facet release with the supervisor (Facet issue #505).

**Experimental.** Add-on support is not in upstream Facet yet. It lives on the
[`wip/photo-page-layout`](https://github.com/raysalem/facet/tree/wip/photo-page-layout) branch of
[raysalem/facet](https://github.com/raysalem/facet). Some details depend on the Facet version; the panel falls back
to older behaviour by itself. astro-id 1.0.0 was tested against Facet `facet-1.33.1` (add-on contract
PLUGIN_BOUNDARY v0.6.12) and, through `facet sync`, against released Facet 1.34.0; astro-id 1.0.1 through
`facet sync` with an add-on token against Facet master `ed267a298` (#714).

If you keep a large library, [Facet](https://github.com/ncoevoet/facet) is the organizer and astro-id runs inside it
as the **Astro** panel. You can then search your library by what is in the sky (type `orion` or `jupiter`).

### Install the add-on (once)

```sh
uv run astro-id facet install --facet-data "<Facet data folder>"                # stock Facet (master with #714)
uv run astro-id facet install --facet-data "<Facet data folder>" --supervisor   # a Facet build with the panel
```

On Windows the data folder is usually `$env:LOCALAPPDATA\Facet\data`. This writes one file,
`<facet data>/addons/astro-id/addon.json`. By default it holds only what a stock Facet reads: the id, name,
version, `facet_api` and the permissions (reading photos, tags, sky labels, GPS). `--supervisor` adds what a Facet
build with the add-on supervisor needs to start the panel. Then turn on `"addons": {"enabled": true}` in that
folder's `scoring_config.json` (astro-id never edits it) and restart Facet. "Astro" appears on Facet's Add-ons page.
With `--supervisor`, if Facet refuses the add-on, install again with `--older-facet` too. Remove it with
`uv run astro-id facet uninstall --facet-data ...`.

With the supervisor, Facet starts and stops astro-id itself; you run no command and type no password after the
install. `uv run astro-id check --facet URL` also checks the Facet side.

### What it writes in Facet

| Kind | What Astro does |
|---|---|
| Tags (words that describe the image) | adds only status tags: `plate-solved` or `plate-solve failed`, and `astro-review` if you ask |
| Object tags (what an add-on finds in the image) | writes the sky objects it names, such as `orion` or `jupiter`, at or above **Save object tags at confidence ≥** (default 65) |
| Sky labels (annotations) | every object found, drawn over the photo while the panel is open and **Sky labels on this photo** is On |
| Album tags, people tags | does not touch them |

What is tagged by default: constellations, Sun, Moon and planets, Messier/NGC/IC objects to magnitude 6, and
asterisms; not single stars ([tag policy](REFERENCE.md#tag-hierarchy-and-tag-policy)). An older Facet stores object
tags as ordinary tags.

### The panel

Open Astro after an import ("After import, open: Astro") or any time from the Add-ons page; it works on what Facet
shows or the photos you ticked. The steps are those of the page in [section 3](#the-page-in-your-browser-astro-id-serve),
plus **3. Results** with **Save to Facet** and **4. Sky labels on the photo** (Export becomes step 5). Solving writes nothing; **Save to
Facet** does. Saving again writes only what changed.

**Undo what Astro saved...** under the save line removes Astro's object tags, status tags and sky labels from the
ticked photos or everything loaded, after one confirmation. Your own tags stay. From the command line,
`uv run astro-id facet undo` does the same for everything astro-id wrote, from its own ledger. A save that was
stopped half way (closed, crashed) is finished or undone cleanly: astro-id notes what it is about to write before
it writes it.

The add-on updates itself when its files change: the panel shows "Updating Astro…" and carries on. If it asks for
one restart, click **Stop**, then **Open** on Facet's Add-ons page.

### Annotations and MCP

- **Annotations.** The sky labels are stored in Facet as a photo annotation payload (groups, items, a confidence
  score per item). What astro-id puts in it is in [ANNOTATIONS.md](../ANNOTATIONS.md); the format belongs to Facet.
  The same payload sits in each photo's `.astro-id.json` in standalone use, so other tools can read it.
- **MCP connection.** The add-on talks to Facet over Facet's MCP endpoint with the add-on token Facet gives it
  (plain HTTP for older Facets). The wiring is in [CONTRACT.md](../CONTRACT.md); the
  [reference](REFERENCE.md#facet-add-on-sidebar-inside-facet) covers the add-on and the stand-alone
  [Facet sidecar](REFERENCE.md#facet-sidecar-astro-id-facet-).

## 8. When it goes wrong

### Common problems

| You see | Do this |
|---|---|
| A photo does not solve | Run `uv run astro-id check`. Wide frames need W08, telephoto frames D50 too. Cloud, a bright Moon, light pollution, a very short exposure or trailing leave too few stars. Another photo of the same sequence may solve. |
| "too few stars at this size ...; use a larger copy" | Solve the original, or a copy with a long edge of 2400 px or more. |
| Moon and planets are gray and not tagged (held) | The clock offset is missing: [section 5](#5-time-and-place). |
| A planet label sits beside the planet | The clock or time zone is off. Use the sky fine-tune in 1. Folder info if it offers one, or set the photo's time in the viewer. |
| "no capture time, only the time its file was last changed" | An editor or export removed the capture time. Set the photo's real time in the viewer; until then the Sun, Moon and planets are held. |
| "the photo is black or nearly black" | Nothing to solve: check the exposure, or whether the lens cap was on. |
| ASTAP not found | `uv run astro-id check` says what it found. Set `ASTAP_PATH` and run again. |
| Nothing shows on the photo in Facet | Click **Save to Facet**; turn **Sky labels on this photo** On; check the confidence slider and the groups. |
| "Astro needs one restart to update" | On Facet's Add-ons page click **Stop**, then **Open**. |

Last resort for a photo ASTAP cannot solve: set `ASTROMETRY_API_KEY` and astro-id retries on nova.astrometry.net (a
downscaled copy is uploaded as a private submission). `--no-fallback` turns it off, and so does `--offline`.

### Solver notes

In the viewer, **Solver notes** is the side panel's **Notes** tab (the **Solver notes** link beside the photo's
name selects it, and expands the panel when it is minimized). It holds three tiers:

1. **What happened**, in plain words: the result, the most likely cause, the next step and how far to trust the
   solve (the Solve check).
2. **Steps**: what astro-id did, in order, each marked ok, note or problem.
3. **Fine details**: the solve facts and the raw numbers.

**Copy solver notes** copies all three as JSON (the debug info). You can paste it into an AI assistant:
[Debug a photo with an AI assistant](DEBUG-WITH-AI.md) has the prompt and explains every field. On the command
line, `uv run astro-id solve <photo>` prints the same steps.

### How to file a ticket

Tickets go to the [astro-id Issues page on GitHub](https://github.com/raysalem/astro-id/issues). Please include:

1. **Your setup:** the output of `uv run astro-id check`, and your operating system.
2. **The version id:** from the page header, or `uv run astro-id --version` (both print `astro-id-X.Y.Z-sha`).
3. **The debug info:** in the viewer, **Solver notes** > **Copy solver notes**, pasted into the ticket. It holds no
   folder paths and no position (only where the site came from, for example "from the folder"), only the photo's
   file name; rename the photo first if that matters to you.
4. **What you expected and what you saw**, in one or two sentences. For example "M31 is in the corner but has no
   label".
5. **The photo, only if you are willing to publish it.** Issues are public. The debug info alone is often enough.

## 9. Privacy

- **Solving runs on your computer.** After setup, astro-id works offline. `--offline` before the command, or
  `ASTRO_ID_OFFLINE=1`, blocks everything in the next list that astro-id itself sends or downloads.
- **What goes online, and only when you use it:**
  - the first-run catalog downloads (and the ASTAP files you install yourself);
  - the position sent to Facet with the sky labels: never, unless the folder says `share_site = true` (the
    `capture` block then carries it; otherwise only where the site came from);
  - a place name typed in 1. Folder info: only the typed text goes to OpenStreetMap;
  - Google Maps and Google Earth open in your browser; astro-id fetches nothing from Google;
  - the astrometry.net fallback, only when `ASTROMETRY_API_KEY` is set (a program that uses astro-id as a library
    must also ask for it): a downscaled copy of the photo is uploaded
    as a private submission.
- **The page** listens only on `127.0.0.1`, this computer.
- **Your photos are never changed.** astro-id writes copies, a small `.astro-id.json` beside each photo and the
  folder's `astro-id.toml` (and a `<photo>.astro-id.toml` when you set one photo's time, site or notes). In Facet it writes only its own tags and sky labels (and a location if you save one).

# Part 2, details for the curious

## 10. How it works

1. **Detect.** The photo is turned to grayscale (at half size from a 6000 px long edge) and the stars are found at
   several smoothing scales, so sharp stars and soft discs both work.
2. **Solve.** ASTAP matches the star pattern to its database (W08 or D50). Wide fields solve a central crop first;
   when that fails, a ladder of field sizes is tried. The solve needs no time or place.
3. **Refit.** The crop's solution is grown to the whole frame: catalog stars are matched outward from the centre and
   a distortion model is fitted, so the corners of a 20 mm frame are usable.
4. **Identify.** Constellations, stars, asterisms and deep-sky objects come from the fit. The Sun, Moon and planets
   are computed for the photo's time and place and checked against bright sources at their predicted spots.
5. **Score.** Each object gets its confidence ([section 11](#11-what-confidence-really-means)).

More detail: [How it solves](REFERENCE.md#how-it-solves).

## 11. What confidence really means

**Solve check = how accurate the plate is; confidence = how visible the object is in this photo.**

These are two different questions, and astro-id answers them separately. One is never multiplied into the other:

- **Plate accuracy: is the sky match right, and how far may a label sit from its object?** One answer per photo,
  the Solve check, plus a position error per object.
- **Visibility: can this object actually be seen in this photo?** One number per object, the confidence: is it bright
  enough over this photo's sky (light pollution, twilight, exposure), big or compact enough in pixels, detected at its
  spot, not cut by the frame edge or the horizon?

A photo can have a perfect plate and still hold objects at 0. That is not a contradiction: they are where the plate
says, but this photo does not show them.

### Plate accuracy: how sure the sky match is

The solve is graded from the number of catalog stars matched and how tightly they fit:

| Grade | Rule | Solve check |
|---|---|---|
| A | 100 or more matched stars, fit error 1 px or less | trustworthy |
| B | 30 or more matched stars, fit error 2 px or less | trustworthy |
| C | fewer, or a looser fit; also a narrow field checked against only a few catalog stars | weak but checked |

The page shows it in Solver notes, as "Solve check: trustworthy (924 stars matched, fit error 0.18 px)", and the
side panel and the info box on the photo call it Plate accuracy ("good: 924 stars, fit 0.18 px"). The
CSV has it in the `grade` column. A grade C narrow field is often right: it is C because a telephoto frame holds few
catalog stars, not because the fit is doubtful. A grade C plate is accepted only after it passes a check that a
chance match would fail.

Per object, plate accuracy is `position_err_px`: how far the label may sit from the object, from how well the
matched stars around that spot fit. For the Sun, Moon and planets it also holds how far they move over the clock
tolerance, and without a site the Moon's geocentric error (up to about 1 degree). And a Sun, Moon or planet on a
clock nobody confirmed is **held**: shown, drawn gray, never tagged ([section 5](#5-time-and-place)).

### Visibility: how plainly this photo shows the object

```
confidence = 100 x detectability x margin   (capped at 100)
```

| Factor | Question it answers |
|---|---|
| Detectability | does the photo show it? 1 when it is detected at its spot: a star the fit matched, a nebula or galaxy whose glow the photo plainly shows, a planet on its own disc. Otherwise: is it bright enough for this photo's sky (its faintest stars)? |
| Margin | is it partly out of frame? Is it within 3 degrees of the horizon (only with a confirmed time and site)? |

Special cases:

- **Only predicted.** An object the photo does not detect at its spot, however bright it should be, is at most 79
  (likely): its place comes from the catalog and the plate, not from the photo.
- **Constellations** score on their stick-figure stars in the frame that the photo shows, and on how much of the
  figure the frame covers.
- **Planets and the Moon** read 100 on their own disc. With nothing at their spot they score half their
  detectability; a bright one with no source near its spot is not in this photo there and reads 0.

### A worked example: photos 06, 05 and 04

**06, Hyades and Pleiades (golden test photo).** The plate grades C here (B in another run): few catalog stars, a
looser fit. **Aldebaran reads 100**: it is a 0.87 magnitude star, matched at its catalog spot, part of the Taurus
figure the photo shows. Before 0.12.16 it read 92, only because the plate's grade was multiplied into it. The grade
still shows, once, in the Solve check; it says nothing about whether you can see Aldebaran.

**05, morning twilight (example photo, grade A).** Jupiter, Mars, Leo and the Sickle of Leo read **100**. The
planets sit on their own bright discs, and the Sickle's stars are matched. The same photo also holds objects whose
positions are known just as well, but which the bright twilight sky hides: the Beehive cluster M44 reads **24** and
the galaxies M65 and M66 read **0**. Same plate, same accuracy; the difference is how plainly this photo shows them.

**04, Orion rising (example photo, grade A).** Orion's Belt and the Pleiades read 100, Orion 95. The Orion Nebula
M42 reads **79**: bright enough to show over this sky, but astro-id does not detect its glow apart from the
surrounding stars, so it stays "only predicted" (likely, not high).

The scores come from a run of astro-id 0.12.16 ([examples/expected.json](../examples/expected.json) holds the
asserted ones). Scores may move by a few points with another ASTAP or catalog build.

So read them like this:

- **Solve check** tells you how accurate the plate is: whether to trust where the labels are at all.
- **An object's confidence** tells you how visible that object is in this photo. 0 does not mean "wrong place"; it
  means "it should be there, but this photo does not show it".

### What confidence is not

- **Not a probability.** 80 does not mean "right 4 times in 5". It is a score with fixed cuts: 80 high, 65 likely.
- **Not the cull grade.** Culling's **Cull grade** (A, B, C) is photo quality: sharp, round stars and plenty of them.
  It says nothing about whether the names are right. That is a third, separate measure.

The full factor table: [Confidence scale](REFERENCE.md#confidence-scale).

## 12. Limits and known issues

- **It needs stars.** Cloud, a sky too bright to show stars or a frame filled by the Moon will not solve.
- **Photos need a long edge of about 2400 px or more.** Smaller copies may not solve.
- **Telephoto frames need D50.** With only W08, a narrow field will not solve.
- **The extreme corners** of very wide or fisheye frames may stay unlabeled.
- **One folder is one setup.** One location and one clock offset per folder; no automatic grouping by camera or
  night.
- **The Moon command** is a first version and is not in the Facet panel yet.
- **Facet add-on support** needs a Facet build with add-ons (experimental, [section 7](#7-bigger-libraries-facet-experimental)).
- **No phones or tablets in 1.0.0.** Use the page in a desktop browser. The Android app and its bridge
  (`android-app/`, `bridge/`) are experimental and not part of 1.0.0.

Known open issues are tracked in [GitHub Issues](https://github.com/raysalem/astro-id/issues); the ones open at
1.0.0 are listed in [CHANGELOG.md](../CHANGELOG.md#known-limits) (older records: [ISSUES.md](archive/ISSUES.md)). One a user can meet: when a re-solve fails on a photo,
its label file keeps the earlier solve's labels, so the viewer can still draw them while step 2 says "not solved".

## 13. Open source

- **License:** the code is MIT ([LICENSE](../LICENSE)). The example photos are not MIT: see
  [examples/README.md](../examples/README.md#license). Third-party data and tools keep their own licenses.
- **Contributing:** report bugs as in [How to file a ticket](#how-to-file-a-ticket). For code, the tests and CI are
  in [TESTING.md](TESTING.md); developer setup in [SETUP.md](SETUP.md); every option in [REFERENCE.md](REFERENCE.md).
- **Interfaces for other tools:** [CONTRACT.md](../CONTRACT.md) (JSON output, exit codes, session events, add-on
  wiring) and [ANNOTATIONS.md](../ANNOTATIONS.md) (the sky-label payload).

## 14. Thank you

astro-id stands on the work of others. Full credits and terms: [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

| Who | What astro-id uses |
|---|---|
| Han Kleijn, [ASTAP](https://www.hnsky.org/astap.htm) | the plate solver and its star databases (you install them) |
| ESA, the Hipparcos Catalogue | star positions and magnitudes ("Credit: ESA") |
| NASA JPL, DE421 ephemeris | positions of the Sun, Moon and planets |
| Mattia Verga and contributors, [OpenNGC](https://github.com/mattiaverga/OpenNGC) | Messier, NGC and IC objects |
| IAU Working Group on Star Names | proper names of bright stars |
| The [Stellarium](https://stellarium.org/) team | constellation stick figures |
| IAU WGPSN and USGS, Gazetteer of Planetary Nomenclature | lunar feature names and positions |
| NASA NSSDCA | Apollo landing-site positions |
| NASA's Scientific Visualization Studio | the four Moon test frames |
| The [Astrometry.net](https://astrometry.net/) project | the optional fallback solver |
| The Python libraries: astropy, numpy, scipy, skyfield, pillow, rawpy (LibRaw), requests, timezonefinder, tzdata, mcp | everything in between |

If you publish labeled copies, credit Stellarium for the figures and OpenNGC for the deep-sky names.

## 15. Languages

This guide and the other docs are in English only.

The 0.13 preview shows the panel in English only and hides the language menu. Language files for Français,
Deutsch, Italiano, Español, Português, 简体中文, 日本語 and 한국어 exist, but translation is done once per release, so
they come back with a release that has been translated in one pass. Sky object names, the command line and some
error messages stay English.
