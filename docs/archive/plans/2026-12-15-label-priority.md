Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: user-set label priority for sky-label groups

Goal: the owner picks which sky-label group names first ("for groups give option on priority to change the order, example image 45: M45 or collection of stars!"). On a Pleiades frame the choice "M45" or "the member stars" is one move in a list. Branch: `label-priority` (from `i18n` at 2316ae5, 0.10.1), worktree `astro-id-labelprio`. Planner and executor: Claude (Opus, owner-briefed subagent). Started 2026-12-15. Status: done pending the owner's test (no push).

## Big picture
1. Project: astro-id; labels are placed by `export.layout_items` (viewer `screen_layout`, labeled-copy `render`) after the view filter `export.settings` + `visible_items`.
2. Task: a "Label priority" list under Sky labels > Groups (viewer `#vGroups` and Facet-panel `#skyGroups`), each group with up/down buttons; the order is saved in the view (`sky_labels`, per folder, next to the group ticks) and used by the viewer, Export and the golden filter.
3. Touches: `astro_id/export.py` (settings, visible_items, layout_items), `astro_id/facet/serve.py` (`sky_view`, PAGE_VERSION), `astro_id/facet/static/index.html` (viewer and panel groups), `static/i18n/*.json`, version files, tests, docs.
4. Nearby: branch `star-blob-marker` (another agent) changes star markers in `identify.py`/`export.py`; this change stays inside the ordering code of export.py so the merge is small.
5. Risk: golden results and today's placement must not move when the user has not changed the order.

## Code read
Navigation: text search (no language server running here).
- `export.GROUP_FIRST = {"planet": 0, "constellation": 1, "asterism": 2}`, all else 3; `layout_items` sorts requests by (rank, -score, -r, label) and places them one by one through `labels.place`; a label with no free box is hidden, its marker stays.
- `visible_items` hides a member (`member_of`) while its group item is shown, unless `show_members`. On the golden Hyades/Pleiades frame the six Pleiades stars are members of `m45-pleiades`, so today the stars can never show beside M45 and `show_members` has no control in the page. The priority must therefore also decide the member rule, not only the placement order.
- Shapes: catalog items are `circle` with `r` = the object's radius in payload pixels (at least 12); stars and planets are `point` (r 10 or 18, a marker size, not an extent); constellations/asterisms are `lines`.
- `annotations.layout_payload` (the `label_at` Facet reads) uses `GROUP_FIRST` with the default view: unchanged.
- `serve.sky_view` whitelists the saved view keys (save-config, `api/screen-layout`); `api/export` passes the raw view to `export.render` (settings() checks it).
- `bridge.sanitizeView` whitelists what Facet gets in `annotation_view` (visible, groups, score, metrics, show_scores, show_members, star_mag). Facet's overlay resolves overlaps by score and has no order field: sending `order` needs a Facet change, so it is not sent (open, below).
- Page: `drawGroups` (viewer, `#vGroups`, change listener delegated), `drawSky` (panel, `#skyGroups`), `savedView()` is what autosave and Export send; `GROUP_WORDS` gives translated group names.

## Rule as built
- `settings()` returns `order`: the view's `order` (known group ids, de-duplicated) followed by any group it leaves out in the default order; **None when that equals the default** (planet, constellation, asterism, then the payload's other groups in payload order). None = today's behaviour exactly (old ranks, ties by score, no disc rule), so golden and every saved folder stay as they are.
- With an order: rank = position in the list.
  - Placement: requests sort by (rank, -score, -r, label); a lower label that would overlap is hidden by the placer as today.
  - Members: a member shows beside its shown parent when its group ranks above the parent's group (stars above deep-sky: the Pleiades stars show); otherwise hidden as today (`show_members` still shows all).
  - Discs: for every shown circle item A and every other shown point/circle item B whose centre lies inside A's circle (distance <= A.r) with a different rank, the lower-ranked one loses its label (marker stays). Lines items neither suppress nor are suppressed. Pairwise, independent of placement order, so deterministic.
- Result on a Pleiades frame: deep-sky above stars gives one "M45 Pleiades" label and no member names; stars above deep-sky gives the member names and no M45 label (its circle stays).

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | Order in the view; member rule; rank + disc rule in placement | `export.py`: `default_order`, `settings`, `visible_items`, `layout_items`, `screen_layout`, `render` | Claude | none | done | whole-change review |
| 2 | Saved view keeps `order` | `serve.py`: `sky_view`; PAGE_VERSION 2026-12-15.2 | Claude | 1 | done | whole-change review |
| 3 | Page: "Label priority" list with up/down buttons in viewer and panel, saved and sent with the view | `index.html`: `prioOrder`, `prioHtml`, `prioMove`, `drawGroups`, `drawSky` | Claude | 2 | done | whole-change review |
| 4 | Strings in en + 8 bundles | `static/i18n/*.json` | Claude | 3 | done | whole-change review |
| 5 | Tests: ordering, members, disc rule (M45-like both ways), sky_view; Node: buttons move, saved, sent | `tests/test_labels.py`, `tests/js/panel.test.js` | Claude | 1-3 | done | whole-change review |
| 6 | Version 0.11.0; docs (DETAILS decision, USAGE, FEATURES) | version files, docs | Claude | 1-5 | done | whole-change review |

## Results
- Golden Hyades/Pleiades frame (screen layout at 1600 px): no order (today) labels TAURUS, M45 Pleiades, Aldebaran, Chamukuy, Prima Hyadum, Ain, Secunda Hyadum; deep-sky above stars gives the same names; stars above deep-sky gives Alcyone, Atlas, Electra, Maia, Merope, Taygeta plus the Hyades names and TAURUS, no M45 name (its circle stays).
- Tests: pytest 842 passed, 4 skipped; Node bridge 45, panel 45 (4 new), panel-local 73, i18n 11; docs check 0 problems; dev-notes check 0 errors.
- Golden (default setting, local Astrometry.net cache, nothing uploaded): 7 green, the Hyades/Pleiades frame amber (Hyades never found, an open gap from before), the Mars/Jupiter frame red ("must lost"). Delta for the red: the payload holds no planet items at all (engine side, a photo with no EXIF time, so planets are computed for the wall clock), the base branch's `export.py` and this one give the same drawn list on it, and the runs at 17:30Z and 17:31Z on the i18n code before this change scored it 0 of 2 too. Not caused by this change (it touches only export, serve's view whitelist and the page).

## Review of the whole change
- Reviewer (Claude, dev-notes-reviewer), pass, 2026-12-15, attempt 1, whole change: default order None keeps golden and the Facet payload layout unchanged; member and disc rules deterministic; page and 9 bundles right; Node, pytest, docs and dev-notes checks pass. Minor notes handled: plan file lists corrected; `CSS.escape` on the group id in the focus selector; USAGE says any lower-ranked name inside the circle is left off; docstring line wrapped.

## Open for the next dev
- Facet's own overlay (add-on panel, live drawing in Facet) ignores the order: `annotation_view` has no `order` field and Facet resolves overlaps by score. Export and the standalone viewer follow it. Needs a Facet change (PLUGIN_BOUNDARY §6c) to carry it.
