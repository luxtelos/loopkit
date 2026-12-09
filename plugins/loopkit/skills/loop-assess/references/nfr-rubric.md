# NFR rubric — the counting pass for capacity-shaped findings

Read this during A1 whenever the finding is capacity-, latency- or
scale-shaped: "it is slow", "will it hold at 10x", "add a cache / queue /
replica / shard", any proposal that adds a box. The discipline in one line:
**no new box without a number that says the old box is too small** — and a
number has a formula, a unit, and a source, or it is not a number yet.

## Card A — the nine questions that force a box

Each answer FORCES a design consequence. An answer that forces nothing is
decoration; strike it or find the number that gives it teeth.

| #  | Question                                   | Forces                                               |
| -- | ------------------------------------------ | ---------------------------------------------------- |
| A1 | How many users / actions per day?          | the load number everything below derives from        |
| A2 | Read:write ratio?                          | cache and replica strategy; which side to optimise   |
| A3 | Record size and retention?                 | storage, archival, pagination                        |
| A4 | Where are the users?                       | regions, CDN, latency floor (physics is not tunable) |
| A5 | p99 latency target per hot path?           | the time budget each box on the path spends from     |
| A6 | Availability / downtime budget?            | redundancy, failover, SPOF elimination               |
| A7 | Consistency per OPERATION?                 | transactions vs eventual; per operation, not global  |
| A8 | RPO / RTO — how much data loss is OK?      | backup cadence, replication mode, restore drills     |
| A9 | Budget and team size?                      | the ceiling on everything above                      |

Classic traps: percentiles, never averages (an average hides every victim);
and the HIDDEN WRITE on a read path — a view counter, a last-seen stamp, an
audit row — which silently inverts A2 and invalidates every cache conclusion
built on it. Hunt hidden writes explicitly and say "checked, not found" when
clean.

## Card B — the eight formulas (run them in code)

The arithmetic runs in a script committed with the assessment, never in the
model's head. Every output line carries value, unit and the source of each
input.

| #  | Formula                                                        |
| -- | -------------------------------------------------------------- |
| B1 | avg rate = actions per day ÷ 86,400 s                          |
| B2 | peak rate ≈ avg × 3 (unless measured; then use the measurement)|
| B3 | reads = writes × read:write ratio                              |
| B4 | storage = writes/day × bytes/record × 365 × years × copies     |
| B5 | bandwidth = rate × bytes per request                           |
| B6 | cache size ≈ 20% of hot set × bytes/record                     |
| B7 | DB load = peak reads × (1 − cache hit ratio)                   |
| B8 | workers: L = λ × W (Little's law), planned at ~70% busy        |

**Headroom per box on the hot path** = capacity ÷ (peak × calls_per_request).
Bands: below 1.0 is broken at today's peak; below the growth multiplier
breaks inside the planning horizon; above ~20 is over-provisioned (a cost
finding, not a safety one).

## Card C — sanity anchors

Reject or re-derive any number these make absurd. Anchors are order-of-
magnitude tools; a box's real capacity is "estimated" until measured ON THAT
BOX, and the label travels with the number.

- A day is ~10^5 seconds (86,400).
- RAM ~100 ns; SSD ~0.1 ms; same-DC round trip ~0.5 ms; cross-continent
  ~150–200 ms. No tuning beats geography.
- Nines: 99.9% ≈ 43 min down/month; 99.99% ≈ 4.3 min/month.
- Typical single-box orders of magnitude: a web server ~10^3 req/s, a tuned
  Postgres ~10^4 simple reads/s, Redis ~10^5 ops/s — estimates, not promises.
- Off by 10x against an anchor means the formula or the input is wrong;
  re-derive once, and if it still disagrees, the number is UNKNOWN and that
  is the finding.

## The no-new-box test

A proposal to add infrastructure (cache, queue, replica, shard, service,
"move to microservices") must answer three questions with numbers:

1. What number says the current box is too small? (headroom, from Card B)
2. What does the new box break? (consistency, a second thing to fail, ops
   burden — every box is a new failure mode)
3. What is the cheaper step first? The ladder: config/tuning → cache or
   replica → async/queue → only then splitting services.

No number → the finding is not `code`; it is `decision` (someone wants a box)
or `measurement` (nobody knows the load). Route it there, and say so.

## Gotchas

- UNKNOWN beats a silent guess. A blank input stays blank and becomes a
  finding; an invented load figure becomes an architecture nobody agreed to.
- "CI handles it" and "the cloud scales" are not capacities. A capacity has
  a unit and a source or it does not exist.
- Never load-test production to get the number; a measurement that can cause
  the outage it predicts is not a measurement.
