# CLAUDE.md — standing rules for every session

<!-- loopkit:begin — managed by /loopkit:init; edit freely, the marker is only used to avoid a second copy -->

## LoopKit standing rules

- The loop is driven by state on disk, not by the chat. `state/triage.md` is
  the queue, `specs/` is the source of truth, `inbox/needs-human.md` is the
  door. Write findings to `state/`, not to the conversation.
- NEVER merge. NEVER approve your own work. NEVER delete history. NEVER stage
  everything — name the files. (All four are refused by the plugin's
  `block_dangerous.py`; the rule stands whether or not the hook catches a new
  spelling.)
- Commit through `loop-commit.sh -m "…" -- <paths>`, never a bare `git commit`.
  Naming files at `git add` time is not enough: the git index is one file per
  worktree, shared by every process in it, so between your add and your commit
  another agent's commit can publish your staged files under its message. The
  wrapper holds `.loopkit/driver.lock` across both steps. A bare commit is
  refused by `require_commit_lock.py`.
- Which stage is next is a lookup: `loop-next.sh`, never a judgement. Advance
  exactly one stage per tick, for every row at it, record each transition keyed
  on `--source`, then stop.
- "Zero regressions" means `test-regressions.sh` passes against the committed
  baseline. Run tests AND lint before claiming done; "runs" is not "right".
- Anything you are less than confident about goes to `inbox/needs-human.md`
  with the whole context and the cost of both options — never into a PR.
- Every owner correction lands as a durable artifact (rule, hook pattern,
  script, runbook, memory) in the same session. Signs, not chats.
- A general, durable file (a template, schema, runbook, answer key) carries
  no real person, firm or client name — no PII, nothing client-identifiable.
  Made-up names only, said to be made up; the real mapping lives in a dated
  `state/` or incident note. (Owner ruling, 2026-12-02.)
- A checker that cannot read its source reports FAILURE — first line says so,
  exit code non-zero — never "clean". A non-zero or unknown exit is never a
  pass, and "green" means "nothing reported failure", not "everything ran".
- Read `FILES.md`, `TOOLS.md` and `COMMANDS.md` before any work; a gate blocks
  work tools until you do.
- When compacting, preserve five sections in this order: Session Intent,
  Files Modified (from `git status`, not memory), Decisions Made, Current
  State, Next Steps. The plugin writes the deterministic parts to
  `.loopkit/session/<id>/precompact.md` before every compaction; read it back.

<!-- loopkit:end -->
