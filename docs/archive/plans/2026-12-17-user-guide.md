Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Plan: one user guide (docs/GUIDE.md), English only

Status: done 2026-12-17, pending the owner's read (no push, no merge). Branch `user-guide` (from `integrate` at 6caa11b, 0.12.11), worktree `astro-id-guide`. Planner and executor: Claude (Opus, owner-briefed subagent). Docs only: no code, no version bump.

Owner (Ray, 2026-12-17): one user guide with one-time setup, how things work, requirements, a thank-you to other groups; details: how it works, how to file tickets, what confidence really means (per-object confidence = how plainly the photo shows that object, vs the confidence of the whole plate; example 05); Facet and MCP for a bigger setup; open source; annotations; one language (English). Table of contents and consolidation reviewed with Fable and Gemini (synthesis kept outside the repo).

## Big picture
1. Project: the user docs of astro-id.
2. Task: write `docs/GUIDE.md` (Part 1 for the photographer, Part 2 details) and fold the overlapping user docs into it.
3. Touches: `docs/GUIDE.md` (new); `docs/SIMPLE.md`, `docs/USAGE.md`, `docs/MANUAL.md` (bodies become pointers); `docs/SETUP.md` (user install becomes a pointer, developer part stays); `README.md` (pitch, quick start, links); `THIRD_PARTY_NOTICES.md` ("one NASA test image" to four); links in `docs/REFERENCE.md`, `docs/FEATURES.md`, `docs/DETAILS.md`, `examples/README.md`; `AGENTS.md` docs line.
4. Unchanged: code, tests, `docs/REFERENCE.md` content, `docs/REQUIREMENTS.md` (kept: `astro_id/requirements.py` points at it, and it holds the `check --json` shape), `docs/DEBUG-WITH-AI.md`, `CONTRACT.md`, `ANNOTATIONS.md`, `docs/TESTING.md`.

## Code read (facts the guide quotes)
- Solve grade: `solve.grade_for` A = 100+ matched stars and fit <= 1 px, B = 30+ and <= 2 px, C otherwise (6+ matched); a narrow field checked against a few catalogue stars is C (`solve.py` narrow check). Shown only as "Solve check" in Debug notes (`steps.py`, 0.12.7).
- Confidence: `confidence.py` `combine` = 100 x quality x position x detectability x margin (x bonus), capped 100; `GRADE_QUALITY` 1.00 / 0.92 / 0.75; tiers 80 / 65; caps `EXIF_TIME_CAP` 64, `NO_SITE_CAP` 79, `NO_SITE_MOON_CAP` 70; constellation rule (`constellation_confidence`), deep-sky confirmation (`dso_quality`).
- Example scores: `examples/expected.json` (04 M42 82, Orion 95; 05 Jupiter, Mars, Leo, Sickle of Leo 100, all grade A); the 05 objects under 80 (M44 Beehive 24, M65/M66 0) from a run of 0.12.11 on this branch: 05 solve check "trustworthy (924 stars matched, fit error 0.18 px)", 04 "(2146 stars matched, fit error 0.1 px)".
- No `astro-id --version` flag exists (`cli.build_parser`): the guide names the page header (`serve.build_info`) and `git rev-parse --short HEAD` plus `astro_id.__version__` for the command line. Noted for the owner as a possible small feature.
- Repo URL `https://github.com/raysalem/astro-id` (README clone line); issues at `/issues`.
- Panel strings from `static/i18n/en.json` (step titles, Debug notes tiers, Copy debug info, counts note, label priority hint).

## Doc disagreements found (fixed in the guide)
- USAGE "Label priority ... ▲ and ▼ move a group": 0.12.11 is drag only (arrow keys on a focused row).
- MANUAL section 8 "Check" and "Confirm": the panel says **Preview** and **Save location**.
- MANUAL "Auto ... planets and the horizon do not pin the time yet": the sky fine-tune uses the Moon or a bright planet (USAGE "Step 2 Time", 0.12.5).
- README and THIRD_PARTY_NOTICES "one NASA test image": there are four.
- README "Lunar feature names (92 curated)" vs THIRD_PARTY_NOTICES "86 lunar features": left to REFERENCE / the notices; the guide does not quote a count.

## Subtasks
| # | Subtask | Files | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | Write the guide | `docs/GUIDE.md` | Claude | none | done | whole change |
| 2 | Retire SIMPLE, USAGE, MANUAL (2-line pointers), SETUP user part; shrink README; NASA "four"; relink; AGENTS docs line | listed above | Claude | 1 | done | whole change |
| 3 | DETAILS decision row; checks (`tools/check_docs.py`, dev-notes check; no test reads these docs) | `docs/DETAILS.md` | Claude | 2 | done | whole change |
| 4 | Whole-change review | all | dev-notes-reviewer | 1-3 | see below | |

## Results
- `docs/GUIDE.md` written (15 sections, about 5,500 words with commands). `.dev-notes.toml` raises its size limit to 700 lines (a guide is long by nature; the retired MANUAL was 550).
- Retired to pointers: `docs/SIMPLE.md`, `docs/USAGE.md`, `docs/MANUAL.md`; `docs/SETUP.md` user install. README shrunk to pitch, quick start, docs links, licenses. "one NASA test image" -> four (README, THIRD_PARTY_NOTICES). Links moved in REFERENCE, FEATURES, examples/README; AGENTS docs line points at GUIDE.
- Checks: `tools/check_docs.py` 22 docs, 0 problems; dev-notes check 0 errors (5 old warnings). No test reads the retired docs (grep of tests/); `test_help_text.py` + `test_requirements.py` 31 passed, i18n.test.js 12 passed.
- Open for the owner: there is no `astro-id --version` flag; the ticket section asks for the page header or `git rev-parse --short HEAD` + pyproject version. A `--version` flag printing `astro-id-X.Y.Z-sha` would make tickets simpler.

## Review of the whole change
- Reviewer (Claude, dev-notes-reviewer), pass, 2026-12-17, attempt 1, whole change: GUIDE.md facts match the code and examples/expected.json (M44 24 and M65/M66 0 come from a 0.12.11 run and are stated as such), the confidence section makes the plate versus per-object point with 05 and 04, no lost user content, no private data, check_docs 0 problems, dev-notes check 0 errors. Suggestions taken: the guide says no test asserts the 05 figures under 80. Left for the owner: the Facet wip-branch wording goes stale when upstream merges; a `--version` flag.
- Done after review: `astro-id --version` added (`cli.version_id`, same id as the page header via `serve.build_info`); the guide's ticket step uses it. Test: `test_help_text.test_version_flag_prints_the_header_id`.
