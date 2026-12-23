<!-- dev-notes: this description is the plan. Open the PR as a DRAFT at step 1 with Plan filled from the notes;
finalize Code read and Subtasks before any code edit; the planner is its only writer. Mark it ready only when
the reviews pass, and merge only after the owner has tested. Title: imperative, under 70 characters. -->

## Flow
```
<the user flow or logic that changes, e.g. click -> details open? -> show details / open photo>
```

## Plan
Goal: <one sentence>. Planner: <agent or person>. Started YYYY-MM-DD. Status: <draft | final | in progress | blocked (why) | done YYYY-MM-DD>.

1. Project: <what it is>
2. Task: <where it sits>
3. Touches: <parts / folders>
4. Nearby: <open PRs, issues #n>
5. Risk: <main risk>

Fixes: <#issue, or none>

## Code read
Navigation: <LSP | text search>. Filled after the draft, before the plan is final.
- `<file or symbol>`: <what it told you; what the draft had wrong>

## Subtasks
| # | Subtask | Files / symbols | Agent | Depends on | Status | Review |
|---|---|---|---|---|---|---|
| 1 | <write the failing test> | `tests/test_x.py::test_y` | <owner> | none | open | <reviewer, pass / changes needed, date, attempt n> |

Subtasks run at the same time only if their files do not overlap and neither changes what the other calls; each in its own worktree. Agents report their row's status and results in a PR comment; the planner updates this table.

## Decisions
- <decision>: <why>. Design changes need the owner's OK before code; lasting ones also go in docs/DETAILS.md.

## Tests run
- `<command>`: <N passed, M skipped>
- GUI: <scripted flow and screenshot review, widths; or "no UI change">
- CI: <run link or "pending">

## Version
<name-X.Y.Z-sha, read off the running build; omit for a change no person runs>

## Review
- Whole change: <reviewer, verdict, date, attempt n, what was sent back and fixed>

## Docs updated
- <docs/DETAILS.md (decision), ...>

## Human checks (at most 3)
1. <one line, with the recommended answer>

## Open for the next dev
- <what is left, where to start, what to read first>

<!-- Follow the target project's rules on commit trailers and AI attribution. -->
