---
name: Bug
about: A bug and its debug record (dev-notes STANDARD.md 5.1). Steps 1-3 before any fix.
labels: bug
---

<!-- dev-notes: the issue body holds steps 1-3; add steps 4-7 as they happen, here or in comments. -->

## 1. Triage
<symptom, where, how often>

## 2. Narrow, with a delta
- Last good: <commit / run>
- First bad: <commit / run>
- Changed between: <...>
- Breaking combination: <...>

## 3. Document
Brief: <two lines>. Details: <repro steps, logs>.

## 4. Hypotheses
| H | Cause | Test | Result |
|---|---|---|---|
| H1 | <cause> | <how to test> | <open / ruled out / confirmed> |

## 5. Test each
<what was run, what it showed; update 1-4 as results come in>

## 6. Review
<other scenarios, side effects of the fix, missed hypotheses>

## 7. Verify
<the test that now passes, run id>. Fixed in <PR #n>.
