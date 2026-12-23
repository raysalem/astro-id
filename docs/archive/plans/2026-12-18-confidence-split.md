Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: plate accuracy and object visibility, two numbers never multiplied

Goal: an object's confidence says only how visible it is in this photo; how accurate the plate (and a body's clock and
site) is stays a separate answer. Branch: `conf-split` (worktree `astro-id-confsplit`, from 0.12.14). Planner: Claude
(Opus 5.5, engine-scoring agent). Started 2026-12-18. Status: done 2026-12-18 (review passed; not pushed, not merged).

## Big picture
1. Project: astro-id plate-solves night-sky photos and names what is in them, each name with a 0-100 confidence.
2. Task: the owner on gold 06 (2026-12-18): "look at image 06, how is Aldebaran confidence 92, something does not
   make sense. it matches the constellation. one confidence is of pixel visibility or plating, we are still mixing
   that concept." Then: "I think we are mixing two things: plating accuracy vs object identification by a human eye,
   or sufficient pixels and/or light pollution." And: "ensure this concept is documented".
3. Touches: `astro_id/confidence.py`, `identify.py`, `planetdate.py`, `steps.py` (wording), tests, docs (GUIDE 4 and
   11, README, REFERENCE, CONTRACT, DEBUG-WITH-AI, DETAILS, AGENTS.md). Not the viewer page (another agent, other
   worktree), not port 5011.
4. Nearby: B-G3 (constellations), B-G4 (planet on its own source), B-G7 (star on its own disc), B-G9 (deep-sky
   confirmation) all carry grade lifts that this removes; plans 2026-12-16-dso-confirm, 2026-12-17-user-guide.
5. Risk: removing the position and grade factors raises numbers; an object the photo does not show could cross 65
   and become a false tag. The golden harness (no new false object at 65+) and the examples guard it.

## Why 92 today
`identify.identify` sets `q = C.solve_quality(sol.grade)` (A 1.00, B 0.92, C 0.75) and every object's number is
`combine(q, position, detectability, margin)`. Gold 06 solves grade C here (B in the owner's run); Aldebaran is matched
(detectability 1), position ~1, margin 1, and B-G7 lifts a star of a confirmed figure to grade B: 100 x 0.92 = 92.
The plate's grade sits inside a number that should say how plainly the photo shows Aldebaran.

## The rule (owner's words, 2026-12-18)
**Solve check = how accurate the plate is; confidence = how visible the object is in this photo.** Never multiply plate
accuracy into an object's confidence.

| Side | Answers | Where it shows |
|---|---|---|
| **Plate accuracy** | Is the sky match right, and how far may a label sit from its object? | Per photo: the Solve check (grade A/B/C, stars matched, fit error, chance-match odds). Per object: `position_err_px` (new) and, for the Sun, Moon and planets, `held` (new) when the clock is not confirmed |
| **Visibility (confidence)** | Can this object actually be seen in this photo: bright enough over this sky (limiting magnitude: light pollution, twilight, exposure), large or compact enough in pixels, detected at its spot or not, not cut by the frame edge or the horizon? | Per object: `confidence` 0-100, tiers 80 / 65 unchanged |

### Visibility formula (new)
`confidence = 100 x detectability x margin`, integer, capped at 100.
- Detectability as now: 1 when the photo detects the object at its spot (a star the fit matched, a star's own blob
  (B-G6), a deep-sky object seen (`_dso_seen`, `_glow_seen`), a planet or the Moon found on a source); else the
  logistic of limiting magnitude minus effective magnitude (extended objects: `extended_mag`).
- Margin as now: frame share for extended objects, horizon margin (worst altitude in the time window, only with a
  confirmed time and site: low sky is dimmer and behind trees, so it is visibility).
- Constellations (B-G3, unchanged apart from the grade): share of the in-frame figure stars seen x coverage; fewer than
  3 in frame: share of all figure stars. Asterisms: share of members seen x horizon margin.
- Deep-sky objects whose glow the photo confirms (B-G9): already detected, so 100 x margin. `confirmed` stays as the
  evidence label; it no longer changes a grade.
- Sun, Moon and planets: found on a source, detectability 1 (the 1.1 bonus is dropped: it only offset the removed
  factors). Not found: a faint body (fainter than `BRIGHT_BODY_MAG` 2.0, can hide among stars) 0.5 x detectability as
  now; a bright body (must be one of the brightest sources) that no bright source sits near is not shown by the photo:
  0. Without this the Sun on the Paranal Milky Way frame would read 50 (it read 17 only through the position factor).

### What leaves the number, and where it goes
- **Solve quality (grade)**: removed from every object. The Solve check already says it once per photo. The grade lifts
  (B-G3 four figure stars count as B, B-G7 star of a confirmed figure, B-G9 `dso_quality`) go with it; B-G7 keeps the
  ring placement only. `GRADE_QUALITY`, `solve_quality`, `dso_quality` are deleted; `_dso_sane` checks a graded solve
  with `sol.grade in ("A", "B", "C")`.
- **Position certainty**: removed. It is "how far may the label sit from the object", plate accuracy. Reported per
  object as `position_err_px` (1 decimal): the local fit error for stars and deep-sky objects
  (`sol.local_error`), for the Sun, Moon and planets the fit error combined with their motion over the clock
  tolerance and, without a site, the Moon's geocentric parallax (up to about 1 deg, in pixels at that spot; planets'
  parallax is under a pixel and is left out). A body put on its own disc (`placed: "photo"`) reports the fit error
  only. Constellations and asterisms report none.
