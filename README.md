# astro-id

**Point your camera at the sky. astro-id tells you what you caught.**

Every constellation, planet and galaxy in your photo, named and scored. Find Orion, Jupiter or the Pleiades in your
own photos, automatically.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) [![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/) [![CI](https://github.com/raysalem/astro-id/actions/workflows/ci.yml/badge.svg)](https://github.com/raysalem/astro-id/actions/workflows/ci.yml)

Works standalone from the command line, or with the [Facet](https://github.com/ncoevoet/facet) photo library: `astro-id facet sync` works with released Facet 1.34.0; the in-Facet Astro panel needs a Facet build with add-ons ([guide, section 7](docs/GUIDE.md#7-bigger-libraries-facet-experimental)).

**No Facet needed for the panel either:** `uv run astro-id serve <folder>` opens the session panel (plate solve with nothing to fill in, optional folder info for the Moon and planets,
a photo viewer with the labels, export) on one folder of photos at a time on your own computer, at `http://127.0.0.1:<port>/`
only. Each solved photo is saved in a small `.astro-id.json` file beside it. It is not a photo organizer (Facet is); it
works on one folder at a time. See [the guide](docs/GUIDE.md#the-page-in-your-browser-astro-id-serve). Something wrong on a photo? [Debug it with an AI assistant](docs/DEBUG-WITH-AI.md).

**Who it's for**

- People who photograph the night sky with a camera on a tripod and want to know what they caught: no telescope or
  star charts needed.
- Photographers who keep a library ([Facet](docs/GUIDE.md#7-bigger-libraries-facet-experimental) users) and want to search photos by what is in the sky.
- Tinkerers who want the results as files (labelled copies, a JSON per photo) or over a documented contract.

<p align="center">
  <img src="docs/img/hero.jpg" width="860" alt="Two copies of a 20 mm night-sky photo of Orion rising over trees, side by side. Left: the plain photo. Right: the same photo with constellation stick figures for Orion, Taurus, Auriga, Gemini and Perseus, green and amber labels for the Pleiades, M42, Aldebaran, Capella and Uranus, and a legend with the solve time and grade.">
  <br><sub>Same photo, before and after astro-id.</sub>
</p>

<p align="center">
  <a href="docs/img/demo.mp4"><img src="docs/img/demo.gif" width="640" alt="Looping animation: the plain photo of Orion rising gains its labels (112 objects found); then a panel slider 'Only names at confidence' steps 65, 80, 95 and the drawn names thin from 19 to 16 to 10; then group checkboxes switch on Constellations (5 names), Messier / NGC / IC (17) and all groups with Stars (67)."></a>
  <br><sub>From a plain photo to named objects, and the controls for what is shown. <a href="docs/img/demo.mp4">Full 40 s video (MP4)</a>: setting the location and the clock offset, how approximate they may be, confidence and groups.</sub>
</p>

<table>
  <tr>
    <td width="33%"><img src="docs/img/gallery-1.jpg" width="100%" alt="Before and after of a wide-field photo above a power line: Cassiopeia's W, Cepheus, Perseus, Auriga and the Double Cluster labelled, the Little Dipper outlined in pink, the Pleiades at the right edge."></td>
    <td width="33%"><img src="docs/img/gallery-2.jpg" width="100%" alt="Before and after of a deep-blue pre-dawn sky over trees and a power pole: the Winter Triangle in pink, Canis Major with Sirius and M41, Orion's Belt and Sword, Lepus and Puppis labelled."></td>
    <td width="33%"><img src="docs/img/gallery-3.jpg" width="100%" alt="Before and after of a bright morning-twilight sky with only a few stars: Jupiter and Mars labelled beside the Sickle of Leo, with Leo, Cancer and Hydra outlined."></td>
  </tr>
  <tr>
    <td><sub>Cassiopeia, Perseus and the Double Cluster.</sub></td>
    <td><sub>Sirius and Orion before dawn.</sub></td>
    <td><sub>Jupiter and Mars in morning twilight.</sub></td>
  </tr>
</table>

More: [the Milky Way through Cepheus](examples/annotated/02-milky-way-cepheus_astro.jpg) and all five [examples](examples/README.md).

## Quick start

Runs on a desktop or laptop with Windows, macOS or Linux. Phones and tablets are not supported in 1.0.0; the
Android app in `android-app/` is experimental and not part of the release ([what is new](CHANGELOG.md)).

Needs Python 3.12+, [uv](https://docs.astral.sh/uv/getting-started/installation/) and the
[ASTAP](https://www.hnsky.org/astap.htm) plate solver with its W08 star database
([install steps](docs/GUIDE.md#2-requirements-and-one-time-setup)). Then:

```sh
git clone https://github.com/raysalem/astro-id.git && cd astro-id
uv sync
uv run astro-id setup     # downloads the reference catalogs once
uv run astro-id check     # verifies the whole setup
uv run astro-id solve examples/
```

The labeled copies, `astro-id-report.csv` and `astro-id-results.json` appear in `examples-annotated/`.

Your own photos:

- **Simplest:** on Windows drag a photo or a folder onto `astro-label.cmd`; on Linux/macOS run
  `./astro-label.sh photo.jpg`; or `uv run astro-id label <photo-or-folder>`. Each photo gets a labeled copy
  `<name>_astro.jpg` next to it.
- **The page:** `uv run astro-id serve <folder>` opens plate solve, a viewer and export in your browser; time and place are optional folder or per-photo info.
- **The Moon:** `uv run astro-id moon <photo> --time 2026-11-20T06:00Z --site 32.6,-116.3` names the maria, craters,
  ranges and Apollo sites on a close-up ([Moon close-ups](docs/GUIDE.md#6-moon-close-ups)).

![Part of a NASA Moon frame, labeled by astro-id moon](docs/img/moon-labeled.jpg)

*Crop of a labeled NASA Moon frame (NASA's Scientific Visualization Studio, public domain); more in [examples/moon](examples/README.md#moon-photos-moon).*

Time and place only matter for the Sun, Moon and planets: stars, constellations and deep-sky objects are named
without them ([why](docs/GUIDE.md#5-time-and-place)). You never need to enter them; when a photo shows the Moon or
planets, add them per folder (`astro-id.toml`) or per photo (`<photo>.astro-id.toml`), both plain text.

**How confidence works:** two numbers, never mixed. The Solve check says how accurate the plate is (one answer per
photo); each name's 0-100 confidence says how visible that object is in this photo
([more](docs/GUIDE.md#11-what-confidence-really-means)).

## Docs

- **[User guide](docs/GUIDE.md)**: setup, first photo, reading the result, time and place, the Moon, Facet,
  troubleshooting and [how to file a ticket](docs/GUIDE.md#how-to-file-a-ticket), then how it works and what
  confidence really means.
- [Reference](docs/REFERENCE.md): every option, `astro-id.toml`, how it solves, the confidence scale, tags, culling,
  sessions, RAW, stacking, the Facet sidecar and add-on, the astrometry.net fallback.
- [Requirements](docs/REQUIREMENTS.md): supported platforms, minimum versions and `astro-id check`.
  [Debug a photo with an AI assistant](docs/DEBUG-WITH-AI.md).
- [Changelog](CHANGELOG.md): what 1.0.0 does, what changed and its known limits.
- Formats: [CONTRACT.md](CONTRACT.md) (JSON output, session events, add-on wiring), [ANNOTATIONS.md](ANNOTATIONS.md)
  (sky-label payload).
- Development: [SETUP.md](docs/SETUP.md) and [TESTING.md](docs/TESTING.md) (suites, CI, the example check, the
  golden reference against Astrometry.net).

## Data sources and licenses

Catalogs download on first run; the only third-party data stored in this repository is public domain (a list of
lunar feature positions and four NASA test images). Who made what astro-id uses:
[Thank you](docs/GUIDE.md#14-thank-you); full credits and terms: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
Labeled copies carry Stellarium figures and OpenNGC names: credit them if you publish.

Code: MIT, copyright (c) 2026 Ray Salem, see [LICENSE](LICENSE). Example photos © Ray Salem. All rights reserved.
They are included to demonstrate and test astro-id; the MIT license does not cover them (see
[examples/README.md](examples/README.md)). Third-party data and tools keep their own licenses.
