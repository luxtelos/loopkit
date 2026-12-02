---
name: loop-assess
description: Classify a finding before anyone writes a spec — establish the baseline, name the layer (measurement, code, tool, spec, process, architecture, prompt, decision), route it. Mode B audits an instruction file. Use on any `new` triage row, alert, complaint, or "tighten this CLAUDE.md".
---

# loop-assess

The LoopKit pipeline runs `morning-triage → planner → spec-writer → implementer →
reviewer → stop gate → PR`. Look closely at the planner's moves: step 2 extracts
the problem, step 3 outlines the fix. Nothing in between asks _what kind of
problem this is_. The pipeline has exactly one output shape — a spec, then code,
then a PR — so every finding that enters it comes out as code, whether or not
code was the answer.

That is the gap this skill fills. It runs **before** the planner, and it does two
jobs:

- **Mode A — assess a finding.** Establish what is actually true today, classify
  the failure, and route it to the right layer. Only findings classified as
  code-layer continue to `spec-writer`.
- **Mode B — audit an instruction file.** CLAUDE.md, a skill, an agent file are
  prompts. They decay the same way prompts decay, and nothing in the loop
  otherwise measures them.

Pick the mode from what arrived. A GitHub issue, an alert, an owner complaint or
a triage row is Mode A. A request to tighten, clean up or review an instruction
file is Mode B.

**Before either mode: confirm nobody has already ruled.** Check
`inbox/needs-human.md`, the ticket thread and recent `state/` records for a
decision on this exact question. Escalating something the owner settled last
week is the most expensive kind of noise, because it teaches the owner that
escalations can be ignored.

---

## Mode A — assess a finding

### A0. Name where the truth lives, and what you can reach — before any theory

A cause built from one source is a guess with a test suite. The case that made
this a step (2026-10-15): a response-field name and a URL parameter were read as
proof that a user had a pending invite. Both were copies of one stale flag.
Nobody read the identity provider or the database rows, a fix was built and
reviewed, and merged alone it would have turned a harmless redirect loop into a
consent prompt that deletes data. The rule "check several sources" existed. It
was context, so it lost to speed.

So before A1, run the snapshot and paste its output into the assessment:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/source-snapshot.py" --finding "<the finding, verbatim>"
# or append straight into the file (never overwrites an existing section):
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/source-snapshot.py" --finding "…" --into state/<date>-<slug>-assessment.md
```

It writes a `## Sources` table with one row per class in
`.loopkit/sources.json` (identity → identity provider; rows, flags, counts →
database, read-only; behaviour, errors, timing → logs or analytics; code path →
code graph plus git at the deployed commit; rulings and traps → memory; ticket
history → tracker; and `derived` for a value the app computed itself), marks
which classes the finding's nouns touch, and probes which tools answer. A tool
it cannot probe — and every MCP server, which a script cannot see — is
`unknown`, never connected. If your session can see an MCP server, pass
`--session-reported <name>`; it is labelled as yours, not the script's.

Then **read** the systems the claim lives in, and replace every evidence cell
with `read: <what you read, which env>` or `n/a: <why>`. Two rules decide
whether the finding may move on, and `triage_state.py` enforces both at
`spec-draft`, `spec-ready` and `pr-open`:

- **Always at least two `read:` rows on different systems of record, and one
  of them LIVE** — identity, data (read-only) or runtime/logs — whenever the
  finding is about a real user, row, flag or runtime behaviour. Code, memory,
  tracker and `derived` values (response field, URL parameter, cached flag)
  never count as live; a `derived` row is worth zero altogether. Two reads of
  one system are one source.
- A finding that claims nothing live (a doc typo, a refactor, a parser bug)
  says `Live state: none — <why>`. That waives the live read, not the two
  systems: a code-only finding reads code plus memory or the tracker.
  A missing or empty section is refused.
- **Every observation that does not fit is explained.** `## Does not fit`
  holds `- none — <what was checked>`, or one item per contradiction with an
  `explained:` line. The incident's own note — "a plain sign-in did not loop"
  — was the contradiction nobody reconciled.

