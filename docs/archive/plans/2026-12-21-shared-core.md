Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: a shared core, then a partition of the rest

Status: in progress (branch `shared-core`, from `dev` 0.13.3, 89f6b2a). Not pushed.

Brief (owner 2026-12-21): "clean up astro-id, to allow for easy code share, could eventually make a new repo for common
code", then "you can change astro-id, to be properly partitioned too". First user of the shared code: astro-rig, a
telescope and camera controller that holds astro-id as a pinned submodule. It needs (a) a JPEG or array -> plate
solution, (b) solution -> objects, annotation payload, labeled picture. The two projects keep different goals.

Rules for the change: no behaviour change (same results, payloads, CLI), old import paths keep working, no renamed
concepts, small commits, `git mv`. Core first and complete on its own; the rest in later commits.

## Code read (step 2; text search and an `ast` script, no language server here)
Real imports before the change, only the ones that matter:

| Module | Imports | Tangle |
|---|---|---|
| `identify` | confidence, data, tagpolicy, solve, `config.Site`, `timeutil.window` | the solver reaches the folder setup code |
| `config` | tagpolicy, timeutil, folderfile, photoinfo, `sources.localstore` | setup files need the photo-source package, which needs `facet.ledger` |
| `annotations` | tagpolicy, solve, labels, `export` | `export` and `overlay` need `imageio` (RAW, EXIF) |
| `solve` | data, stars, `imageio.load_gray`, requests | the astrometry.net upload sits in the solver; a global warnings filter at import |
| `data` | requests; skyfield downloads `de421.bsp` itself | any catalogue read can go to the network |
| `glow` | `imageio` | RAW decoding inside a pixel measure |
| `session` | `cli.build_parser`, `cli.solve_files` | the library calls the command line |
| `sources` | `facet.client.FacetError`, `facet.ledger` | and `facet.serve` imports `sources`: a cycle |
| `requirements` | `facet.client` (lazy) | and `facet.serve` imports `requirements`: a cycle |

## Part A: `astro_id/core/`
Imports only itself, the standard library, numpy, scipy, astropy, pillow, skyfield. No import of `astro_id`, no network,
nothing done at import.

| Core module | From | Changed |
|---|---|---|
| `stars`, `labels`, `confidence`, `tagpolicy`, `identify`, `annotations` | same names, `git mv` | import lines only |
| `observer` | `config.Site`, `timeutil.window` | new file, two small definitions moved |
| `data` | `data.py` | downloads go through a fetcher the application sets; without one a missing file is an error |
| `solve` | `solve.py` | `solve_image` splits: the array part (`solve_gray`) is core; loading and the upload are the app's |
| `glow` | `glow.py` | `measure_image` / `measure_pixels` on pixels; the path and RAW part is the app's |
| `image` | the non-RAW halves of `imageio.load_gray`, `load_rgb_preview` | new file |
| `overlay` | `overlay.py` | draws on a picture; opening and saving is the app's |
| `view`, `render` | `export.py` | `view`: which items show; `render`: layout and drawing on a picture |
| `api` | new | the public functions, re-exported lazily by `core/__init__.py` |

App side: `solve.py`, `overlay.py`, `export.py`, `glow.py` keep the file functions (`solve_image`, `draw_overlay`,
`render`, `measure`); `nova.py` (new) holds the astrometry.net upload; `catalogs.py` (new) downloads the catalogues.

Old paths: `astro_id/<name>.py` stays as a thin forwarder (`_moved.forward`): reads, writes and deletes of an attribute
go to the core module itself, so `monkeypatch.setattr(astro_id.solve, "solve_with_astap", ...)` still changes what the
solver calls. A plain `from .core.x import *` would copy the names and such patches would do nothing. The app's own
code imports `core` directly.

## Part B: the rest
Cut the cycles, then name the groups and hold them with one test. A module moves only when that removes an import;
moving a file only to sit in a folder adds a forwarder per file and changes nothing, so those stay.

1. `fileio.py`: `write_atomic` (from `sources.localstore`), so `config` no longer reaches the sources and Facet.
2. `batch.py`: `solve_files`, `write_results_files` and the `solve` arguments (from `cli`), so `session` does not call the CLI.
3. Two small moves: `FacetError` to `sources/base.py`; `ledger.py` out of `facet/`, so `sources` does not need `facet`.
4. `requirements`: left as it is, one listed exception (a lazy import for `check --facet`); passing the probe in would change `run_checks`.
5. The allowed-imports table in `docs/DETAILS.md`, checked by `tests/test_partition.py` for every module.

## Proof
- Full suite before and after, same tests, same outcomes.
- The five frames of `examples/` (default, no site, fast, coarse-fine, stacked), the Moon frames, Export pictures and
  screen layouts, and the help texts: compared exactly before and after (only elapsed seconds and `made_by` masked).
- `tests/test_core_boundary.py`: import rule, a clean import, no network, old paths patch the real module.

## Subtasks (owner: Claude)
| # | What | Status | Review |
|---|---|---|---|
| A1 | move the pure modules, forwarders | done | reviewed (2026-12-21) |
| A2 | split solve, data, glow, overlay, export | done | reviewed (2026-12-21) |
| A3 | public API, boundary tests, `core` dependency group, docs, 0.14.0 | done | reviewed (2026-12-21) |
| B1-B5 | the partition, 0.14.1 | done | reviewed (2026-12-21) |

## Review (2026-12-21, an agent that did not write the change)
No change in results, payloads, CLI, logs or downloads. Fixed after it: the uploader and `imageio.load_gray` patch
through their old names again; `plate_solve` on tiny pictures, 16-bit gray files and an open TIFF's EXIF;
`missing_catalogs` counts an empty file; four doc lines. Left: a bad flag in a session's `extra_flags` prints a shorter
usage line on stderr (same error, same exit code).

## Open for the next dev
See "Left to make it a separate repo" in `astro_id/core/README.md`.
