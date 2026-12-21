# The review pipeline in detail

Companion to the SKILL.md; this file holds the artifact shapes, the specialist
rubric, the gates and the report template. The estimation cards themselves are
in `../../loop-assess/references/nfr-rubric.md`.

## Stage 1 — recon artifacts

**System map** (JSON or table, committed with the review): one entry per
component — name, kind (service, db, cache, queue, third party), calls out
(target, sync/async, timeout as CONFIGURED, retry policy as CONFIGURED). A
timeout you assumed is a finding about missing configuration, not a value.

**Load map**: one entry per top user action — the boxes it touches in order,
calls_per_request per box (an N+1 shows up here as a number, not an opinion),
`hidden_write: true` wherever a read path writes (counters, last-seen stamps,
audit rows). Every number carries `unit` and `source` (file:line, metrics row,
or the stated input it came from). **No source means it is not a number yet.**

## Stage 2 — the nine specialists

One pass per Card A question, each grading PASS / GAP / UNKNOWN against the
load map. Run them as parallel subagents when available; a specialist sees the
recon artifacts and its own row only, which keeps one NFR's optimism from
leaking into another's grade.

| id | NFR               | red flags to hunt (report "checked, not found" when clean)        |
| -- | ----------------- | ----------------------------------------------------------------- |
| N1 | load / throughput | no stated peak; capacity claims with no measurement               |
| N2 | read:write        | hidden writes on read paths; cache fronting a write-heavy store   |
| N3 | storage/retention | unbounded tables; no archival; pagination absent on big lists     |
| N4 | geography/latency | cross-region sync calls on a hot path; physics vs the p99 target  |
| N5 | latency budget    | p99 unset; budget unallocated across boxes; averages quoted       |
| N6 | availability      | SPOFs; health checks that ask "is the world fine" instead of "can I serve"; retries with no budget |
| N7 | consistency       | "eventually" with no window; global answers to per-operation questions |
| N8 | RPO/RTO           | backups never restore-tested (a backup is a hope until restored, <90 days); replication mode vs stated RPO |
| N9 | security/PII/cost | PII on unaudited paths; authz checked client-side only; spend with no ceiling |

## Stage 5 — the adversarial verifier

For each Medium+ finding, a fresh pass (a different agent where available)
whose job is to kill it:

1. open every cited line — does it say what the finding says?
2. re-run the math in code — do the units cancel? same answer?
3. hunt the mitigation the finder missed — config, cache, constraint, retry
   budget, a queue already absorbing the peak
4. is the severity real at today's load and the stated horizon?

Outcome per finding: CONFIRMED / DOWNGRADED (with new severity and why) /
REJECTED (to the appendix with the reason). The verifier never softens wording
as a favour; it changes grades only with evidence.

## Finding schema

Every finding, whatever stage produced it:

```json
{
  "id": "F-N2-01",
  "nfr": "N2",
  "title": "GET /thing writes a view counter per request",
  "grade": "GAP",
  "severity": "High",
  "hot_path": "view-thing",
  "evidence": ["<file>:<line> of the handler that writes"],
  "numbers": [
    {"name": "write amplification", "formula": "1 write per read",
     "value": 1.0, "unit": "writes/read", "source": "<file>:<line>"}
  ],
  "target": "read:write 100:1 (stated input)",
  "actual": "1:1 on this path",
  "user_impact": "cache layer defends nothing; db takes full peak",
  "fix": "move counter to async increment batched per 10 s",
  "effort": "S",
  "confidence": "derived",
  "verified": "CONFIRMED"
}
```

`confidence` is one of measured | derived | estimated, and it travels into the
report beside every number.

## Stage 6 — gates (computed, never judged)

| gate | passes when                                                         |
| ---- | ------------------------------------------------------------------- |
| G1   | headroom ≥ 1.0 on every hot-path box at today's peak                |
| G2   | headroom ≥ growth multiplier on every hot-path box                  |
| G3   | p99 budget allocation ≤ target on every hot path (physics included) |
| G4   | no SPOF whose loss exceeds the availability budget                  |
| G5   | backup cadence meets RPO; a restore was TESTED within 90 days       |
| G6   | each operation's consistency need is met by its actual mechanism    |
| G7   | PII paths authenticated, authorised and audited                     |
| G8   | UNKNOWNs ≤ 3 across the review                                      |
| G9   | projected cost within stated budget                                 |

**Verdict:** UNFIT if any of G1, G3, G4, G5, G6, G7 fails (broken today).
FIT WITH RISKS if only G2, G8 or G9 fail (breaks later, or not provable, or
costly). FIT when all pass.

## Stage 7 — report template

```
# NFR & capacity fitness review — <system> — <date>
Verdict: FIT | FIT WITH RISKS | UNFIT
Gates: G1 ✓/✗ … G9 ✓/✗ (one line each: the comparison, with numbers)
Top findings: severity-ordered, each with its numbers and user impact
Fix plan: ranked by severity-removed ÷ effort;
          ladder: config → cache/replica → async → split
UNKNOWNs: each with what input or measurement would resolve it
Appendix: rejected findings, with the verifier's reason
          every script run, with its output
```

The fix plan proposes; it never patches. Each item becomes a triage row via
`loopkit:loop-assess`.