The gate cannot tell whether a `read:` happened, and it cannot tell a cached
flag written up as a `data` read from a real row — it does not guess from the
text. It makes you say what you read and where, so a reviewer can judge it.
`read: TODO`, `TBD`, `?` and `...` are refused as placeholders.
`.loopkit/sources.json` and `.loopkit/approvers.txt` count only as committed;
an edit or a deletion that is not committed is refused. A committed change is
visible and reviewable, not prevented — it takes effect at once, so change
them in their own commit, never mid-assessment. If a human
decides to move on without the evidence, the door is
`--override-sources "<reason>" --approved-by "<human name>"`. Nothing skips a
human: the approver must be a person (an agent, bot or CI identity is
refused; `.loopkit/approvers.txt`, if present, is the allowlist), and the
reason and approver are written into `state/triage.md`, which the tick commits.

### A1. Establish the baseline before you touch anything

The single most repeated failure in a loop is not a wrong fix. It is a
**measurement that could not have failed**, treated as evidence. Real instances,
all of which passed a gate:

- Four integration suites had never once executed — an env gate was never set,
  so the suite reported success by running nothing.
- A quoted test glob was silently read as a filename filter, so most of the
  suite never ran and CI stayed green.
- A gate script piped through `tail` returned `tail`'s exit code, so a FAIL rode
  into a PR labelled PASS.
- A chat post returned a success link while silently dropping the table that
  carried the entire message.
- An audit tool asked its judge for "3-6 findings" and got exactly 6 on eight of
  nine instruction files. Handed a twelve-line file with nothing wrong with it,
  it still produced 4. Every count it had ever reported was its own output rate
  times the number of files.

That last one is the one to remember, because it was the audit tool. Nothing
protects the instrument you are measuring with from the failure you are using it
to find. The control case is what catches it: feed the thing something you know
is clean, and see whether it can say so.

So before classifying, answer three questions in writing, in `state/`:

1. **What is observably true right now?** One sentence of behaviour, not theory.
   "Checkout returns 500 for any account with no subscription row" is usable.
   "Subscriptions are broken" is not.
2. **What did I run to know that, and could it have failed?** Name the command
   and the signal. If the answer is "CI was green", that is not yet evidence —
   confirm the relevant suite actually executed.
3. **What is the control case?** The ordinary path you are most likely to break
   and least likely to test. If you cannot name it, you cannot tell a fix from a
   regression later.

If you cannot establish a baseline, that is itself the finding. Say so and stop;
do not proceed to a spec. `references/measurement.md` has the recipes — which
gates lie and how to make them honest.

### A2. Classify before proposing a fix

Match the observed behaviour to `references/failure-table.md`. It maps common
symptoms to a layer, and names the reflex to resist for each one. The layers:

| Layer          | Meaning                                         | Where the fix lands                                   |
| -------------- | ----------------------------------------------- | ----------------------------------------------------- |
| `measurement`  | We do not actually know what is true            | A gate or an assertion, before anything else          |
| `code`         | Behaviour is wrong and the logic owns it        | `specs/` → implementer, the normal path               |
| `tool`         | A derived value the prompt should never compute | A deterministic function or script                    |
| `spec`         | Acceptance was wrong, absent, or expired        | Amend `specs/`; re-date era-pins                      |
| `process`      | Git, CI, migration or release mechanics         | A hook, a script, or a runbook                        |
| `architecture` | One pass cannot satisfy the constraint          | Generate → Evaluate → Repair, or a new loop stage     |
| `prompt`       | An instruction file caused it                   | Mode B                                                |
| `decision`     | Nobody has ruled; the loop is guessing          | `inbox/needs-human.md`, with the cost of both options |
| `knowledge`    | Somebody already ruled, or a trap already bit — the fix is a concept, not code | `memory.py knowledge enqueue` (Decision / Trap / Invariant), then close the row |

Only `code` continues to `spec-writer`. Everything else is misfiled if it
becomes a spec, and misfiled work is how a repo grows guard clauses that nobody
can later explain.

