Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: Facet's camera time beside a corrected time

Status: built 2026-12-21 (0.13.1) in worktree `astro-id-facettime`, branch `facet-camera-time`, from d6f3e13 (0.13.0 tested). Not pushed.

Brief (coordinator): Facet branch `wip/time-correction` keeps the camera's own time beside a corrected one (`date_taken` = corrected, `date_taken_camera`, correction text; XMP `facet:DateState`, `facet:CameraDateTimeOriginal`, `facet:TimeCorrection`). Facet names may change from `time_offset` to `time_correction` + `time_correction_seconds`; times are naive local wall time.

Subtasks (owner: Claude)
1. `astro_id/facet/mcp_client.py`: ask for the new fields, fall back (new names, old names, none).
2. `astro_id/facet/sync.py`, `serve.py`: `facet_correction`, hints carry camera time and correction, row fields.
3. `astro_id/facet/static/index.html`, `i18n/en.json`: Time tab rows and rule (English only, `docs/i18n-pending.md`); PAGE_VERSION bump.
4. `astro_id/photoinfo.py`, `config.py`: XMP reader for the Facet fields, `date_set` makes the time real.
5. Docs: DETAILS row, GUIDE, REFERENCE, CONTRACT. Tests: pytest, panel node suite.
6. Review by dev-notes-reviewer.

Not changed: the engine's rank of a hint; nothing written to Facet; other languages.
