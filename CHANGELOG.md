# Changelog

## 1.0.1 (2026-12-26)

astro-id works as an add-on of Facet master with #714 (not released yet) through `astro-id facet sync` with an
add-on token that holds only astro-id's rights. The Astro panel still needs Facet's add-on supervisor (Facet #505).

### Fixed

- **Location for a folder or album** goes through Facet's `set_location` (a dry run, then the real run); older
  add-on builds still get `set_gps`. Before, a stock Facet answered "Unknown tool: set_gps" (#40).
- **Faster saves and undo:** one tag call per photo with all its tags, not one per tag, and Facet's limit of 30
  writes a minute is waited out instead of giving up. 5 example photos: save 166 s to 31 s, undo 184 s to 56 s
  (50 s of it one wait for Facet's limit) (#41).
- **`astro-id facet undo`** runs the same undo as the panel (#41).
- **A save stopped half way** (closed, crashed) is finished or undone cleanly: astro-id notes what it is about to
  write before it writes it. A tag you typed yourself is never removed (#42).
- **Facet's version** shows with an add-on token instead of "unknown" (#43).
- **`astro-id facet install`** writes the manifest a stock Facet reads (id, name, version, facet_api, permissions);
  `--supervisor` writes the panel's full manifest for a Facet build with the supervisor (#44).
- **A photo that failed after its plate solved** (for example out of memory) is reported failed, not solved with
  no objects (#45).

## 1.0.0 (2026-12-23)

The first stable release, for desktop and laptop computers.

### What astro-id does

astro-id looks at a night-sky photo, works out where in the sky it points (plate solving, with the ASTAP solver)
and names what is in it: constellations and their stick figures, the Sun, Moon and planets, named stars,
asterisms and Messier, NGC and IC objects. Every name gets a confidence from 0 to 100. It draws the names on a
copy of the photo and never changes the original. `astro-id moon` names the maria, craters, ranges and Apollo
sites on a close-up of the Moon.

You can use it three ways:

- **The command line:** `astro-id label`, `astro-id solve`, `astro-id moon`, `astro-id check` and the
  drag-and-drop helpers `astro-label.cmd` (Windows) and `astro-label.sh` (Linux, macOS).
- **The page in your browser:** `astro-id serve <folder>` opens plate solve, a photo viewer with the labels and
  Export on one folder at a time, on your own computer only (`http://127.0.0.1:<port>/`).
- **The Facet add-on:** the Astro panel inside the [Facet](https://github.com/ncoevoet/facet) photo library, which
  makes your library searchable by what is in the sky.

### Supported platforms

- **Supported:** Windows, macOS and Linux on a desktop or laptop computer, with Python 3.12 or newer, uv and
  ASTAP 2026.10.30 or newer with its W08 star database ([requirements](docs/REQUIREMENTS.md)). The page is for a
  desktop browser window.
- **Facet:** `astro-id facet sync` with a login works with released Facet 1.34.0 (checked 2026-12-24). The add-on
  (`facet install`, the Astro panel) was tested against Facet `facet-1.33.1` with the add-on contract PLUGIN_BOUNDARY
  v0.6.12; it needs a Facet build with add-ons, which upstream Facet does not ship yet ([guide, section 7](docs/GUIDE.md#7-bigger-libraries-facet-experimental)).
- **Not supported in 1.0.0:** phones and tablets. The Android app (`android-app/`) and its bridge (`bridge/`) are
  experimental, are not built or tested with this release, and their build runs only when started by hand.

### Highlights since the 0.x line

- **Plate solve that needs nothing filled in.** Plain JPEGs, web copies, processed frames and narrow telephoto
  fields solve; when the first tries fail, a ladder of field sizes is tried. A wide-field solve that
  could be a chance match is refused instead of being graded C.
- **Two numbers, never mixed.** The Solve check says how accurate the plate is (one grade per photo); each name's
  confidence says how plainly this photo shows that object. Deep-sky objects and bright stars are judged on the
  light the photo actually shows, constellations on their stars in the frame.
- **Time and place only where they matter.** Stars, constellations and deep-sky objects need neither. For the Sun,
  Moon and planets, one capture model decides each photo's time and zone: its own GPS and EXIF time, a per-folder
  clock offset or zone, or the planets themselves when a photo has no time of its own. A file's edit time is never
  taken as the time a photo was taken.
- **Folder and photo info as plain text.** One `astro-id.toml` per folder and one `<photo>.astro-id.toml` per photo
  hold the site, the clock and your notes; the page writes them for you, and Remove site takes a saved site away.
- **The page.** One folder at a time: plate solve with progress and Stop, a photo list with thumbnails, star,
  constellation and planet counts, exposure, ISO and lens, sorting, and Solve the photos left after a stop.
- **The viewer.** Labels drawn at screen size, Label priority by drag, Faintest star, an info box (date, site,
  plate, camera) that folds to a chip, a side panel that minimizes, arrow keys between photos, Solve this photo /
  Solve again, Undo, and now zoom (wheel, trackpad pinch, buttons, keys, double-click, drag to pan).
- **Debuggable results.** Each photo keeps its decision trail and calibration notes (Solver notes, Copy solver
  notes), and [a guide](docs/DEBUG-WITH-AI.md) shows how to debug a photo with an AI assistant.
- **The Facet add-on.** Searchable object tags, status tags and sky labels drawn over the photo; Save writes only
  what changed; Undo removes only what Astro wrote; the add-on updates itself when its files change, and on Windows
  the processes it starts end with it.
- **Photo stack and dust check (for other programs).** `astro_id/combine.py` stacks JPEGs of one field and leaves
  bad frames out; the dust check finds spots that stay at the same sensor place across different views of the sky.
- **Safer downloads and an offline switch.** Catalogue files are checked before they are kept, a damaged one is
  fetched again, nothing is uploaded unless you ask, and `astro-id --offline` blocks all network use.
- **One version id everywhere.** The page header and `astro-id --version` print the same `astro-id-X.Y.Z-commit`.
- **A shared core.** The solving and naming code lives in `astro_id/core/`, which imports nothing else of astro-id
  and uses no network.

Fixed in this release (they close when this release reaches `main`): GitHub issues #3 to #20, #22 to #32, #35 and
#38. #21 (remove a folder's saved site) is done for the page and the command line; in Facet mode it waits on a
Facet change.

### Known limits

Open issues ([all issues](https://github.com/raysalem/astro-id/issues)):

- #21 In Facet mode a folder's saved site still cannot be removed, only replaced (Facet has no way to clear a
  position yet).
- #33 Album scope: step 1 badge names the first folder's site; scope dropdown jumps back after Save location.
- #34 Standalone: re-solve keeps an earlier run's tags; small status leftovers after restart and Undo.
- #36 Windows: parallel solve workers outlive their parent when it is killed.
- #37 Panel leftovers from the 0.17.3 GUI pass (for example the "Done ... all saved" line stays after Undo until
  the page is reloaded).

Not yet proven in the field:

- The photo stack's rule that tells a passing cloud from lamps that stayed lit, and the dust check's handling of
  trees, are tested on built test frames but not yet on a real night of photos.
- The Moon command is a first version and is not in the Facet panel.

More limits (photo size, telephoto star database, fisheye corners): [guide, section 12](docs/GUIDE.md#12-limits-and-known-issues).
