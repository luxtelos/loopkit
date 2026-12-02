# Owner asks — the ledger

Every ask the owner makes in chat lands here as one row, the same turn.
A row may be parked, but never silently: while an ask is `open`, `wake_when`
must name a condition someone can test. `check-owner-asks.py` reads this file
at the top of every tick and flags what breaks that rule.

Statuses: `open` (nobody on it) · `doing` · `done` · `dropped` (owner said so).

| opened | ask (the owner's words, short) | status | wake_when |
| ------ | ------------------------------ | ------ | --------- |
