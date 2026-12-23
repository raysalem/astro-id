Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: a planet pins the photo's clock (planet best-fit time)

Status: done 2026-12-13; not pushed. Branch `round2-hunt2`. Builder: Claude (Opus).

Owner report (2026-12-13): on a 300 mm Jupiter frame the Jupiter label sits ~48 px off the disc. With clock offsets the predicted Jupiter moves ~4.5 px/h along a line that passes through the disc at about -10 h: the EXIF time is local to a zone ~10 h from the PC's, and the file has no OffsetTimeOriginal and no GPS. The engine is right; the photo's clock is not. Asked: fit the time from a planet as the Moon already does (`identify.moon_best_fit_time`), warn in plain words when the fit is off by more than the planet's own uncertainty, report the fitted offset, never move the label by itself; use EXIF OffsetTimeOriginal / OffsetTime for the zone when present.

## Code read
`identify.py`: `identify` (planet loop, `bright_sources`, `checks`), `moon_best_fit_time`, `Identification`; `pipeline.py`: `process_frame` (best_fit fields, `_warn`), `_frame_time`; `config.py`: `resolve`, `FrameConfig`; `imageio.py`: `ExifInfo`, `read_exif`; `timeutil.true_time`; CONTRACT.md frame result.

## Decisions
- Owner change (2026-12-13, "lock on strongest objects, then do remainder"): a clear fit (one source in the radius, far brighter than the frame's stars) places the planet on its disc (`placed: photo`) and computes the Sun, Moon and other planets at the fitted time; an ambiguous fit keeps the label at the prediction and only warns. The warning stays in both cases.
- New frame field `planet_fit` (`body`, `best_fit_time`, `delta_min`, `uncertainty_min`, `outside`), not `best_fit_delta_min`: that one is the Moon's, and the session turns it into a suggested tolerance (minutes, not hours).
- Zone order: `--timezone` or the folder's `timezone` > EXIF OffsetTimeOriginal / OffsetTime > zone inferred from the site > PC zone. The camera's own stated offset describes its clock; a site says only where the photo was taken.

## Subtasks
| # | Subtask | Files / symbols | Agent | Status |
|---|---|---|---|---|
| 1 | `planet_best_fit` and its use in `identify` (body loop now `bodies(t)`, run again at the fitted time when the fit is clear) | `identify.py`: `planet_best_fit`, `PlanetFit`, `Identification.planet_fit`, `Obj.placed` | builder | done |
| 2 | Frame field and warning | `pipeline.py`: `process_frame`, `planet_fit_warning` | builder | done |
| 3 | EXIF zone | `imageio.py`: `ExifInfo.utc_offset`, `_exif_offset`; `config.py`: `FrameConfig.timezone_set`; `pipeline._frame_time` | builder | done |
| 4 | Synthetic tests, CONTRACT, DETAILS | `tests/test_planet_time.py`, CONTRACT.md, docs/DETAILS.md | builder | done |
| 5 | Calibration notes in the viewer (owner 2026-12-13: "share your calibration notes in the viewer for future debug"): solve and time facts, `planet_fit` and warnings saved in the payload as `calibration`, shown folded in the viewer; Facet golden and contract stub regenerated | `facet/sync.py`: `calibration`, `CALIBRATION_KEYS`; `facet/serve.py`: `local_view`; `static/index.html`: `drawCalibration`; tests/test_facet_sidecar.py, spec l L2, tests/fixtures/annotation_golden.json | lead | done |

## Review
Not run in this session.
- Reviewer, changes needed, 2026-12-13, attempt 1: the clear fit can snap to the Moon or an unmatched bright star and override a confirmed clock; calibration-notes work missing from the plan (now subtask 5); version labels disagreed (0.6.1 vs 0.7.0, fixed).
- Reviewer, pass, 2026-12-13, attempt 2: clear fit guarded (Moon, catalog stars to V 8, magnitude, track length, confirmed clocks only warn); the -5 mag faint side admits only uncatalogued bright sources, limited by the 5x median and track tests; 12 planet-time tests pass. Open suggestion: skip sources near another planet's prediction.
