Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: Solve again says "saved" but the sidecar is not rewritten (B-P20)

Status: built 2026-12-21 (0.13.3) in worktree `astro-id-resolve`, branch `resolve-save`, from 556dd37 (0.13.2). Not pushed.

Brief (coordinator, from the gui-tester recheck of 0.13.2, 4 of 14 runs): the viewer's "Solve again" said
"Solved again and saved: N names at the cut." while `<photo>.astro-id.json` kept `"made_by": "0.12.16"` and its mtime,
and the Time tab kept the old rows after reopening. The server log showed the solve ran. Fix the root cause (the server
writes the sidecar; the page claims "saved" only on the server's word for this run), plus two items of the same
recheck: (a) the line after Clear reused "Saved in <photo>.astro-id.toml"; (b) ISSUES "a tab that died without closing
locks writes out".

## Code read (step 2)
- Page `resolveOne` / `resolveEnded` / `rowDone` / `poll` / `startRows` (`astro_id/facet/static/index.html`): the
  result line reads `rowState` of this run's `row` event (`saved` from the server); `startRows` resets the photo to
  "wait" first.
- `App._row_saver`, `_run`, `_keep_run`, `_merge_earlier_run` (`astro_id/facet/serve.py`): `saved` = `apply_results`
  without an error; the merge put the earlier run's rows in front of `job.events` while the run was still running.
- `sync.write_annotation` / `labels_held` (`astro_id/facet/sync.py`): same payload hash as the ledger's record +
  "the photo holds astro-id labels" = "unchanged", nothing written, reported saved.
- `LocalSource.put_annotation` / `_edit` (`astro_id/sources/local.py`): writes only when the payload differs.
- `App._tab_refusal`, `TAB_WRITES`, `local_tab` (`serve.py`): only a load took a stale hold over.
- Page `savePhotoInfo` (the Set / Clear line).

## Subtasks (owner: Claude)
1. `sync.labels_held(ctx, path, expect)`: on a local folder, True only when the held payload's hash is the one about
   to be written; `write_annotation` passes it. Test `test_older_labels_in_the_sidecar_are_replaced_by_the_same_solve_again`.
2. `serve._merge_earlier_run`: earlier rows appended after this run's events (the page's read index stays valid);
   page `poll` takes `row` events only for this run's photos; `resolveEnded` reads only a row of this run.
3. Page `savePhotoInfo`: Clear of time or site says `pinfo.cleared` (en only, `docs/i18n-pending.md`).
4. `serve._tab_refusal`: a hold not seen for `TAB_LIVE` passes to the first tab that writes; `photo_info` joins
   `TAB_WRITES`.
5. Docs (ISSUES B-P20, DETAILS row), version 0.13.3, PAGE_VERSION 2026-12-21.3; full suites; repro 10 runs.
6. Review: dev-notes-reviewer on the whole change.

Review:
- dev-notes-reviewer, pass, 2026-12-21, attempt 1, whole change: labels_held payload check (local only), appended
  earlier rows, solveOrder row filter, tab takeover and photo_info as a checked write all correct; 1016 pytest + 213
  JS tests pass, dev-notes check 0 errors. Suggestion taken: a comment that Facet mode keeps presence only.

Verify: the recheck script on an isolated server, 10 of 10 runs after a seeding run, 0 stale (ISSUES B-P20 step 7).

Not changed: Facet mode keeps the presence check (its read may reshape the payload; B-P19 review note); the ledger
format; the solve itself.
