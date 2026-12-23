Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: a named star on its own bright blob is drawn on the blob

Goal: the marker of a named star whose disc the photo shows (a saturated, bloated bright star) sits on that disc and
encloses it, so it reads as "this star". Branch: `star-blob-marker` (worktree off `round2-hunt2` 0.9.0 @ 333f923).
Planner: Claude (subagent for the owner). Started 2026-12-15. Status: done 2026-12-15.

Owner report: "image 06 the aldebaran is wrong, either wrong star or circle is too small". ISSUES B-G7.

## Big picture
1. Project: astro-id names what a sky photo shows; the marker is a ring (payload `point`/`circle`, `r` in px) drawn
   by Facet's viewer, the standalone viewer and the labeled copies (`overlay.py`, `export.py`).
2. Task: engine placement and size of star markers (`identify.py` named-star loop); payload unchanged in form.
3. Touches: `astro_id/identify.py` (named stars, `_star_blob`), `astro_id/annotations.py` (star `r` floor, read only
   unless needed), docs (DETAILS, ISSUES, ANNOTATIONS), tests, version files (0.9.1).
4. Nearby: B-G3 and B-G6 (blob reach), plan 2026-12-15-golden-gaps (done), 2026-12-15-golden-reference (bands).
5. Risk: a blob that is not the star's own (a nebula merged with Antares, a Milky Way patch, two stars in one blob)
   moves a marker off the star or draws a huge ring. Guards and the gold sweep cover it.

## Code read
Navigation: text search (no language server for Python here).
- `identify.identify` named-star loop: `Obj.x/y` = catalog projection, `radius_px` 0 for stars; B-G6 uses
  `_star_blob` (largest bright blob within reach) only for unmatched stars and only for the score.
- `bright_radii`: blob radius = sqrt(npix / pi) of the 150 brightest detections (5 sigma mask, so the halo counts).
- `annotations.annotation_payload`: star -> `point`, `r = max(radius_px, 10)`; `overlay.layout` draws
  `max(radius_px * s, 0.6 font)`; `export.layout_items` `max(r * s, floor)`. So setting `Obj.x/y/radius_px` reaches
  every renderer; Facet draws `point` as a white ring of radius `r` (facet annotation layer), not a dot.
- `_disc_radius` (planets): nearest detection's radius + 1 PSF, at most 4 % of the frame width: same rule reused.

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | Triage and narrow: measure 06, delta to before B-G6, survey every named star with a blob on gold 01-09 and examples | scratch probe (outside the repo) | Claude | none | done | |
| 2 | Rule + failing tests | `tests/test_star_marker.py` | Claude | 1 | done | |
| 3 | Engine: own-blob marker | `identify.py` (`bright_discs`, `_own_blob`, `_star_ring`, `_star_discs`), `stars.py` (`Detections.scale`) | Claude | 2 | done | |
| 4 | Confidence for a star on its own blob (only if the evidence supports it) | `identify.py` (`_star_discs`, `confirmed`) | Claude | 3 | done | |
| 5 | Docs, version 0.9.1, tests, golden sweep, examples | DETAILS, ISSUES, ANNOTATIONS, version files | Claude | 3-4 | done | |
| 6 | Independent review | | dev-notes-reviewer | 5 | done | dev-notes-reviewer, pass, 2026-12-15, attempt 2 |

## Decisions
- Triage (06): the right star. Aldebaran's 5-sigma blob: centroid (3617.1, 2315.8), 14 654 px = radius 68.3; the
  profile is flat (clipped) to r 30, half of the clipped level at r about 50, sky at r about 100. The marker
  (catalog projection through the fit) sits at (3608.4, 2332.6), 18.9 px off, inside the clipped core, with the
  fixed 10 px star ring. Local fit error 1.3 px: the fit is off at that corner by more than it says.
- Delta: never right. Before B-G6 (68c9bca) the same spot and ring, score 74; B-G6 changed only the score (75).
  Golden history: pos:Aldebaran 16.1 px in every run since the first; found at c80 = 0 in every run.
- Rule (B-G7): `bright_discs`, `_own_blob`, `_star_ring`, `_star_discs` in identify (DETAILS). Nearest bright blob
  in the B-G6 reach; own only if its centroid is within 0.5 of its radius of the star, radius <= 4 % of the width, and
  no catalogue star to V 6.5 on it less than 1 mag fainter (pair, cluster core) and no Sun/Moon/planet on it. Then
  x, y = centroid, ring = 1.5 x the visible disc sqrt(flux / (pi (peak - bg))), at most 4 % of the width. Applies to
  matched and unmatched named stars alike. `Detections.scale` added so the disc is in full-resolution pixels.
- First version rejected after the survey (step 6): ring = 5-sigma blob + 1 PSF and centre within the B-G6 reach drew
  46-86 px rings round 7 px stars on gold 04 (PSF 25 px, halo-inflated blobs) and moved Atik 36 px onto a faint patch.
- Payload: unchanged in form. Stars stay `point` (Facet draws a white ring of radius `r`); `r` now carries the ring.
- Score: on 06 every named star is 75 because the solve is grade C (quality 0.75), not because of the star. Taurus,
  the figure Aldebaran belongs to, is already scored at grade B because 4+ of its figure stars are seen (B-G3). A
  star on its own disc in such a confirmed figure is scored at grade B too (Aldebaran 75 to 92): the same evidence,
  plus its own disc. Grade A/B frames are unchanged by it.

## Review of the whole change
- dev-notes-reviewer, changes needed, 2026-12-15, attempt 1: engine logic, guards and docs check out against the code;
  add tests for `_star_discs` (snap, ring, grade-C lift and its guards, own-HIP and body exclusion) and
  `Detections.scaled(...).scale`; note the cluster-membership and figure-line side effects in DETAILS gotchas.
  Done: 4 tests added to test_star_marker, DETAILS gotcha, ANNOTATIONS wrapped, `__release__` 2026-12-15.
- dev-notes-reviewer, pass, 2026-12-15, attempt 2: `_star_discs` snap/ring/lift and guards, own-HIP and body
  exclusion and `Detections.scale` tested; docs gotcha added; 13 tests pass, dev-notes check 0 errors.

## Open for the next dev
- Figure lines still end on catalogue positions; a snapped bright star can sit up to half its blob radius from its
  line end. Moving line ends onto snapped stars is a separate change.
- Gold 02 (no date in the file) goes red or green on must_hit with the wall clock; 0.9.0 does the same.
- Labeled copies in examples/annotated were not regenerated: on the examples every changed ring stays at or under the
  10 px floor, and expected.json still passes.
