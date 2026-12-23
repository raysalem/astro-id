Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Dust check: spots on the sensor, found in the alignment photos

Status: code done 2026-12-22 on branch `sensor-dust` (from `photo-stack`), waiting for the owner's test. Not connected to astro-rig yet.

**Goal (the owner):** "add the dust check for sensor and or dirt lenses during alignment".

**Idea.** An alignment takes photos in several directions. The sky changes, dust on the sensor does not.

**Decisions**
- A module of its own in astro-id, so other programs can use it; no new dependency.
- 3 different views at least; photos of one view count as one.
- Darkness counts in units of the local scatter; the limit rises when the photos are busy: each view is moved by a different amount, and
  what still lines up is chance.
- Few false spots matter more than finding every faint one.

**Measured** on one evening's photos (24 and 70 mm, f/2.8, Moon, tree and roof in the picture): 11 spots were marked by eye in
the average of 30 photos. 4 alignment photos, 8 photos, and 6 photos at two focal lengths each give the same 6 of them and nothing else;
the 5 not found are the faintest or lie in the glare of the Moon. The limits were chosen on these same photos, so another camera and evening are still
to be tried.

**Review** found: a spot in the middle of the sensor hid all others, views of a clear sky were taken for one, `--map` could write over
a photo. Fixed, with a test for each.
A second review found that a camera that stands still beside a tree counted as several views, so leaves became dust. Fixed, with a test.
**Known and left:** with fewer than 10 stars, or with many hot pixels, different views can be taken for one. The check then asks for more
photos; it does not report wrong spots. A fixed foreground smaller than 1 % of the photo is not noticed.
Only 3 views, each full of leaves, can still give a false spot (drawn photos: 4 of 6 tries gave one); more views help.

**Limits.** Sensor dust and dirt at the back of the lens look the same with one lens. Dirt on the front of the lens is haze and
is not found.

**Next:** astro-rig calls `DustCheck` after the alignment photos and shows `report().text`; try RAW photos.

**Tests:** `tests/test_dust.py`.
