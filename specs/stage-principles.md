# Stage principles — correctness and capacity disciplines at the right loop stage

Status: implemented with this spec (paper trail for the PR that adds it).
Date: 2026-12-09.

## Outcome

An agent running the loop meets the correctness-by-construction questions at
spec time, the capacity arithmetic at assess time, and the adversarial
verifier bar at review time — and a new spec physically cannot omit its
invariant catalog once a project opts in.

## Scope

In: spec-writer, loop-assess, acceptance-review, reviewer agent, a new
nfr-capacity-review skill, one new PreToolUse hook with tests, init template.
Out: any change to loop-next.sh stage order; any project-specific content;
enforcement of catalog QUALITY (a hook can see that a section exists, not
that it is honest — that stays the reviewer's job).

## Invariants

| ID | statement                                                                 | kind   | enforced by                              | verified by                              |
| -- | ------------------------------------------------------------------------- | ------ | ---------------------------------------- | ---------------------------------------- |
| I1 | a NEW specs/*.md without a catalog or opt-out never lands (opted-in proj) | safety | hooks/require_spec_invariants.py exit 2  | test_require_spec_invariants.py case 1    |
| I2 | amendments to existing specs are never gated by I1's hook                 | safety | creates_new_spec() existence check       | test cases "amendments and non-targets"   |
| I3 | the gate is passive until .loopkit/spec-sections.txt exists               | entity | main() opt-in check                      | test case "passive without opt-in"        |
| I4 | a crash or bad config in the hook allows, never blocks                    | safety | crash=ALLOW contract; re.error skip      | test case "a bad regex never blocks"      |

## Acceptance criteria

- WHEN a Write creates `specs/x.md` without an `## Invariants` heading or an
  `Invariants: none — <why>` line in an opted-in project, the system SHALL
  exit 2 naming the file and the kill switch.
  Check: `python3 plugins/loopkit/hooks/test_require_spec_invariants.py`.
- WHEN the same Write carries either shape, the system SHALL exit 0.
  Check: same test file.
- IF `.loopkit/spec-sections.txt` is absent, THEN the hook SHALL exit 0 for
  every input. Check: same test file.
- WHEN `/loopkit:init` runs in a fresh project, the system SHALL lay down
  `.loopkit/spec-sections.txt` and never overwrite an existing one.
  Check: `bash plugins/loopkit/scripts/loopkit-init.sh` twice in a scratch dir;
  second run says KEPT.
- WHILE reviewing a spec that carries a TBD invariant row, the reviewer SHALL
  grade it `unverifiable` (BLOCKED arithmetic). Check: reading
  `skills/acceptance-review/SKILL.md` — instruction-layer, judged by the
  reviewer, deliberately not hook-enforced (see Scope).

## Edge cases

- Boundary: empty spec content → blocked (it is a new spec with no catalog);
  opt-in file with only comments → default rule still enforced.
- Error: malformed hook stdin, non-dict payload, bad regex in config → allow.
- Concurrency: not applicable — the hook reads one tool call's payload and
  shares no state; two simultaneous spec writes are each judged alone.