- **No-site cap (planets/Sun 79, Moon 70)**: removed from the number. Without a site the body's place is computed
  from the geocentre (accuracy: the Moon's error now shows in `position_err_px`) and the horizon is not checked (the
  horizon margin is then 1, as it already is). A Moon found on its disc is plainly visible; capping it at 70 mixed
  the two. The `site` step and `no_site` cause keep saying the place is from the geocentre.
- **Unconfirmed-clock cap (64)**: removed from the number. The clock is the "plate" of a moving body: with an
  unconfirmed clock (EXIF, or no time) or a sky that contradicts the clock, the body's name rests on an unchecked
  time, which is accuracy. It becomes `held: "clock"` on the object and `taggable: false`, so a consumer that tags
  `taggable && confidence >= min` (CONTRACT) tags exactly what it tagged before. The existing lifts stay as lifts of
  the hold: a body the photo shows on its own non-star source (B-G4), placed by an applied clock fit (0.8.1) or by the
  date fit (`planetdate.place_bodies`) is not held (unless the sky contradicts the clock, as now).
- **Grade C**: no cap. Proposal and justification: the 0.75 factor never stopped a grade-C name from being tagged
  (a matched star read 75, above the 65 cut); it only kept names out of "high". A grade-C plate is accepted only
  after it verifies (6+ catalogue stars on detections, or the narrow-field chance-match check with its stated odds);
  when that check passes, the photo's stars are where the plate says, and whether an object is visible does not
  depend on the grade. What a weak plate does change is how far a label may be off, which `position_err_px` now
  shows, and the Solve check says "weak but checked" once for the photo. A cap inside each number would again hide
  plate accuracy in visibility. If the golden run shows a grade-C false name at 65+, the fix is in that object's
  visibility evidence (or the plate's accept rule), not a per-object grade cap.

### Terms (for every reader: page, notes, docs)
- **Plate accuracy**: the per-photo Solve check ("Solve check: trustworthy / weak but checked / doubtful", grade
  A/B/C, stars matched, fit error) plus per-object "position +/- N px" and, for bodies, "held: clock not confirmed".
- **Visibility** (the object's **confidence**): "how visible the object is in this photo", 0-100, tiers high 80,
  likely 65, candidate below.
- Payload: `confidence` (visibility), `position_err_px` (accuracy, new), `held` (accuracy, new, `"clock"` only).

## Code read
Navigation: text search (no language server for this repo in this session).
- `confidence.py`: `combine(quality, position, detect, margin, bonus, cap)`; `constellation_confidence(quality, ...)`
  lifts grade C to B at 4 seen figure stars; `dso_quality` returns a grade for a confirmed DSO.
- `identify.identify` (l. 291-577): `q` threads into stars (l. 340), DSOs (l. 371), bodies (l. 423, caps `cap` and
  `site_cap`), the clock-fit lift (l. 466), B-G4 lift (l. 499), constellations (l. 519), asterisms (l. 539),
  `_star_discs` (l. 693-722, `qb`), `_dso_confirm` (l. 836-863), `_dso_sane` (l. 818, `GRADE_QUALITY`).
- `planetdate.place_bodies` (l. 476-497): `q` and the no-site cap again.
- `steps.py`: `limit` bodies text (l. 211), `explain` cause words "the match is weak (grade C), which lowers every
  score" (l. 525), "capped at candidate" (time step, `time_unconfirmed`), "capped at 79 (the Moon 70)" (site step,
  `no_site`), `confirm_step` "scored on that, not on the solve grade alone".
- `tagpolicy.apply_policy` sets `taggable` per object from the level policy; groups count only when taggable and at
  the minimum. The hold is applied after it in `identify` (a held body is never a group).
- Consumers of `confidence`: `sync.py`, `session.py`, `annotations.py`, `overlay.py`, `serve.py` read the number
  only; `session.py:308` and `sync.py` already filter on `taggable`. Docs that state the old formula: GUIDE 11,
  REFERENCE "Confidence scale", CONTRACT l. 140, 390-404, DETAILS 2026-12-15/16 rows, ISSUES B-G9 notes (history,
  left as is).
- Examples are all grade A with site and clock set: their numbers change only by the position factor.

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | Visibility math and the rule comment | `confidence.py` (`combine`, `constellation_confidence`, remove grade API) | Claude | none | done | |
| 2 | Identify: drop q and position, add `position_err_px`, bright-body not found 0, clock hold | `identify.py` (`Obj`, `identify`, `_star_discs`, `_dso_confirm`, `_dso_sane`), `planetdate.place_bodies` | Claude | 1 | done | |
| 3 | Words | `steps.py` (limit bodies text, explain causes, confirm step, site/time steps) | Claude | 2 | done | |
| 4 | Tests | `tests/test_confidence.py`, `test_golden_gaps.py`, `test_dso_confirm.py`, `test_star_marker.py`, `test_steps.py`, identify/body tests that assert 64/79/70 | Claude | 2-3 | done | |
| 5 | Docs | GUIDE 4 box + 11, README, REFERENCE table, CONTRACT, DEBUG-WITH-AI, DETAILS row, AGENTS.md line, examples/expected.json scores (via `tools/make_examples.py` if numbers move) | Claude | 2 | done | |
| 6 | Version 0.12.16 | `astro_id/__init__.py`, `pyproject.toml`, `uv.lock` (no page/server change, no PAGE_VERSION) | Claude | 5 | done | |
| 7 | Runs: pytest, four node suites, check_docs, golden copy, before/after table | | Claude | 6 | done | |
| 8 | Whole-change review | | dev-notes-reviewer | 7 | done | pass, attempt 3, 2026-12-18 |

## Decisions
- Two numbers, never multiplied (owner 2026-12-18, quoted above). Design change approved by the owner's direction in
  the coordinator's brief.
- Grade C gets no cap (justified above); clock becomes a hold on tagging, not a number; site and position become
  `position_err_px`.

## Fable review (design, before code)
Fable (read-only, 2026-12-18): **approve with changes**. "The split is coherent and matches the owner's rule. Removing
the factors, however, also removes three guards that were hidden inside them." Changes taken into the design:
1. A bright body counts as detected only on its own source (`_on_planet_source`, or `placed: "photo"`); the Moon keeps
   the bright-source rule, its search widened by the parallax term without a site. Not detected: 0.5 x
   detectability; a bright body with no detection at all within its search reads 0.
2. A solve with no A/B/C grade names nothing (every object 0), stated as a plate rule.
3. **Visibility-evidence cap**: an object the photo does not detect at its spot (predicted only) is at most 79
   (`PREDICTED_CAP`, likely at best). This is visibility (prediction is not detection), not plate accuracy, and is the
   guard the position factor used to give on wide fields where `_dso_seen` is off.
4. Before/after lists every object crossing 65 and 80 on the grade B/C frames.
5. The hold is computed, not written over `taggable`: `Obj.held`; the payload's `taggable` = policy and not held; the
   three lifts (B-G4, clock fit, date fit) clear it; a sky that contradicts the clock keeps it.
6. CONTRACT states the tag change honestly: at the default cut 65 nothing changes for held bodies; below 65 a held body
   is no longer tagged; above 70/79 a no-site Moon/planet can now be tagged.
7. Consumers that read the number alone (`steps` named counts, `overlay` and `export` tier colour, `annotations`
   score) treat a held body as a candidate; `tier` stays pure visibility and CONTRACT says tier is not taggable.
8. `position_err_px` and `held` in `Obj.as_dict`, the CSV columns and the frame result; a found body's error is its
   offset from the source.
9. `moon.py` has its own score and does not import `confidence`: unaffected.

## Before / after (0.12.14 -> 0.12.16, same photos, default session, min confidence 0)
Golden copy (`golden-conf`) and examples 04/05. "Hyades" is not an object in astro-id's catalogue (gold 06 open gap,
amber before and after).

