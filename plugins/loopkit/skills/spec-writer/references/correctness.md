# Correctness by construction — the spec-time pass

Read this during spec-writing whenever the finding touches state, money, or
anything two actors can reach at once. The order is the method:
**TRUTH → STATES → TRANSITIONS → TYPES → PROOFS.** Each step makes the next one
cheap, and skipping one makes the next one guesswork. EARS lines verify
behaviour per trigger; this pass captures the properties that must hold across
EVERY trigger — the facts a reviewer otherwise meets for the first time as a
production bug.

## 1. Requirements are facts, not features

A feature list says what the system does; a fact list says what must be TRUE.
Walk these ten questions against the finding and write the answers down. A
question with no answer is an inbox question, not a blank to skip:

| Ask                                        | What it yields              |
| ------------------------------------------ | --------------------------- |
| What must always be true?                  | invariants                  |
| What can change over time?                 | state                       |
| What causes change?                        | events / commands           |
| Who or what causes it?                     | actors                      |
| What must never happen?                    | forbidden transitions       |
| What happens when a step fails midway?     | failure semantics           |
| What if the same command arrives twice?    | idempotency requirements    |
| What if two arrive at once?                | races, locking, ordering    |
| Can it be undone?                          | compensation / reversal     |
| Who needs to know it happened?             | audit / history             |

## 2. The invariant catalog

Every spec carries an `## Invariants` section holding this table (the
`require_spec_invariants.py` hook refuses a new spec without it, once the
project has opted in):

| ID  | statement                               | kind            | enforced by | verified by |
| --- | --------------------------------------- | --------------- | ----------- | ----------- |
| I1  | balance never negative                  | value           | TBD         | TBD         |
| I2  | a voided entry is never re-posted       | safety          | TBD         | TBD         |
| I3  | every submitted job eventually settles  | liveness        | TBD         | TBD         |

Kinds, and what each costs to enforce — pick the CHEAPEST mechanism that
holds the row, not the strongest:

- **value** — a single field's legal range. A type or a CHECK constraint.
- **entity** — a relation between one record's fields. A constructor that
  refuses to build the illegal shape.
- **aggregate** — holds across one entity and its children. One transaction,
  one writer.
- **cross-aggregate** — holds across entities. Usually EVENTUAL — say the
  window, and what a reader sees inside it.
- **safety** — "never happens" over time (never shipped before paid). A
  forbidden transition; model-checkable.
- **liveness** — "eventually happens" (every timeout eventually reconciled).
  Needs a driver (a retry, a sweep); model-checkable.

TBD is legal at spec time in the last two columns. It is NOT legal at
acceptance: the reviewer grades every row, and a row still TBD is
`unverifiable`, which makes the verdict BLOCKED, not PASS.

**A `safety` or `liveness` row is a routing instruction.** That is the
`loopkit:run-state-model` shape even when no retry or second writer is visible
yet — read that skill's trigger list and hand the design to it; the trace it
returns is evidence the criteria cite.

## 3. States before schema

For stateful behaviour, draw the lifecycle BEFORE anyone draws a table:
the states, and the legal transitions between them. Then ask the impossible-
states question: **can the representation express a state the lifecycle
forbids?** Four booleans allow sixteen combinations; if six are legal, ten
bugs are pre-approved. The spec names the legal states as one enumeration
(one status field, a sum type, a state table), never as independent flags
whose combinations nobody enumerated.

## 4. Transitions before entities

Specify every transition with this template — each filled template becomes one
or more EARS lines almost mechanically:

```
Transition: <name>
  current state:  <which states may receive the command>
  command:        <what arrives, with payload>
  preconditions:  <what must be checked, beyond the state itself>
  resulting state:<where it lands>
  invariants kept:<the catalog IDs this transition must preserve>
  failures:       <each way it can refuse, and what the caller sees>
  side effects:   <emails, events, ledger rows — exactly once? at least once?>
```

A command arriving in a state the template does not list is a REFUSAL, not an
error path to invent at implementation time.

## 5. Types enforce the model; the boundary parses

Two notes the implementer needs in the spec, because retrofitting them is a
rewrite:

- **Illegal states unrepresentable, by the least powerful means.** The ladder,
  weakest first: enum → sum type → required/product fields → opaque type with
  a checked constructor → typestate → refinement. Climb only until the
  invariant holds; past that is ceremony.
- **External data is untrusted until parsed, ONCE, at the boundary.** A
  request body, a webhook, a vendor response enters as bytes and leaves the
  boundary as a domain type or a refusal. Inside the domain, nothing
  re-validates — if inner code still checks, the boundary is leaky, and that
  is a finding.

## 6. Properties, not examples

An example test proves one point in the input space; an invariant is a claim
over all of it. For every catalog row, `verified by` should name the strongest
affordable check: unit test (one point) → property test (many points) → model
check (all reachable states, small model) → the state-model trace from
`loopkit:run-state-model`. An invariant verified only by the example that
inspired it is pinned, not verified.

## Gotchas

- The catalog's last two columns are where this dies. "Enforced by: code
  review" is nobody; name a constraint, a constructor, a test, a hook.
- Do not let EARS lines and the catalog drift: every forbidden transition in
  the catalog needs its refusing EARS line, and the reviewer will diff them.
- Independent booleans for dependent facts is the single commonest impossible-
  states bug; hunt it in every schema the spec proposes.
- Idempotency is a question, never an assumption — ask what the SECOND
  identical command does in every state the template lists.
