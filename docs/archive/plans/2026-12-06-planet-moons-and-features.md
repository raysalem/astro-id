Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Planet moons and planet features (owner 2026-12-06)

Status: draft, waiting on one owner yes (narrow-field catalog download).

Owner ask: "identify other moons plus other markers, example Jupiter cloud ... red ball cloud" (the Great Red Spot), tested on real photos of planets with their moons and crowded constellations.

## Finding from the first test photos (2026-12-06)
Three free-licence photos solved on this PC: Jupiter with moons (300 mm), Mars + Jupiter, Hyades + Pleiades. None solved. Cause: only the wide-field star catalog (W08, fields over ~20 deg) is installed; telephoto and cluster frames need the narrow-field catalog (ASTAP D50, fields ~0.2 to 6-10 deg). `astro-id check` already warns about it.

## Plan
| Step | What | How (standard used) | Owner |
|---|---|---|---|
| 0 | Install D50 | the ASTAP site's D50 package, after the owner's yes | agent |
| 1 | Moons in solved photos | when a planet is in frame, place its major moons (Io, Europa, Ganymede, Callisto; Titan, Rhea; Triton) from the standard low-precision theories in Meeus, *Astronomical Algorithms* ch. 44 and 46; no extra download. Each moon is checked against a detected star-like dot near its predicted spot before it is named (confidence like other objects). | agent |
| 2 | Jupiter close-up mode | like `astro-id moon`: fit the disc, find the equator from the belts or the moons, then mark the belts (NEB, SEB) and the Great Red Spot. The Spot drifts in longitude, so its position comes from the latest JUPOS/ALPO measurement (a small setting, updated by the owner or fetched). | agent |
| 3 | Tests | the downloaded photos stay in the /dev test copy only (licences need credit; not in the public repo); synthetic fixtures for the repo. | agent |