| Photo (grade) | Object | Before | After | Why |
|---|---|---|---|---|
| gold 06 (C) | Aldebaran | 92 | 100 | matched; grade lift gone |
| gold 06 (C) | M45 Pleiades | 100 | 100 | glow seen |
| gold 06 (C) | Taurus | 92 | 100 | figure stars seen; grade gone |
| gold 06 (C) | Alcyone, Maia, Merope, Taygeta, Chamukuy | 75 | 100 | matched |
| gold 06 (C) | Electra | 74 | 79 | predicted only (not matched) |
| ex 05 (A) | Jupiter, Mars, Leo, Sickle of Leo | 100 | 100 | |
| ex 05 (A) | M44 Beehive | 24 | 24 | twilight sky hides it |
| ex 04 (A) | M42 | 82 | 79 | predicted only: cap |
| ex 04 (A) | Orion / Orion's Belt / M45 | 95 / 100 / 100 | 95 / 100 / 100 | |
| gold 07 (C) top | Antares, Shaula, Lesath, Alniyat, Paikauhale, M8, M20 | 72-75 | 100 | detected; grade gone |
| gold 07 (C) top | IC 4604, Larawag | 92 / 91 | 100 | |
| gold 07 (C) | Polis | 4 | 100 | detected; was low only through position certainty (err 8 px vs a small PSF) |
| gold 07 (C) | Kaus Australis, Kaus Media, Alnasl, Acrab, Jabbah | 4-31 | 79 | predicted only; position_err 4-8 px; real field stars (not taggable: stars) |
| gold 09 (C) | M81 / M82 | 100 / 100 | 100 / 100 | seen, confirmed "pair" |
| gold 02 (C) | Mars / Jupiter | 79 / 79 | 100 / 100 | on their discs; no-site cap gone |
| gold 01, 03, 04 (C, A, A) | Jupiter, Venus, Mars | 79 | 100 | no-site cap gone |
| gold 03, 04 (A) | M45 Pleiades | 99-100 | 79 | predicted only (glow test fails on these frames) |
| gold 08 (A) | NGC 869 / NGC 884 / NGC 7686 | 97 / 98 / 94 | 79 | predicted only |

