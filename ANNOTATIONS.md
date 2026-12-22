# astro-id annotation conventions (Facet photo annotations, payload v1)

**The payload format belongs to Facet.** Its spec and validator live in Facet's `db/annotations.py` (module
docstring + `validate_payload`; for now on the `feat/photo-annotations` branch, later in Facet's `docs/VIEWER.md`
and `plugins/examples/annotations.schema.json`). This file only lists what astro-id puts into that format. The
sidecar sends it with `PUT /api/photo/annotations` when Facet has that route (see `facet_plugin/README.md`).

## What astro-id writes

- `source`: `"astro-id"`; `version`: `1`; `title`: `"Sky annotations"`.
- `image`: the full-resolution JPG frame (`width`, `height`) as stored in the file, EXIF Orientation not applied. Every
  coordinate is in that pixel space, also when the solver read the RAW (`solve_source: raw`). Since 0.15.0 a payload sent
  to Facet, which shows photos upright, uses the pixels of the upright photo when EXIF Orientation is not 1: `width` and
  `height` are swapped for 5 to 8, the labels are placed anew, and `image.upright: true` says so. Without that mark the
  pixels are the stored ones, as in every local sidecar.
- `legend`: one line, e.g. `2026-11-07 21:57 PST ±15 min · ASTAP grade A · 2452 stars`.
- `groups`, in this order: `constellation` (Constellations, on), `planet` (Planets & Moon, on), `catalog`
  (Messier / NGC / IC, on), `asterism` (Asterisms, on), `star` (Stars, on since 0.8.1).
- `metrics`: one, `{"key": "mag", "label": "Max magnitude", "min": -5, "max": 15, "step": 0.5, "default": 15,
  "direction": "max"}`; items carry `values.mag` (V magnitude) when known.
- `score`: `{"label": "Confidence", "min": 0, "max": 100, "default": 65}`; item `score` = the engine confidence.
- Items: every identified object at every level (stars to mag 6.5). Planets, Moon, Sun and stars are `point`;
  catalog objects with a size are `circle` (`r` in px); constellations and asterisms are `lines` (segments sampled
  along the sky great circle about every 1.5 degrees, projected through the SIP-corrected solution, clipped to the
  frame, rounded to 0.1 px) with `label_at`. A named star whose own bloated disc the photo shows (B-G7) is a
  `point` placed on that disc with `r` = a ring round it; other stars keep `r` 10. `id` is the slugged tag; `member_of` is the `id` of the cluster or
  asterism item a star belongs to.
- Labels are plain names; the score is never in the label.
- Label places (astro-id, 2026-11-16; additive, Facet keeps unknown fields): astro-id lays the labels out at
  Facet's label size (font 1.3 % of the long edge, 0.58 font sizes per character) so no two overlap, none covers
  another marker and none runs past the frame. `label_at` = [centre x, baseline y] of the label, on every `lines`
  item and on every point/circle item shown by default (Facet today places point labels itself and ignores it
  there). `label_hidden: true` when no spot fits (the marker still draws); `label_text` when only a shorter form
  fits (`M45`, `NGC 869`, `M. Tranquillitatis`). Items shown by default are placed first. A hidden `lines` item
  keeps its centroid `label_at`, so a Facet that ignores `label_hidden` still draws its name there.
- Size: under about 500 KB (the lowest-confidence items are dropped first). Facet caps a row at 2 MB / 20 000 items.

## Top-level `quality` (astro-id, 2026-11-11)

The sidecar adds the engine's per-frame metrics as a top-level `quality` object next to `items` (fields in
`CONTRACT.md` v1.1: `detected`, `matched`, `measured`, `fwhm_px`, `elongation`, `roundness`, `background`, `noise`,
`grade`, ...). Facet keeps unknown fields and the viewer ignores it; it is data about the frame, never an overlay
item. An unsolved frame gets no annotation row (a row astro-id wrote earlier is removed).

## Top-level `capture` (astro-id 0.13.2, 2026-12-21)

Beside `quality`, the time, zone and site rule the labels were computed with (`CONTRACT.md` "capture"):
`time_utc`, `utc_offset_min`, `zone`, `time_rule`, `zone_rule`, `camera_time`, `correction_s`, `tolerance_min`,
`confirmed`, `site_rule`, and `site` `{lat, lon, elev_m}` only when the folder opts in (`share_site = true`; default
off; without it the `calibration` site step goes without its position too). Facet keeps unknown fields; it lets Facet and the user see, and correct, the time a photo's Sun, Moon and planet
labels assume. Not an overlay item. Facet's v1 validator accepts it as an extra top-level field (checked by
`tests/test_facet_golden.py` against Facet's `db/annotations.py`); Facet keeps it but does not show it yet (Facet
PLUGIN_BOUNDARY v0.6.12 "Proposal A"). The same block is in the CLI frame result and the standalone sidecar.

`tests/fixtures/annotation_golden.json` is a full example (synthetic frame), validated against Facet's
`validate_payload` by `tests/test_facet_golden.py`.

## Local sidecar (standalone mode, 2026-11-18)

With no Facet, the local photo source stores what it would send to Facet in `<photo file name>.astro-id.json` next to
the photo: `{"version": 1, "tags": [...], "annotations": {"<source>": <payload above>}}`. The payload is exactly the
one in this file; the file is the source of truth and the local database only indexes it. A photo with no tags and no
labels has no sidecar. The folder's site stays in the folder's `astro-id.toml`.
