Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Photo stack: one picture from many photos

Status: done 2026-12-22 on branch `photo-stack`, waiting for merge.

**Goal (the owner):** a new engine that combines photos, leaves bad shots out, and can be shared by other programs.
First user: astro-rig, live while it takes photos.

**What exists was checked first.** No maintained library with a permissive licence does live stacking of drifting JPEGs with
outlier removal. reproject (24 to 37 s a photo) and ccdproc work in batches; astroalign fits shift, turn and scale only; Siril
and ALS are GPL; DeepSkyStacker needs a list saved by its own program. So only the pixel work is new, on numpy and scipy;
star detection, star matching, quality, cull rules and solving are astro-id's own. No new dependency.

**Decisions**
- Star matching first, plate solving only for the reference and when matching fails: a solve took 14 to 23 s on a laptop.
- Cubic polynomial between photos: an affine fit is 26 px off in the corners of a 24 mm photo after 1 degree of drift.
- Quality is measured on the middle half of the photo: a quarter of the time, and corners show the lens, not the focus.
- `review` and `reject` are both left out; a person can overrule each photo.
- The reference must be sharp but may have few stars: quality grade B wants 100, which a sparse field does not have.
- Outliers go in a second pass over the files, each photo against the mean of the others: memory does not grow.

- What stays in place while the stars move (lamps, roofs) is dropped before matching: otherwise lamps can win the match.

**Review** (independent, 2026-12-22): changes needed, all made: crumbs after taking photos out, lamps matched as stars, sparse
fields taken for cloud, solves that could not help, one error costing the stack, clean pixels clipped in small stacks. Each
has a test.
Second review: ready for a first try with a camera lens and open sky; its further points are fixed too, with tests: a strip of
sky over dark or lit ground, one bad early photo at a telescope, an interrupted last pass, photos without a measurable star
width, a second try for a solver that ran out of time. Left: files are not written under a temporary name first.

**Not done:** RAW input, darks and flats, drizzle, a mosaic larger than the reference photo.
Where two trails cross in a small stack both can stay.

**Tests:** `tests/test_combine.py`.