---
name: nfr-capacity-review
description: Read-only fitness review of a system against its non-functional requirements — map the hot paths, grade the nine NFRs, estimate capacity and headroom in code, adversarially verify every finding, compute gates, verdict FIT / FIT WITH RISKS / UNFIT. Use when someone asks "will it scale", "where does it break first", "are we ready for launch/10x", or for an NFR audit or capacity review of a service or architecture.
---

# nfr-capacity-review

A review, not a fix: it changes nothing, and its output is a report whose
every number has a formula, a unit and a source. The rubric it grades against
is `../loop-assess/references/nfr-rubric.md` (Cards A/B/C — read it first);
the stage-by-stage procedure, finding schema, gates and report template are in
`references/pipeline.md` (read it, do not skim it — the gates are computed,
not judged).

## Inputs

Collect before starting; a blank stays blank and becomes an UNKNOWN finding,
never a silent guess:

- the paths or repo to review, and the entry points of the top user actions
- load facts: users or actions/day, growth multiplier and horizon, any
  measured peaks (with their source)
- targets: p99 per hot path, availability, RPO/RTO, consistency expectations
- constraints: budget, team size, regions
- metrics/dashboards if they exist (their names are sources; screenshots are
  not numbers)

## Pipeline (seven stages, in order)

1. **Recon** — walk the code and write two artifacts: a system map (components,
   who calls whom, sync/async, timeouts and retries as configured, not as
   assumed) and a load map (each top action traced box by box, with
   calls-per-request and every **hidden write on a read path** flagged). Every
   entry cites file:line or a metrics row.
2. **Grade the nine NFRs** (Card A). Each gets PASS / GAP / UNKNOWN with its
   red-flag hunt run and "checked, not found" recorded. Independent passes per
   NFR beat one blended pass; use subagents where available.
3. **Estimate** (Card B). Write a script, run it, commit its output: rates,
   peaks, storage, cache, and **headroom per box per hot path**. Arithmetic in
   code, never in the model's head.
4. **Sanity-check** (Card C). Any number off 10x against an anchor, unit-less
   or source-less is re-derived once, then becomes UNKNOWN.
5. **Verify adversarially.** Every finding of Medium+ severity is attacked
   with the four checks (evidence exists, math holds in code, no missed
   mitigation, severity fair) → confirmed / downgraded / rejected. Rejected
   findings go to an appendix with the reason, not into the bin.
6. **Compute the gates** G1–G9 from the numbers (pipeline.md has the table).
   A gate is a comparison, not an opinion.
7. **Write the report** on the fixed template, fix plan ranked by
   severity-removed ÷ effort, preferring config → cache/replica → async →
   only then splitting services.

## Where it hands off

Findings do not become fixes here. Each confirmed finding is a row for the
loop: route it through `loopkit:loop-assess` (most are `code`, some are
`decision` — a missing target number is always `decision`). The report cites
this review as the finding's evidence.

## Gotchas

- Never load-test production, and never "fix while reviewing" — the review is
  read-only or its own numbers are suspect.
- UNKNOWN is a result. More than three UNKNOWNs fails gate G8 by itself: the
  system may be fine, but nobody can show it, and that is the finding.
- The hidden write on a read path is the rubric's classic killer: one audit
  row inside a GET inverts the read:write ratio and every cache conclusion
  downstream. Hunt it explicitly in recon.
- Box capacities are "estimated" until measured on that box; the label
  travels with the number into the report.
- Verdict words are fixed: FIT, FIT WITH RISKS (only growth/UNKNOWN/cost
  gates failing), UNFIT (any today-gate failing). Do not invent a fourth.