Every crossing of 65 or 80 on the grade B/C frames (Fable 4): upward 06 five Pleiades stars, 07 the stars and
nebulae above, 01/02 the planets (all detected, all gold or real field stars); 07 five predicted stars 4-31 -> 79 (new
names at 65+, all real bright stars of the field, plain in the photo, position error under 8 px, not taggable by the
default level policy). None is a `must_not`; the golden harness marks none as a new false name. Downward crossings
of 80 only on grade-A frames: predicted-only clusters and nebulae (high -> likely 79), still tagged at 65.

examples/expected.json regenerated with `tools/make_examples.py expected` from a 0.12.16 solve: its asserted tags
(>= 85, planets >= 80) lose the predicted-only clusters (now 79) and gain constellations (the file predated B-G3).

## Runs
- Golden harness on the copy `golden-conf`: 9 photos, **0 red, 2 amber** (05 Betelgeuse position 8.1 vs best 7.8; 06
  Hyades open gap), the same two as the baseline.
- Node: bridge 45, panel 55, panel-local 78, i18n 13: all pass. check_docs: 22 docs, 0 problems.
- pytest: 925 passed, 4 skipped (first commit); 932 passed, 4 skipped after the review fixes.

## Tried and left out
- Star-cluster detection as a local overdensity of matched stars (to give predicted-only clusters their 100 back):
  M45's catalogue radius (75') is far larger than its core, 6 stars inside vs 14 in the ring, so it failed where it
  mattered most. Left as an open follow-up (ISSUES B-G10).

## Review of the whole change
- dev-notes-reviewer, changes needed, 2026-12-18, attempt 1: engine logic sound; stale cap text in CONTRACT (100,
  429, 431) and DEBUG-WITH-AI (91, 102); `place_bodies` could name bodies on a solve with no grade; tests missing for
  the bright-body-0 rule, held colour (overlay, export), annotations, steps counts, CSV and stack copies; CONTRACT to
  say a held body can read tier high. All fixed in the follow-up commit (`place_bodies` returns on no grade; tests in
  `tests/test_confidence_split.py`).
- dev-notes-reviewer, changes needed, 2026-12-18, attempt 2: attempt-1 findings fixed and tested; one stale
  "candidate cap" phrase in CONTRACT (also fixed at line 165).
- dev-notes-reviewer, **pass**, 2026-12-18, attempt 3: engine, tests and docs consistent; only D4 length warnings.

## Open for the next dev
- The viewer (other agent) should show `position_err_px` and `held` beside the confidence with the terms above.
- A star-cluster detection test, so a cluster the photo resolves reads 100 instead of "predicted only" 79.
