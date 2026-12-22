# core: the shared part of astro-id

A picture in, a plate solution out; a solution in, named objects, an annotation payload and a labeled picture out.
It imports nothing else of astro-id, never uses the network and does nothing at import
(`tests/test_core_boundary.py` checks all three). The public names are the ones in `__init__.py`; the rest is internal.

```python
from astro_id import core

sol = core.plate_solve("frame.jpg", focal_mm=20)     # or a Pillow image, a uint8 RGB array, a 0-255 gray array
if sol.solved:
    found = core.identify_objects(sol, when, site=core.Site(lat, lon, elev_m))
    payload = core.annotation_payload(sol, found, time=when)      # ANNOTATIONS.md v1
    core.draw_labels("frame.jpg", payload).save("labeled.jpg")
```

- **Needs:** `numpy scipy astropy pillow skyfield` (`uv sync --only-group core`), the ASTAP program with a star
  database (`ASTAP_PATH`, `ASTAP_DB`, or a usual install folder), and the catalogue files.
- **Catalogue files:** in `$ASTRO_ID_DATA`, else the per-user cache. `core.missing_catalogs()` lists what is not there.
  `astro-id setup` downloads them; the core itself raises `CatalogMissing`. A program that wants its own downloads
  passes a function to `core.set_fetcher`.
  Files are checked when read; a damaged one is fetched again, or named in `CatalogMissing`.
- **RAW files:** decode them first, without rotation, and pass the array.
- **Pixels:** every coordinate is a pixel of the picture as stored; EXIF Orientation is not applied. 16-bit and float
  pictures are scaled.
- **Ending a solve:** `plate_solve(..., time_limit_s=30, cancel=event, near=(ra, dec))`. A stopped solve is unsolved, with
  an `error` that starts with `stopped:`. `near` (degrees) is where the search starts.
- **Versions:** `core.__version__` covers the public names only (semantic versioning; while it is 0.x, a minor bump may
  break a caller). Pin a commit and read that number when you move the pin.

## Left to make it a separate repo
1. Copy this folder with its history (`git filter-repo --path astro_id/core --path-rename ...`; the files came here by
   `git mv`), give it a name and a `pyproject.toml` with the five packages above.
2. Move the tests that only need the core (they import the old paths today) and the notices in
   `THIRD_PARTY_NOTICES.md` for the catalogues and constellation lines.
3. Move ANNOTATIONS.md, the format `annotation_payload` writes.
4. In astro-id, depend on the new package and turn `astro_id/core/` into a forwarder, as `astro_id/solve.py` is now.
