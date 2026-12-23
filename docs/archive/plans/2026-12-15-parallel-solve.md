Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Faster solving with no loss: several photos at once

Status: built and reviewed, 2026-12-15. The owner asked: "do an analysis of pixel reduction before plate solving ... dont re-invent
the wheel ... the averaging should reduce noise? ... plate solving is quite slow, can it be sped up with no loss?"

## Where the time goes (measured)
Nine sky test frames (2.4 to 22 Mpx), one at a time, `astro-id solve`, cProfile plus a timer around every
subprocess:

| Part | Share | Note |
|---|---|---|
| ASTAP (the plate solver) | about 20% | mostly field-size attempts that fail before the one that solves; a solving attempt takes about 1 s |
| Star detection (`stars.detect`) | about 70% on large frames | 7 full-image passes per photo: 4 smoothing scales for the solve (`SMOOTH_SCALES`), 3 for quality (`DETECT_SCALES`) |
| Identify, refit, overlay | under 10% | |

Total: 215 s for the nine, 7 to 44 s each. astro-id used one of the machine's 24 logical cores.

## Pixel reduction (binning) before detection: standard, but not lossless here
The standard practice, which this plan follows rather than reinvents:
- Averaging a k x k block keeps a star's total light and cuts the random noise per pixel by k (Poisson/read noise adds
  in quadrature), so a star's signal-to-noise is unchanged or better once it spans more than about 2 binned pixels.
  What it costs is centroid precision and the separation of close pairs once stars fall under about 2 px.
- ASTAP bins by itself (`-z`, 0 = auto): about 2 x 2 for frames 2500 px tall or more, keeping at least 960 px.
  astro-id already passes `downsample=None`, so ASTAP's own rule applies (`solve.solve_with_astap`).
- astrometry.net's `solve-field --downsample 2|4` is recommended for big images in its README.
- astro-id already halves frames 6000 px or wider before detection (`solve.REDUCE`, `REDUCE_MIN_EDGE`).

Tried on the nine frames, every result compared with the full-resolution run (solved, grade, catalog stars, fit error,
centre, and the names at 65+):

| Change | Time | Result |
|---|---|---|
| Wide smoothing passes (3, 6, 12 px) on a 2x to 8x binned copy | 215 s to 119 s | 8 identical; frame 04 (large defocused stars) fell from grade A, 148 stars, 0.29 px to grade C, 53 stars, 2.63 px, and lost 3 names |
| Same with gentler bins (1x to 4x) | 215 s to 164 s | frame 04 still fell to grade C (19 stars) |
| Binning only the quality passes | no gain (inside run-to-run noise) | identical |
| ASTAP's 2500 px rule on astro-id's own detection | 215 s to 129 s | frame 06 no longer solved; frame 04 to grade B, frame 08 lost a name |

Conclusion: binning the detection loses accuracy on defocused or crowded frames (the centroids of the coarse
scales feed the refit), so it is not used. The averaging intuition is right for noise; the cost is position precision.

## The lossless speed-up: several photos at once
Each photo is independent (its own image, its own ASTAP run, its own output files), so a folder is solved by a pool
of worker processes. Measured on the nine frames, results compared field by field with the one-at-a-time run:

| Workers | Wall time | Results |
|---|---|---|
| 1 (before) | 215 s | |
| 4 | 108 s | all 9 identical |
| 8 | 92 s | all 9 identical (the slowest frame, 02, sets the floor on a 9-photo folder) |

Each photo runs slower when several share the machine (memory bandwidth, and 8 of the 16 cores are efficiency
cores), so the gain is about 2x at 4 workers and flattens past that. Larger folders gain more, because no single
photo sets the finish time.

## Design
- `astro_id/parallel.py`: `solve_workers()` picks the pool size: the `ASTRO_ID_WORKERS` setting if set, else
  `min(4, cores // 4)`, and at least 1. One worker means the old serial path, unchanged.
- `cli.solve_files`: single-photo groups go to a `ProcessPoolExecutor` (spawn) when `solve_workers` gives more than
  1 (it never exceeds the number of photos). Results come back in finish order; `on_frame` (the page's progress, the standalone row saver
  and the Stop check) still runs in the main process, so saving and Stop behave as before. Stacking sequences stay
  serial (each reuses its representative's solution in-process).
- Stop: when `on_frame` raises (the page's `StopSolve`), queued photos are cancelled and the worker processes are
  ended, then the exception goes on as before.
- Workers get the parent's log level and the add-on's data home (`config.set_data_home`, where the folder setup lives
  in add-on mode). They log to their own stderr; handlers the parent installed are not in the workers.
- A photo whose worker died (out of memory, killed) is solved again in the parent after the pool, so the run goes on.
- Changed behaviour: `on_frame` order is single photos first, in finish order, then stacking sequences (before: file
  order). The returned list is still in file order. A warning text is logged once per worker rather than once per run
  (`pipeline._warned` is per process); `fr["warnings"]` is unchanged. On Stop an ASTAP run already started by a worker
  can still finish (about 1 s) after its worker is ended.
- Tests: `tests/test_parallel.py`: the pool gives the same results as serial on two example frames with the real
  ASTAP; every photo is delivered once; Stop cancels the rest; workers see the data home; a dead worker's photos come
  back to the caller. `conftest` pins `ASTRO_ID_WORKERS=1`, so tests that patch the engine in-process keep working.
- Checked by hand: `astro-id serve` (the console script) solved the nine frames in the page with 4 workers, all saved,
  the viewer check passing (144 s on a machine busy with other runs).

## Subtasks
| # | What | Owner |
|---|---|---|
| 1 | `parallel.py`, the pool in `solve_files`, Stop handling | main session |
| 2 | tests, docs (USAGE, REFERENCE `ASTRO_ID_WORKERS`, DETAILS row) | main session |
| 3 | review | dev-notes-reviewer |
| 4 | sky viewer check on the nine frames, hand-off | main session |

## Review
- dev-notes-reviewer, changes needed, 2026-12-15, attempt 1: pool correct for order, Stop and pickling, tests pass,
  but the Facet data home was not set in spawned workers (wrong config in add-on mode), a dead worker aborted the whole
  solve, console-script spawn was unverified, and the plan and DETAILS wording on tests, `on_frame` order and
  per-worker warnings was wrong. All fixed above.
- dev-notes-reviewer, pass, 2026-12-15, attempt 2: the four findings fixed; 6 tests pass, dev-notes check 0 errors;
  non-blocking: no test drives `solve_files` itself with 2 workers and a lost photo (covered by reading and the page run).