When `memory.py recall` (which searches notes AND the knowledge bundle)
returns the ruling or the trap, the finding is `knowledge`: record it (or
link the existing concept to the row's source), give an Invariant or Gate its
`enforced_by`, and close the row. Recurrence within 30 days is the metric.

### A3. Write the assessment down

Findings that stay in the chat window are lost — the state file is the memory.
Write to `state/<date>-<slug>-assessment.md`:

```markdown
Row source: <the triage row's source, exactly as in state/triage.md>

## Observed

<one sentence of behaviour>

## Evidence

<command run, signal read, and why it could have failed>

## Sources

<!-- from source-snapshot.py (A0). One row per class. -->
| class | system of record | evidence |
|---|---|---|
| identity | identity provider | <read: what, env — or n/a: why> |
| data | database | <read: what, env — or n/a: why> |

<!-- when the finding makes no claim about live state, add above the table: -->
<!-- Live state: none — <why no system holds state about this> -->
<!-- (two systems are still required; it waives only the live read) -->

## Does not fit

- <an observation the conclusion does not explain>
  explained: <why it does not change the conclusion>
<!-- or exactly one item: - none — <what was checked> -->

## Control case

<the path a fix must not break>

## Classification

<layer> — <the reflex resisted, and why this layer instead>

## Route

<spec-writer | script | hook | inbox | GER loop | instruction audit>

## Not a code problem

<anything another layer owns, with the recommendation>
```

The last section is required even when it is empty. It is what stops the next
run from re-adding the guard clause this one removed.

`Row source:`, `## Sources` and `## Does not fit` are read by a machine, not
only by people: `triage_state.py` finds the assessment by its `Row source:`
line (exactly one file under `state/` may declare a row; `--assessment <path>`
picks one when two do) and refuses `spec-draft`, `spec-ready` and `pr-open`
until both sections pass A0's two rules.

### A4. Hand off

- `code` → `loopkit:spec-writer`, carrying the control case into the EARS
  criteria so the regression alarm is part of acceptance, not an afterthought.
- `knowledge` → `memory.py knowledge enqueue --type Decision|Trap|Invariant …`
  then `drain`; the row goes to `done` with the concept path as its spec.
- `decision` → **search for precedent first, then** `inbox/needs-human.md`.
  "Nobody has ruled" is a claim, and a claim needs a search behind it. Before
  writing the section, run all three and keep the queries:
  1. the memory adapter — `memory.py recall "<the question's nouns>"`;
  2. the code — grep for the behaviour in question; a ruling that was already
     implemented lives in a guard clause or a test pin, not in a document;
  3. the paper trail — grep `docs/adr/`, `specs/`, and the `RESOLVED` sections
     of the inbox itself.

  If any of them returns the ruling, the finding is `knowledge`, not
  `decision`: take that route and ask nobody. If none does, write the section
  and record the search in it, on one line:

  ```
  Precedent searched: <queries run> → <result>
  ```

  The shape is exact: the label `Precedent searched:` at the start of a plain
  line (not bold, not in a code block or an HTML comment), the arrow `→`
  (U+2192, not `->`), and on each side at least one letter or digit (any
  language; spaces, invisible characters and `!!!` do not count), all on that
  one line.
  `→ no ruling found` is a real result. An empty line, or `none → none`, is a
  search that did not happen written down as one that did, and it is refused:
  `loop-commit.sh` will not commit a new or edited inbox section without a
  usable line, and the stop gate will not let the turn end on one
  (`scripts/check-inbox-precedent.py`; a section left exactly as it was is
  never judged, an edited one is). One known limit, by design: a question
  appended under a section already stamped RESOLVED is not judged, because no
  check can tell a ruling's text from a new question. So a new question always
  goes in a NEW section, never appended to a resolved one. Then state the cost of **both** options, and give the whole
  context in the escalation itself — the facts, the figures, the files — so the
  owner can decide from the escalation alone without a lookup. A bare question
  with one recommended answer reads as a rubber stamp.

  The same goes for a question put to the owner anywhere else — a brief, a
  status, a PR body. Flag it as an owner question and carry its `Precedent
  searched:` line with it; no script reads those places, so there the line is
  a rule you keep rather than a gate that stops you.
- Everything else → the artifact named in Route. An owner ruling that does not
  become a rule, hook, script or runbook in the same session will be re-asked;
  that is the "signs, not chats" rule and it exists because it kept happening.

---

## Mode B — audit an instruction file

CLAUDE.md, `constitution.md`, skills and agent files are prompts. They are never
measured, they only ever grow, and CLAUDE.md itself carries a compliance ceiling
— frontier models reliably follow on the order of 150–200 standing instructions
before compliance degrades — that nothing checks.

Check it — but count the right thing. Only `CLAUDE.md` files load automatically.
`constitution.md` and the contracts are pointer-only: an agent reads them if it
goes looking. Counting all of them together overstates the always-on load.

In a git worktree, **two** `CLAUDE.md` files can load: the parent checkout's and
the worktree's own. If they have drifted the agent is holding two versions of
the same rule. Measure both, then diff them:

```bash
grep -cE '^\s*[-*] ' CLAUDE.md "<parent checkout>/CLAUDE.md"
diff CLAUDE.md "<parent checkout>/CLAUDE.md"
```

Report the auto-loaded count against the ceiling, note how much of it is the
same directive counted twice, and treat any diff hunk as a finding in its own
right — a rule that says two things is worse than a rule nobody reads. If the
count is climbing, deletion is the work, not better wording.

Then run the audit in `references/instruction-audit.md`. Its discipline in short:

- **One change per version.** A batched rewrite gives you a result you cannot
  attribute. Version the file v0, v1, v2, each targeting one named failure.
- **Delete before you add.** Every instruction whose triggering scenario no
  longer exists is now noise competing for the same compliance budget.
- **Trade-offs beat walls.** For judgement calls, a bare "NEVER do X" gets
  broken under pressure or obeyed too rigidly. State the cost of both sides.
- **Order along the dependency chain.** If a later rule depends on an earlier
  decision, it must come after it.

An instruction file change is a change to how every future run behaves, so it
carries the same evidence bar as code: name the failure it fixes, and name the
control case — a behaviour that was correct before and must stay correct.

---

## What this skill will not do

It does not write the fix, the spec or the code. Its output is a classification
and a route, and it is finished when those are on disk. Handing a well-classified
finding to the right agent is the whole job; doing that agent's work as well
collapses the separation of powers the constitution exists to protect.

It also never approves its own downstream work. Whatever it routes, a different
agent implements and a third judges.

## Gotchas

- The first thing to check is whether the owner already ruled. Re-escalating a
  settled question is the most expensive noise there is. For a `decision` that
  check is written down — `Precedent searched: <queries run> → <result>` in the
  inbox section — and a new section without it does not commit.
- A passing check that could not have failed is not evidence: env-gated suites,
  quoted globs, `| tail`. Ask what the signal would look like if the code were
  broken.
- Only `code` continues to the spec-writer. A `decision` that becomes a spec
  encodes a guess into the product.
- The control case is mandatory. A fix without one cannot be told from a
  regression later.
- Mode B counts only auto-loaded files against the ceiling; the contracts and
  constitution are pointer-only and do not count.
- A response field, a URL parameter and a cached flag are the app's copy of
  some system's truth, not the truth. Record them as `derived` (worth zero) and
  read the system they were copied from. Two reads of one system are one
  source; the gate counts systems, not rows.
- `Live state: none — <why>` is a statement a reviewer can disagree with, not a
  way past the gate. It waives only the live read; the two systems stay. Use
  it only when no system holds state the finding is about.
- Rows that were in flight before the gate are not exempt (owner, 2026-10-16:
  "Gate them too"). Add the sections at the row's next move.

## Reference files

- `references/failure-table.md` — symptom → layer, with real cases. Read it
  during A2, every time; the table is the point.
- `references/measurement.md` — the gates that lie and how to get an honest
  signal. Read it during A1 whenever the evidence is a passing check.
- `references/instruction-audit.md` — the Mode B loop in full, with the
  anti-patterns worth deleting on sight.
