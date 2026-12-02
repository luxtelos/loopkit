# Changelog

## 0.2.8 — 2026-12-02

A finding moves forward only on evidence it wrote down. Owner request,
2026-10-15. ADR 0008; the EARS spec is a draft at
`state/2026-10-15-spec-draft-evidence-gate.md` awaiting ratification.

### Why

A loop built and reviewed a fix on a one-source cause: a response-field name
and a URL parameter, both copies of one stale flag, were read as proof that a
user had a pending invite. Nobody read the identity provider or the database
rows; three later reads showed there was no invite. Merged alone, the fix would
have turned a harmless redirect loop into a consent prompt that deletes data.
"Check several sources" already existed as a rule in context. Nothing enforced
it, and the loop's own note that a plain sign-in did not loop — the
contradiction — was never reconciled.

### Added

- **The evidence gate in `triage_state.py`.** `update` and `upsert` refuse
  `spec-draft`, `spec-ready` and `pr-open` unless the row's assessment carries
  a `## Sources` section with at least two `read:` rows on **different systems
  of record**, at least one of them from a **live** class (identity, data,
  runtime) unless the section declares `Live state: none — <why>` (owner
  ruling 2026-10-16: "both above options are needed"; the declaration waives
  only the live read, never the two systems — a code-only finding reads code
  plus memory or the tracker), and a
  `## Does not fit` section that is either `- none — <what was checked>` or one
  item per contradiction, each with `explained:`. A missing section, an empty
  one, leftover placeholders, an unknown class or an unexplained item is
  refused, with the reason listed. The gate is pure and runs before the
  verdict gate, so a refusal leaves no transition, no row change and no
  override behind. It fails closed when its checker or `sources.json` cannot
  be read.
- **Independence is counted over systems, not rows.** Each sources row names a
  class; the class maps to a system in `.loopkit/sources.json`. Two rows of one
  class, or two classes on one system, count once. Class `derived` — a response
  field, a URL parameter, a cached flag — is recorded and worth zero.
- **`--override-sources "<reason>" --approved-by "<human name>"`.** Owner
  ruling 2026-10-16: "nothing skips a human in loop at least once". An
  override without a named approver is refused, and so is an approver that
  looks like an agent or process (a role or tool word such as `agent`, `bot`,
  `claude`, `reviewer`, `ci`; a `[bot]` tag; an `@` address; a 4+ digit id; or
  the acting `LOOPKIT_AGENT`). `.loopkit/approvers.txt`, if present, is a
  strict allowlist of the humans who may approve. There is no label-based skip
  of any kind. The reason and the approver are written to the ledger AND under
  `## Evidence-gate overrides` in `state/triage.md`, so they are committed with
  the tick — the ledger never is. Recorded only after the row write succeeded;
  an empty reason is refused.
- **The gate's own configuration is trusted only as committed.**
  `.loopkit/sources.json` and `.loopkit/approvers.txt` are refused by
  `protect_governance.py` (Write, Edit, shell redirect), and — because that
  hook is a tool blocklist an interpreter can walk past — `triage_state.py`
  also refuses to trust either file unless it is tracked and identical in the
  working tree, the index and HEAD; a deletion of a committed file, staged
  or not, counts as an uncommitted change, and the bytes on disk are compared
  with HEAD so `skip-worktree` / `assume-unchanged` cannot hide an edit. So a change to who may approve, or
  to what counts as a source, is always a commit that can be seen and
  reviewed — visible, not prevented. **Commit `.loopkit/sources.json` after
  init**, or the gate refuses until you do.
- Placeholder reads (`read: TODO`, `TBD`, `?`, `...`, `<…>`) are refused, and
  `explained:` counts only at the start of its own line under the item.
- The approver may not equal `LOOPKIT_AGENT`, `GIT_AUTHOR_NAME` or
  `GIT_COMMITTER_NAME` when set, even if allowlisted. Nothing in the plugin
  sets `LOOPKIT_AGENT`; `git config user.name` is not used (locally it is
  usually the human's own name).
- **`scripts/source-snapshot.py`** (loop-assess step A0): writes the
  `## Sources` skeleton, one row per class, matches the finding's nouns to
  classes as a suggestion, and probes which CLIs answer. Anything it cannot
  probe — including every MCP server — is `unknown`, never connected; MCP
  server names are printed, their configuration never is.
- **`templates/loopkit/sources.json`**, laid down by init; identical to the
  built-in defaults (pinned).
- **`loopkit_core/evidence.py`**, the pure parser.
- Pins: `tests/pins/evidence-gate.py` (299 cases) and
  `tests/pins/evidence-gate-prove-red.sh` (43 mutations, one per half of the
  gate, each in a scratch copy).

### Fixed (landed on main after 0.2.7 — #45, #49 — and ships in this release)

- **A citation pin bound a SET of lines, not the line it named.** Pass 2 of
  `check-citations.py` matched a pin with `any(...)` across every citation of
  that path in that document. Where a document cites a file once that is exact;
  where it cites the file many times, the pin asserted only that SOMEWHERE in
  the document a citation landed on a matching line — never that the sentence
  making the claim did. Measured on this repo: rotating all 16
  `triage_state.py` citations in `specs/blocked-waits-on-what.md` onto each
  other's lines — every citation wrong, the cited set unchanged — still printed
  `PASS — every citation points at what it claims`. Twelve of the fifteen pins
  sat over a multiply-cited path, so twelve pins were non-binding. Nothing in
  the repository was wrong and the gate was green; the tripwire was simply
  absent, which is the defect class this project hunts hardest — a gate that
  cannot go red.
  The missing information was never a matching subtlety. The config knows which
  line a claim is about (the regex) and the document knows which lines it cites,
  but nothing recorded WHICH citation realises WHICH claim, and no set
  arithmetic recovers it: a rotation closed over the cited set leaves every
  set-derived fact identical. So a pin now takes an optional fifth element, an
  ANCHOR regex matched against the citing document's own prose within
  `ANCHOR_WINDOW` (2) lines of a citation. It selects the one citation the pin
  is about, and that citation's line is checked exactly.
  The two cases are distinguished rather than collapsed: a path cited once needs
  no anchor and four-element pins keep working; an anchored pin binds one line;
  an anchor of `"*"` asks for the old cited-somewhere meaning on purpose; and a
  pin over a multiply-cited path with no anchor is now REFUSED, with the cited
  line numbers in the message, rather than passed while reading as binding.
  The twelve pins in `.loopkit/citations.json` carry anchors, and the same
  rotation now fails ten pins, each naming the wrong line and the right one.
  Five cases in `tests/selftest.sh` pin the tripwire; three of them pass against
  the pre-fix script, which is the bug, and the other two are the control that
  proves the fixture can distinguish.

- **The forced stop gate could never pass on this repo.** The reviewer's
  `LOOP_FORCE_GATE=1 bash stop_gate.sh` runs `tests/selftest.sh`, and that
  suite runs the same gate a dozen times as a child against scratch repos. Every
  nested run inherited the outer gate's environment — the `LOOP_FORCE_GATE=1`
  from the command line, and `config.env`'s `LOOP_*_CMD` lines exported by the
  gate's `set -a` — so the "unchanged tree must SKIP" assertions ran a suite
  instead, and the nested gate went looking for `tests/selftest-report.sh`
  inside a scratch repo. Six failures on 2026-09-18, all the harness's own
  environment; the same tree in a clean shell had none. A gate that cannot pass
  is the same defect as one that cannot fail. Fixed in the harness, not the
  gate: one helper, `tests/lib/scrub-gate-env.sh`, sourced at the top of every
  test that runs the gate as a child, scrubs exported `LOOP_*`, `GATE_BASE`,
  `CLAUDE_PROJECT_DIR` and `CLAUDE_PLUGIN_ROOT` at entry and keeps whatever a
  test sets afterwards. `tests/pins/nested-gate-env-hermetic.sh` runs the
  branch-shapes pin and the suite's nested assertions under that exact
  environment, finds every caller by grep, and is red when the scrub is
  reverted. `stop_gate.sh` is unchanged on purpose: its export is what lets
  `test-regressions.sh` read the config at all.

### Changed

- `loop-assess`: new step A0; the A3 template gains `Row source:`,
  `## Sources` and `## Does not fit`. `loop-tick` documents the gate.
- `tests/pins/pr-open-needs-a-verdict.py`: its scratch rows now carry a
  passing assessment, so it keeps testing exactly the verdict gate.
- `tests/pins/loop-next-output-parity.py`: each fixture row at a gated status
  gets a minimal `Live state: none` assessment (code + tracker) beside the queue (an override
  would need a human approver, and no human approved a fixture); an older
  recorder ignores the file, so `--regen <older ref>` still works.
- `tests/selftest.sh`: the end-to-end `spec-draft` move first proves the
  refusal with no assessment, then writes one; and `docs/GETTING-STARTED.md`'s
  citation of the suite's citation-gate line moved with it (now 432).

### Upgrading

No grandfathering (owner ruling 2026-10-16: "Gate them too"). A row already
past `new` meets the gate at its next `spec-draft`, `spec-ready` or `pr-open`
move. Add the two sections to its assessment, or
override with a reason and a named human approver (for example
`--override-sources "pre-0.2.8 row, evidence not recorded" --approved-by "<you>"`).

## 0.2.7 — 2026-12-02

The Stop review can no longer trap a session that is waiting.

### Fixed

- **The Stop review's model judge stays on, and blocks at most once in a row.**
  The agent-type Stop hook asked a model to find the changed code and run
  acceptance-review. In a real session it blocked a main session that was
  correctly waiting on background agents more than 30 times, until Claude Code
  overrode it ("A hook blocked the turn from ending 9 consecutive times"). It
  never read `stop_hook_active`. Claude Code runs every Stop hook in parallel,
  so a command hook placed in front of it could not have stopped it; it is
  replaced by `hooks/stop_review.py`, a command hook, which runs the model
  judge itself (owner decision, 2026-10-16: the judge stays on by default).
  Because the hook runs the judge, the hook alone decides whether a verdict
  can block: on the first stop a `VERDICT: REJECT` blocks once; when
  `stop_hook_active` is true the stop is always allowed, and the judge's
  verdict on that second firing is recorded in `state/ticks.jsonl` and in the
  output, never enforced.
- **Waiting on background work is an explicit pass.** Allowed when Claude
  Code's `background_tasks` lists a task that is still running AND the
  session's last message contains `LOOPKIT:WAITING`. Neither alone is enough:
  a perpetual log monitor is not a reason to stop, and the word without a
  running task is just a word. The session is judged again when it is
  re-invoked with the results. A Claude Code that does not send
  `background_tasks` gets no waiting pass.
- **Only this turn's changes are judged.** `stop_review.py turn-start`, a new
  UserPromptSubmit hook, records HEAD and a content hash of every file already
  dirty when the turn starts (in `$TMPDIR`, keyed by session and repo root).
  Untracked files from other work, files dirty before the turn and left
  alone, and untracked nested worktrees are no longer graded.
- **The main session can vouch for a no-code turn.** When there is no turn
  record, the hook accepts `.loopkit/turn-evidence.json` only when the
  session wrote it itself (`stop_review.py write-evidence` records
  `$CLAUDE_CODE_SESSION_ID`, and the file's `session_id` must equal the Stop
  input's), at the current HEAD, with a finite `written_at` no older than
  `LOOPKIT_EVIDENCE_MAX_AGE` seconds (default 900) and at most 5 s in the
  future, and never when it lists a code file. `NaN` and `Infinity` (which
  Python's JSON reader accepts) are refused. With a turn record, git's
  measurement wins over the file. Init now gitignores it. No hook writes the
  file; the judge's file list comes from the hook's own git measurement,
  written into its prompt.
- **An internal error never frees a first stop.** If the hook crashes on the
  first stop of a chain it blocks once, with the error as the reason; only
  with `stop_hook_active` true does a crash allow. Unreadable input (not
  JSON) still allows, because without a payload a first stop cannot be told
  from a second.
- **git failing is not "no code changed".** When git cannot list the turn's
  changes (non-zero exit, a timeout past `LOOPKIT_GIT_TIMEOUT` seconds,
  default 30, a path it cannot decode, a corrupt index, or no git on PATH),
  the first stop blocks once with the reason and the failure goes to the
  ticks ledger. Before, it was read as "nothing changed" and the stop passed
  silently, with no judge. The same holds when git fails to find the
  checkout at all: a hung git, `git rev-parse` exiting 128 (as "dubious
  ownership" does), a corrupt `.git/HEAD`, or a broken repo nested inside a
  healthy one (git skipped it and answered for the parent). Only a directory
  with no `.git` at or above it, and no timeout, counts as "not a git
  checkout". An integer `written_at` too big for a float is a refusal, not an
  internal error.
- **A command hook has no tools to be denied.** The old checker could never
  pass when its own Bash or memory tools were refused.

### Changed

- The judge is `claude -p` with Read, Grep and Glob only
  (`--disallowedTools Bash`), hooks switched off for that run
  (`--settings '{"disableAllHooks": true}'`), and `LOOPKIT_STOP_REVIEW_NESTED=1`
  so neither Stop hook runs inside it. It never runs git: the hook writes its own
  git changed-file list into the judge's prompt and hands it
  the turn's code files and the evidence file. Its last line must be
  `VERDICT: PASS` or `VERDICT: REJECT <reason>`. It does not run when the
  session is waiting, when no code changed, or when a valid evidence file
  covers an unscoped turn.
- `LOOP_STOP_REVIEW_CMD` swaps the judge (exit 0 = PASS; the turn's files
  arrive in `LOOPKIT_TURN_CODE_FILES`). `LOOP_STOP_REVIEW_JUDGE=off` turns it
  off; `LOOPKIT_JUDGE_CLAUDE` names the CLI. With no verdict (CLI missing,
  timeout, no `VERDICT:` line, judge off) the hook blocks once with the turn's
  files and asks for the `loopkit:reviewer` agent.
- `hooks/stop_gate.sh` (tests, lint, typecheck, build) is unchanged except
  that it stands down inside the judge's own session.

### Pinned

- `tests/pins/stop-review-loop.sh` drives the hook with real Stop payloads:
  a second stop with `stop_hook_active`, a waiting session, a valid and a stale
  evidence file, the scope cases, and the control (no background work, real
  unfinished code: refused), and a run with no `bash` on PATH at all, where
  the evidence verdicts still come out right — the old checker failed because
  its Bash was denied, and permission allow rules did not reach it.
  `tests/pins/stop-review-prove-red.sh` breaks each rule in a scratch copy and
  requires the pin to fail on the case guarding it (18 mutations). The judge
  is a stub in every case: no test calls a real model.

## 0.2.6 — 2026-12-02

The message-side release. Every guard before this one watched tool calls;
none watched the message an agent sends its owner. A downstream 7-day
retrospective (91 logged mistakes) found the largest mistake families all
left through that door, so 0.2.6 puts gates on it: the ask gate, cause-proof,
no-repeat and the owner-asks ledger (#69, #70); a scan that cannot read now
fails loudly (#68); and two standing rules plus secret-print block patterns
ship with init (#71). Each PR passed an independent adversarial review, three
of them only after a REJECT and a fix. New gates are passive until init lays
their opt-in file down, and each has a kill-switch name.

### Fixed

- **`loop-scan.py` no longer fails silently green.** When GitHub PRs or
  issues cannot be read (auth or network), the report's FIRST line now says
  `SCAN FAILED TO READ: …`, the trailer says `SCAN: INCOMPLETE` instead of
  `SCAN: done`, and the exit code is 2 instead of 0. Found by a downstream
  7-day retrospective: tick logs recorded `[scan exit 0] … PRS: could not
  read` at least seven times in one day, and each was read as "no change".
  A checker that cannot read its source must fail, not report quietly.
  End-to-end pin in `test_loop_scan.py` (stub `gh` that exits 1).

### Added (standing rules + shipped block-pattern defaults)

- **Two standing rules in the init snippet (and this repo's own CLAUDE.md):**
  a general, durable file carries no real person, firm or client name (made-up
  names only; the real mapping lives in a dated state/ or incident note —
  owner ruling 2026-12-02), and a checker that cannot read its source reports
  failure, never "clean" (non-zero first; an unknown exit is never a pass).
- **Two active defaults in the shipped `block-patterns.txt`:**
  `print-secret-var` (echo/printf of a `$…SECRET/TOKEN/API_KEY/PAT…` variable,
  and `printenv` of one — the value lands in the transcript, which is the
  same burn as pasting it) and `env-dump` (a bare `env`/`printenv` prints
  every secret the process holds). Deliberately EXTRAS, not built-ins: the
  built-in suite pins `echo $VAR` idioms as must-allow for bare projects, and
  that stays; a project that gets these from `/loopkit:init` can switch each
  off by name. Cases ride in `test_block_dangerous.py`.

### Added (with the ask gate: the message-side guards)

- **`require_cause_proof.py`** — a turn-ending message or chat post that
  names a cause ("root cause", "caused by", "failed because" ...) must carry
  a `Proof:` line or a `Guess:` label. About 30 of the 91 retrospective
  mistakes were a guess said as a fact and retracted later; the reader must
  be able to tell evidence from belief. Passive until
  `.loopkit/cause-words.txt` exists; kill switch `cause-proof`.
- **`no_repeat_tail.py`** — a question already on the table is not asked
  again while no human has spoken; the gate prescribes the one-line
  "N question(s) still open" tail instead. One question once appeared in
  about 200 messages in 14 hours of owner silence. Shares the ask gate's
  opt-in; kill switch `no-repeat`.
- **The owner-asks ledger** — `state/owner-asks.md` (template laid down by
  `/loopkit:init`) holds one row per owner ask; `check-owner-asks.py` flags
  any OPEN ask without a testable `wake_when`, and `loop-next.sh` runs it at
  the top of every tick, so a parked ask is re-read instead of lost (one sat
  five days as a row nothing re-read).

### Added

- **The ask gate: `require_ask_context.py`.** A downstream 7-day
  retrospective counted 91 coordinator mistakes; the largest families were
  questions to the owner that should never have been questions — already
  ruled, already done, answerable by one read call, or sent with bare ticket
  numbers and no context. Every guard watched tool calls; none watched the
  message. This hook watches the message: on Stop (the final text) and on
  chat-post MCP tools. When the text asks the owner to decide, it must say
  what the thing is, why now, what yes and no will do, carry a
  `Precedent searched:` line (backed by a real recall call when
  `.loopkit/memory.json` is configured), carry `Checked myself:` when the ask
  is a lookup, and have read any PR it names this turn. Passive until
  `.loopkit/ask-rules.txt` exists (laid down by `/loopkit:init`); each check
  has its own kill-switch name in `block-disabled.txt`, `ask-gate` kills all;
  a Stop block stands aside after two consecutive refusals. Cases in
  `test_require_ask_context.py`.

### Fixed (tests only — #66, after #62; nothing under `plugins/loopkit/` changes)

- **`tests/selftest.sh` is green again after #62.** #62 made the stop gate
  gate the session's tree (the Stop payload's `cwd`, else the hook's own cwd)
  and SKIP, exit 0, when `CLAUDE_PROJECT_DIR` names a different repo. The
  suite's nested stop-gate cases set `CLAUDE_PROJECT_DIR` to a scratch repo but
  ran the gate from the suite's launch directory, so the gate rightly skipped:
  9 failures on `77203a7`, and two "expects pass" cases that passed only
  because a SKIP also exits 0. Every nested call now runs from the scratch
  repo, as Claude Code runs a Stop hook from the session's cwd. The gate and
  its pin `tests/pins/stop-gate-worktree-root.sh` are unchanged in behaviour.
- **The green stop-gate case no longer depends on the host's npx.** Once
  those cases gated for real, "stop gate passes with green commands" failed
  on a Linux host: the scratch repo has a baseline, so the gate runs
  `LOOP_TEST_JSON_CMD`, whose default `npx vitest` could not start on that
  host's node ("no JSON report produced"). The same broken vitest also made
  "fails on red lint" fail for the wrong reason. Both cases now use a script
  that writes an empty green report, the fixture the override section already
  uses.
- **A downstream project name is gone from that pin's comment.** The suite's
  project-token guard caught it; the case is described generically.

### Note (#66)

- #62 changed `plugins/loopkit/hooks/stop_gate.sh` without a version bump, so
  its gate change reaches consumers only with the next bump (0.2.5).

## 0.2.5 — 2026-10-07

Merge and approve are refused through MCP tools too — what that covers, and
what it does not, is stated below rather than rounded up.

### Fixed

- **`block_dangerous.py` now runs on MCP tools that execute shell commands.**
  It was wired to the `Bash` matcher only, so `gh pr merge 1` typed through a
  terminal-style MCP tool (`run_in_terminal {command}`, `start_process
  {command}`, `interact_with_process {input}`, `execute_command`) met no hook
  (independent review FAIL of this PR's first head). The matcher is now
  `Bash|mcp__.*`, and `commands_from_payload` decides what the call would run:
  a SHELL-CAPABLE tool — a pinned name (`SHELL_TOOL_NAMES`: run_in_terminal,
  start_process, interact_with_process, execute_command, ...), a shell-only
  word (terminal, shell, bash, ssh, tmux), or a run-verb with a command-object
  (execute_command, run_script, spawn_process) — has every string in its input
  checked; `execute` alone does not count, so a workflow runner's
  `execute_workflow` chat input is not read as shell lines. Any other MCP tool
  has the strings under command-like keys checked (`COMMAND_KEY_TOKENS`:
  command, cmd, script, shell, commandLine, argv, ...) down to depth 64; an
  argv list is checked joined, a list of commands one by one. Each line goes
  through the same secret, pattern and push checks a Bash command does — one
  code path, no second copy of the rules. Prose in a non-shell tool (`body`,
  `title`, `query`) is not read as a command. The reader stops at depth 64 and
  5000 strings; for a shell-capable tool, hitting either limit or sending a
  payload that will not parse is refused as `mcp-input-unreadable`. Pinned in
  `hooks/test_block_dangerous_mcp.py`, which also reads `hooks.json` the way
  Claude Code does and drives real PreToolUse payloads on stdin through every
  guard it wires.
- **New hook `hooks/block_mcp_merge_approve.py` (PreToolUse, matcher
  `mcp__.*`) judges an MCP tool's own name and parameters as a shape rule,
  not a list of known names.** Its first version enumerated
  `merge_pull_request`, `approve_merge_request` and friends and allowed
  everything else, so `merge_pull_request_by_number`, a bare `merge`, an
  ADO-style `status: completed`, `autoComplete: true`, `vote: 10` and an
  APPROVE inside a list all ran (same review). Now, with `pull_request` /
  `merge_request` read as one noun: on the code-review surface (a pull / pr /
  review / merge_request word in the short or server name, a code-host server
  such as git, github or gitlab, or input keys that reference a pull request)
  a name carrying a merge or approve word — and anywhere, an auto-merge /
  auto-complete word — is refused (`mcp-merge`, `mcp-approve`,
  `mcp-auto-merge`) unless the whole short name is on the pinned `SAFE_NAMES`
  list (`disable_auto_merge`, `disable_pull_request_auto_merge`,
  `cancel_auto_merge`, `get_auto_merge_status`, and `set_auto_merge` only when
  every toggle says OFF). No negate or read word elsewhere in a name exempts
  it: a second review found `merge_pull_request_and_delete_branch` and
  `check_and_merge_pull_request` passing. Outside that surface a merge or
  approve word runs (`merge_cells`, `approve_expense`). After the names, a
  plain read (one read verb, no `and`) is allowed whatever its parameters say;
  otherwise, on the PR/review surface, parameters are read down to depth 64
  and 20000 values, lists included — a verdict of APPROVE, a vote above 0,
  `approved: true`, a status of completed/merged, a `merge*` value, an
  auto-merge/auto-complete/merge_when_* value that is not OFF — and past
  either limit the call is refused as `mcp-unreadable-input`, as is a payload
  that will not parse when its name, found by plain string search, is on that
  surface. A PR tool whose name has no verb known to be safe (land_, squash_,
  rebase_, submit_ without review) is refused as `mcp-pr-unknown-action`.
  Reading, searching, commenting, creating, updating, closing, reviewer
  requests, COMMENT / REQUEST_CHANGES reviews, `update_pull_request_branch`
  and switching auto-merge OFF stay allowed. Any other parse error is an
  allow; a crash after the call parsed falls back to a wider substring test
  that blocks rather than lets a merge or approve run. Each rule switches off
  by name in `.loopkit/block-disabled.txt`. Pinned in
  `hooks/test_block_mcp_merge_approve.py`, `SAFE_NAMES` included.
- **Each pin is shown to catch.** `hooks/test_mcp_guard_mutants.py` copies
  the hooks, takes one piece out at a time (the `Bash|mcp__.*` matcher, the
  shell-name rule, the command keys, argv joining, the merge word, list
  walking, vote, status, auto keys, the unknown-action rule, the safe-name
  allowlist, both readers' limits and unparseable-payload refusals, and — for
  the allow half — the read exemption, the OFF toggle, the code-review
  context and the tightened shell-tool rule) and requires the pin to fail on
  every mutant and pass on the control. All three run in
  `tests/selftest.sh`.

### Added (#58, which landed without a version bump)

- **A new inbox section says what was searched before a human was asked.**
  Every NEW open `## ` section of `inbox/needs-human.md` carries
  `Precedent searched: <queries run> → <result>`. The `decision` route used to
  ask for the whole context and the cost of both options and never asked
  whether anybody had looked, so a question whose answer was already a ruling
  encoded in code went to the human anyway.
  `scripts/check-inbox-precedent.py` reads the FILE, not the command that wrote
  it, and runs where every write path converges: `loop-commit.sh` refuses the
  commit before staging (exit 65; not a git hook, so `--no-verify` does not
  skip it), and `stop_gate.sh` refuses the stop — before its no-code
  short-circuit, and against its own merge base, so a section that arrived by
  a bare `git commit` is still judged.
  The shape is exact: the label `Precedent searched:` at the start of one
  plain line, the arrow `→` (U+2192; `->`, `-->`, `=>` are refused by name),
  and at least one letter or digit, in any script, on each side (a no-break
  or zero-width space, or `!!!`, is not text). A line inside a fenced or indented code block or an HTML
  comment does not count, and neither does a label with its result on the next
  line. `→ no ruling found` is a real result; an empty side, the template's
  placeholders, or `none → none` is refused.
  A section is old by IDENTITY: heading and body unchanged from the base. An
  old section left as it was is never judged, and neither is a closed heading
  (`RESOLVED <date> — …`), so no existing inbox needs rewriting. An edited old
  section, or a new question under an old heading, is judged.
  `loop-commit.sh` asks the stop gate for its base (`stop_gate.sh
  --print-base`), so the two always give the same answer for the inbox.
  The check runs on a merge commit too, ahead of the merge path that 0.2.4
  added, and leaves that path as it was. It judges what the merge commit
  publishes: a named inbox is the working file, an unnamed one is the merged
  blob (`git merge-tree --write-tree HEAD MERGE_HEAD`), the same two sources
  `loop-commit-merge.sh` commits from. While a merge is in progress the
  gate's base folds `MERGE_HEAD` in (`git merge-base <trunk> HEAD MERGE_HEAD`,
  the base the gate will use once the merge commit exists), so merging the
  trunk into a branch does not re-judge the trunk's own inbox sections.
  **Upgrade note:** an open branch that added a section without the line,
  before this rule existed, is new against the trunk. Once you upgrade, the
  stop gate blocks that branch, and `loop-commit.sh` refuses any commit that
  names the inbox, until the line is added. Commits that do not name the
  inbox still go through — except a merge commit, which publishes whatever
  the merge brought in and so is judged whether or not the inbox was named
  (unnamed, it is judged as merged; a fix in the working file alone is not
  committed, so name the inbox to commit it).
  Editing an old open section also needs the line,
  or a RESOLVED stamp.
  **Known limit:** a question appended under a section already stamped
  RESOLVED is not judged; a check cannot tell a ruling from a new question.
  Put a new question in a new section.
- `skills/loop-assess` — the `decision` route now searches first (memory
  adapter, code, `docs/adr/` and `specs/`) and records the line; a hit reroutes
  the finding to `knowledge` and nobody is asked.
- `templates/needs-human.md` lists the line as the fifth thing a section
  carries; `templates/brief.md` gains an "Owner questions" section. The brief
  half is a rule an agent keeps — nothing reads a brief, so nothing enforces it.
- `tests/pins/inbox-precedent-gate.py` and `inbox-precedent-prove-red.sh` —
  82 cases, and sixteen mutations that each have to turn their own tag red.
- `tests/pins/inbox-precedent-on-merge.sh` — the check on a merge commit:
  merging the trunk completes, a new bare section written mid-merge or brought
  in from a non-trunk branch is refused, a fix made only in the working file
  of an unnamed inbox does not let the merged bare section through, a
  working-only bare section the merge does not commit is not refused, and
  three mutants (the check after the merge path; a gate base blind to
  `MERGE_HEAD`; the merge judging the working file) each have to turn it red.
- `tests/pins/inbox-precedent-prove-red.sh` exits 1, naming the mutation,
  when any mutation does not apply or is not caught.

### What is enforced, and what is not

- Enforced by hook, for every agent: `gh pr merge`, `gh pr review --approve`
  and `gh api .../pulls/N/merge` on Bash **and** on any MCP tool whose input
  carries them as a command line as described above; MCP tools whose name or
  parameters are merge-, auto-merge- or approve-shaped as described above.
- Limits, stated: the command reader stops at depth 64 and 5000 strings, the
  parameter reader at depth 64 and 20000 values. Past a limit, a shell-capable
  tool or a PR/review-surface tool is refused; any other MCP tool is allowed,
  because nothing it carries is read as a command or a verdict.
- **Not** enforced: an MCP tool whose name and keys carry no merge, approve,
  auto-merge, shell or PR word at all (a `ship_it {number}`); a command line
  hidden in a non-command key of a non-shell tool (a `body` that some server
  happens to execute); keystrokes typed into a terminal window by a
  screen-driving tool (its `text` is not read as a command); a direct push to
  a protected branch through a file-writing tool. Branch protection on the
  forge is the floor for those.
- **Not** enforced, also: a merge or approve word on a server this hook does
  not know as a code host and with no pull-request key in its input; a
  command line under a command-like key deeper than 64 levels, or past the
  first 5000 such strings, in a tool that is not shell-capable.
- Fails closed by design: a dangerous pattern in ANY string of a
  shell-capable tool (its `title`, say) is refused; so is a READ whose name
  carries a merge or approve word on the code-review surface
  (`get_merge_request_approvals`) unless its exact name is added to
  `SAFE_NAMES` and its pin; the fix for a false
  refusal is a named line in `.loopkit/block-disabled.txt`.
- Not verified here: live firing inside a Claude Code session (the payload
  shape and the matcher reading come from the documented hook contract, and
  the pins assume the stricter full-match reading of a matcher), and the real
  tool names of GitLab, Bitbucket, Gitea, Gerrit or Azure DevOps MCP servers.
- `constitution.md` and its template still name only `block_dangerous.py`;
  that file is ratified governance and is left for a human to amend.

## 0.2.4 — 2026-10-04

A merge that stopped on a conflict can be finished.

### Fixed

- **`scripts/loop-commit.sh` finishes a merge.** It always ran
  `git commit -- <paths>`, and git refuses that form while a merge is in
  progress: `fatal: cannot do a partial commit during a merge.` A bare
  `git commit` is refused by `require_commit_lock.py`. Between the two, a merge
  that stopped on a conflict had no allowed way to complete, and a branch with a
  one-file conflict stayed stuck. Now, when `MERGE_HEAD` exists, the same call —
  `loop-commit.sh -m "…" -- <every path you resolved>` — stages those paths and
  commits the merge, still inside the driver lock.
- **It does so without committing the shared index.** A merge commit publishes
  a whole tree, which is what the pathspec form was written to prevent: a file
  another process staged would ride along. Checking the shared index and then
  committing it is not enough — for a whole-index commit git drops
  `index.lock` before the pre-commit hook and reads the index again after it,
  so a lockless `git add` during the hook lands in the commit (found in review
  of the first version of this fix). So `scripts/loop-commit-merge.sh` builds
  the commit in a PRIVATE index: what the merge alone produces
  (`git merge-tree --write-tree HEAD MERGE_HEAD`, computed from the two commits)
  plus the named paths from the working tree, then runs a real
  `GIT_INDEX_FILE=<private> git commit` — so the parents, the project's commit
  hooks and signing are all git's own. Afterwards only the named paths are
  brought up to date in the shared index; a foreign staged change stays staged.
- **A signal cannot make it commit the wrong tree.** git reads the private
  index again after the pre-commit hook, and the second version of this fix
  deleted it from an EXIT trap: a SIGTERM to the helper alone (an operator's
  `pkill -f loop-commit` is enough) produced a merge commit with an EMPTY tree
  (found in review). Now `git commit` runs as a child the helper waits on; INT,
  HUP or TERM is passed on to it, and the private index is removed only after
  it has exited. The outcome is read from the repository: either the merge
  commit landed — its tree is then checked against the tree that was built
  (exit 5 if a path appeared or vanished) and the named paths are brought up to
  date before the helper stops — or nothing was committed and the merge and the
  shared index are as they were. The signal is honoured, never ignored.
- Paths are read from git NUL-separated, so a conflicted file with a non-ASCII
  name (which git C-quotes otherwise) can be finished.
- **Refused, exit 3, nothing committed, merge still in progress:** a conflicted
  path that was not named; a named conflicted file still holding conflict
  markers; a directory or `.` named on a merge (files only — a directory would
  exempt everything under it); a path that names nothing; a shared-index change
  outside the named paths (foreign, or from a merge option merge-tree did not
  replay); an octopus merge; and a git older than 2.38 (no
  `merge-tree --write-tree`, so no proof, so no commit). A merge run with
  `-X ours`/`-X theirs` completes once the files the option resolved are named;
  the refusal lists them.
- **A cherry-pick in progress is refused with a reason** (exit 3) instead of
  git's `cannot do a partial commit during a cherry-pick`. The wrapper does not
  finish one: no equivalent proof is defined for it yet.

### Unchanged, and now pinned

- With no merge in progress the wrapper behaves as before: only the named paths
  are published and a foreign staged file stays staged. The same holds during a
  revert and at a rebase stop, where git accepts the pathspec form.
- `tests/pins/loop-commit-finishes-a-merge.sh`, wired into `tests/selftest.sh`,
  holds one check per risk, including a foreign `git add` fired from inside a
  slow pre-commit hook, and proves it can fail: a helper that commits the shared
  index is caught by both the foreign-file and the mid-commit checks.

## 0.2.3 — 2026-10-03

The guard rail that was only a sentence.

This version exists because #50, #51 and #52 merged while both manifests still
said 0.2.2. Claude Code caches an installed plugin per version string, so an
unbumped manifest reaches nobody: every consumer kept the 0.2.2 copy. Merged in
this version:

- #50 — `git-add-force` is case-sensitive, so `-F` no longer reads as `-f`.
- #51 — prose in a heredoc body is not a commit for `require_commit_lock`.
- #52 — push rules read the shell, not a regex (`loopkit_core/push_guard.py`).
- #56 — `require_recall` ignores comments, by the file's own comment syntax
  (below), and the version bump itself.

Everything else in this section had also merged after the 0.2.2 tag and was
never released until now.

### Added

- **A secret guard on Bash, not only on `.mcp.json`.** `hooks/block_dangerous.py`
  now refuses a command whose TEXT carries a secret-looking literal. 0.2.2 taught
  `check-tools.py` the GitHub token family, and that was right as far as it went,
  but `check-tools.py` reads `.mcp.json` files and nothing else — while the token
  that was actually burned on 2026-09-07 never touched one. It was passed inline
  on an SSH command line, into the remote host's process table where any user can
  read it with `ps`, and into a transcript. With 0.2.2 merged that command still
  ran unblocked. It is refused now.
  The refusal reports the SHAPE (`github`, `doppler`) and never the value, and it
  says what to do instead — stdin, `--env-file`, a credential helper — because a
  guard that only says no gets worked around and the workaround is usually worse.
  Switchable off by naming `secret-on-command-line` in
  `.loopkit/block-disabled.txt`, like any other pattern.
- **`loopkit_core/secrets.py`** — the token-shape table, written once and
  imported by both scanners. Two copies of one regex are two regexes by the end
  of the month; `tests/pins/secret-shapes.py` asserts the two callers hold the
  same regex OBJECT, not merely the same behaviour.
- **Fourteen shapes** the table did not know: Doppler (`dp.pt.`) and Render
  (`rnd_`) — this repo's own toolchain, so not hypothetical — plus GitLab,
  Google, npm, HuggingFace, legacy OpenAI, Stripe restricted, Slack app-level and
  session, SendGrid, Twilio, an AWS secret access key, and a PEM `BEGIN … PRIVATE
  KEY` block.
- **A real driver lock.** `scripts/driver_lock.py` holds an `flock` on
  `<worktree>/.loopkit/driver.lock` — the worktree, because the thing actually
  shared is the git INDEX, one file per worktree and process-global within it.
  The kernel releases it when the holder exits, including on a `SIGKILL`, so
  there is no stale lock to reap. `driver_lock.py run -- <cmd>` puts any command
  under it; `driver_lock.py status` says who holds it.
- **`scripts/loop-commit.sh`** — the one way a loop process commits. It stages
  and commits the paths you name inside ONE critical section, and uses the
  `git commit -- <paths>` pathspec form as a second line of defence. There is
  deliberately no "commit everything" spelling.
- **`hooks/require_commit_lock.py`** (PreToolUse, Bash) refuses a bare
  `git commit` in a LoopKit project, naming the wrapper. Passive where there is
  no `.loopkit/`; openable with `LOOPKIT_COMMIT_UNLOCKED=1` (inline or in the
  environment) or by naming `commit-without-lock` in
  `.loopkit/block-disabled.txt`. "LoopKit project" means `.loopkit/` PLUS
  something init lays down (`state/triage.md` or `.loopkit/scopes.json`) — a
  bare `.loopkit/` is created by passive hooks in repos that never ran init,
  and the first cut of this gate was ready to refuse every commit in one.
- `scripts/test_driver_lock.py` and `hooks/test_require_commit_lock.py`, wired
  into `tests/selftest.sh`. The first carries a CONTROL that reproduces the
  original index sweep before measuring the fixed case, plus mutual exclusion
  under six concurrent holders, release after a `SIGKILL`, re-entrancy, and the
  `EX_TEMPFAIL` timeout. The selftest also asserts ten concurrent
  `triage_state.py upsert` calls keep all ten rows.

### Fixed

- **A comment that names an invariant no longer blocks.** `require_recall.py`
  matched its content rule against the whole body, so `# rows are keyed by the
  primary key of users` in a `.py` file, or a `//` line in a `.ts` file, was
  refused while changing no schema. The body is now read with the comment
  syntax of the file's language, picked from its extension (`comment_style`),
  and comment text is dropped before matching. Strings are always kept (real
  DDL lives in strings), `/*` opens a block only where it starts a word (in
  shell and YAML it is a glob), an unclosed block gives its text back, and a
  file type not in the table is not stripped at all. Each `edits[]` fragment is
  read on its own. Ported from a downstream fix that passed two rounds of
  independent review, with that review's three follow-ups:
  `dockerfile` matches only `dockerfile`, `dockerfile.<x>` with no code
  extension, or `<x>.dockerfile` (a prefix match read `dockerfile-render.ts`
  with `#` comments); `.fizz` uses Python comments; and YAML and JSX are each
  read twice — once as before, once opening a quote only where a YAML scalar
  or shell word can start (so `it's` is not a quote) or a backtick only where
  a JS expression can start (so a backtick in JSX text is not a template) —
  and the gate blocks if either reading shows an invariant. The second reading
  can only add blocks. Pinned in `hooks/test_require_recall.py` (126 cases,
  including the reviewer's round-2 attack corpus); the four accepted holes —
  an Edit fragment that starts inside a string — are reported, not asserted.
- **Prose in a heredoc is not a commit.** `require_commit_lock.py` refused a
  `gh issue create` whose body, written with `cat > f <<'EOF'`, said
  "`git add x && git commit -F m` passes there": the `&&` inside the prose read
  as a command position. A heredoc body is now blanked before matching only
  when a data sink opens it (`cat`, `tee`, `gh`, `paste`) and nothing after
  the operator is piped. Every other body stays visible — `bash`, `sudo bash`,
  `env sh`, `docker exec -i c sh`, `cat <<EOF | sh` — and a `<<` inside quotes,
  in a comment, escaped, or in `$(( ))` opens no heredoc at all. The first
  version used a blocklist and read any `<<WORD` as a heredoc; independent
  review found twelve commit shapes it let through that main blocked. Cases
  pinned in `test_require_commit_lock.py`.
- **The refusal message printed the command back.** `block_dangerous.py` ended
  every block with `dangerous command pattern detected: <the whole command>`. The
  commerce profile's `no-live-keys` pattern fires on `sk_live_` literals, so
  catching one echoed it straight into the transcript — the guard moved the
  secret rather than stopping it. The secret branch runs first and prints no
  command at all; the pattern branch now redacts, as a backstop for a shape the
  table does not know yet. A pattern that also matched is still named, so a
  project's named ruling does not silently stop appearing.
- **The leading `\b` made a glued token invisible.** `\b` between two word
  characters does not exist, so `my_gho_<body>` matched nothing. A token glued to
  a preceding word character is a leak, not a false positive; the anchor is gone.
- **Force push and remote delete are read the way the shell reads them.**
  `git-force-push` and `git-push-delete` were regexes with `[^\n]*`, so a plain
  push chained into `gh pr create` whose title said "-F ... -f" was refused.
  Stopping the regex at `;`, `&`, `|` was tried first and failed independent
  review: it let nine real force pushes and deletes through (a quoted `"-f"`,
  a `;` inside a quoted ref, `2>&1 -f`, `$(a; b) -f`, …), because a regex
  cannot read shell quoting. New `loopkit_core/push_guard.py`, ported from the
  copy a downstream project landed after three rounds of independent review: it splits
  the command at REAL separators only (quotes, `$( )`, backticks, heredocs,
  redirects honoured), tokenises each piece with `shlex`, and reads every
  `git … push` argv. It also catches what the regexes never did: `-uf`, `+main`,
  `-d`, `git -C dir push -f`, `--mirror`, `--prune`, abbreviated `--forc`/`--del`,
  `bash -c`/`eval`/heredocs that run a push. It FAILS CLOSED — unreadable
  quoting, a `$F` before the remote, or a crash on a command that mentions git
  and push is blocked. Rule names unchanged; each is still switchable off in
  `.loopkit/block-disabled.txt` on its own, and a short-flag cluster is read
  whole, so with `git-force-push` off, `-fd` / `-ufd` / `-df` still trip
  `git-push-delete` (review found them deleting a branch when the cluster was
  read only to its first letter). Pinned in `test_block_dangerous.py`.
- **Encodings that occur in ordinary config are now decoded before scanning**:
  base64, percent-encoding, `\uXXXX` inside a JSON string, and a shell line
  continuation (which is not an evasion — it is what the shell will actually
  run). Reversed text is deliberately NOT decoded, and the module says so: it is
  not a shape anybody produces by accident, and it would widen the
  false-positive surface for no real case.
- **`-F` no longer reads as `-f`.** Every pattern is matched case-insensitively,
  so `git-add-force` also caught an uppercase `-F` in a `git add` segment, and
  commit-message-from-file commands were refused. Agents dodged it with
  `--file=`. The flag part of the rule is now a case-sensitive `(?-i:...)`
  group: lowercase `-f` (also inside `-vf`, `-Af`) or `--force` only.
  `git-add-all` is unchanged. Control cases pinned in `test_block_dangerous.py`.

### Changed

- `triage_state.py` takes the driver lock around `upsert`, `update` and
  `ensure-schema` — every one of them was parse-then-write with nothing
  serialising it. `list` stays lock-free: a status question must never block on
  a driver mid-commit.
- `loopkit-init.sh` adds `.loopkit/driver.lock` to `.gitignore` (once, then it
  respects the project's decision, like every other ignore line it writes).
- COMMANDS.md, the `CLAUDE.md` standing rules, TOOLS.md, the `loop-tick` skill
  and the implementer/reviewer agents now point at the mechanism. The old row
  read "never run two loop drivers concurrently against `state/triage.md`; the
  state file is the lock", which named the wrong resource and enforced nothing.

### Why

On 2026-09-07, in a downstream project, a reviewer staged exactly one file by
name and a concurrent driver ran `git add … && git commit` in the same
worktree. The driver's commit published the reviewer's file under its own
message; the reviewer's own commit reported "nothing added to commit". Nothing
was lost and the provenance is wrong — a review verdict sits inside a commit
about something else. "Name the files" could not have prevented it: the race is
between an agent's own add and its own commit, and no prose rule can hold a
lock.

## 0.2.2 — 2026-09-07

The governance guard, fixed three times in one day. Each defect was found by the
one before it, and the third is the one worth reading.

### Fixed

- **The guard blocked reads.** Shell coverage arrived in 0.2.1 and collected
  every token after `sed`, `perl` and `awk` regardless of an in-place flag, and
  every token after `git` regardless of the subcommand. Reading a protected file
  with `sed -n`, `git diff` or `git show` was refused. That is worse than missing
  a write: a guard that blocks reading teaches everyone to keep the override
  exported, after which it guards nothing. Filters now count only with `-i` or
  `--in-place`; git only for the subcommands that touch the working tree.
- **The escape hatch could not be reached from a shell command.** A hook runs as
  its own process, so an inline `GOVERNANCE_EDIT_OK=1 cmd` prefix lives in the
  command string and never reaches the environment the hook reads. The
  documented door did not open for any shell write. The prefix is now parsed
  from the command itself; the environment variable still works.
- **The pin for that second fix could not fail.** Its probe used a path that
  normalises to a directory and never matches a protected pattern, so both door
  tests reported success whatever the hook did. Fixed with the real path plus a
  control asserting the write IS refused when neither door is open.
  `tests/pins/governance-prove-red.sh` now breaks each half in turn and requires
  the pin to report it; the suite asserts three of three.

### Notes

The case lists live in files rather than inline in the suite, because a shell
command containing the literal write shapes trips the guard under test. Two of
the three defects were found by the guard refusing its own author a read, and
independently by a reviewer.

## 0.2.1 — 2026-09-07

A guard that was never guarding, found by review rather than by the suite.

### Fixed

- **`protect_governance` covered the edit tools and left the shell open.** The
  hook matched the four editing tools while `cat > specs/foo.md`, `tee`,
  `sed -i`, `cp`, `mv` and `rm` walked straight past it. Its sibling
  `protect_tests` has carried shell coverage from the start, three lines away in
  the same file. This is not hypothetical: the runtime specification that landed
  in 0.2.0 was written through this gap. Bash is now matched, and every path a
  writing command might touch is collected — redirect targets and every non-flag
  token after the tools that write. Deliberately over-broad; a false block costs
  one visible override, a miss is a silent write to ratified text. Reads pass
  through. Pinned: eight write shapes blocked, five benign commands allowed, the
  ratified override still open, and the matcher itself asserted from the wiring.
  The first attempt scanned only the token after the tool and missed
  `sed -i "" s/a/b/ specs/x.md`; that miss is in the pin set.
- **The suite called a `section()` helper it never defined.** Three interpreter
  errors printed on every run, on both platforms, since the day before. The
  checks themselves ran and counted, so no verdict was ever wrong, but a helper
  that had never been exercised anywhere shipped in 0.2.0. A run on Linux is
  what made it visible.

### Changed

- The board carries the findings from the first external review of the runtime
  specification, and two of that specification's four escalations were withdrawn
  because the repository already answers them.

## 0.2.0 — 2026-09-07

Consolidation release. Everything from the alpha line reaches `main` in one
piece, plus the knowledge layer's fixes and the first two 0.3 items.

### The audit that produced this release

Six pull requests reported as merged, but four of them merged into an
intermediate branch of the stack rather than into `main`. `main` sat at
`0.2.0-alpha.2` while the knowledge layer, the commerce profile, the fan-out
runner, the judge and the Bash offload existed only on branches. A merged pull
request is not a landed change; only `git merge-base --is-ancestor` says so.
This release is the union, gated as a whole.

### Added

- **Memory adapters** — a registry over a code graph, a memory palace and plain
  files, each degrading to a named fallback with the exact command to fix it.
  One CLI, concise output by default.
- **The knowledge layer** — typed concepts with a mailbox, a rulings extractor
  over the inbox and the decision records, a coverage compiler that asks which
  invariant is actually enforced by something, a ticks ledger and its metrics.
- **Commerce profile** — block patterns, protected paths, recall triggers, an
  EARS constitution and an end-state snapshot check.
- **Fan-out** — briefs to parallel runs in their own worktrees.
- **`judge.py`** — the pairwise, position-swapped judge as a script: two calls
  per criterion with the positions swapped, disagreement is a tie at half
  confidence, and the judge may never be the generator.
- **`offload_rewrite`** — a noisy Bash command is rewritten before it runs so
  its output lands in a file and only a cap reaches the window.
- **The plugin runs its own loop** — a queue, an inbox, the contracts, a
  tracked gate config, and Linux continuous integration.
- **`ROADMAP.md`**, `docs/loop-ladder.md`, `docs/ADOPTION.md`, and the runtime
  plan under `docs/research/`.
- **`tools/release.sh`** — a version, a tag, a release, notes from this file.

### Fixed

- The leak grep skipped directories only, so in a worktree the `.git` pointer
  file failed every run.
- An unquoted multi-word value in a sourced gate config ran its second word as
  a command.
- A default containing a brace closed its own parameter expansion.
- The Bash offload dropped every input field except the command, because the
  hook returned a partial input object where the reference says the returned
  object replaces the whole one.
- A citation pin that could not fail, twice: the quoted text is now vendored
  with the source digest and diffed byte for byte against the header.

## Unreleased

- `hooks/offload_rewrite.py` — PreToolUse on Bash returns
  `hookSpecificOutput.updatedInput` (hooks reference, "Decision control") for
  a command matching a line of `.loopkit/offload-patterns.txt`: it runs as
  `bash <plugin>/scripts/run-capped.sh -- '<original>'`, full output to
  `.loopkit/scratch/`, head+tail in context, one `offload_rewrite` metrics
  event. Passive without the file (init lays down a comment-only one); never
  a permission decision; unchanged when already wrapped, on a heredoc, on a
  newline, and on any error. The commerce profile adds one pattern (payments
  CLI `… list`).
- `scripts/run-capped.sh` — one word after `--` is a shell string and runs
  under `bash -o pipefail -c`, so the hook's single-quoted form keeps the
  exit code (`'false | true'` → 1). Several words are still an argv.
- `scripts/judge.py` — the pairwise judge discipline as a script
  (`specs/pairwise-judge-verdicts.md`): `claude -p --output-format json`
  twice per criterion with positions swapped; the two runs disagreeing is
  `FINAL: TIE confidence 0.5`, agreeing is that verdict with the confidence
  clamped to [0.5, 1.0]; `--judge` equal to `--generator` exits 3 with no
  verdict. The prompt is built from judge.md's Rules section at run time —
  the script carries no rule text. One block per `--criterion` in judge.md's
  output shape, raw responses under `state/judge/<ts>-<pid>.json`, one
  `judge` event (final, confidence) in `state/ticks.jsonl`. Selftest pins
  it with a stub `claude`, as fan-out is pinned; `judge.md` and `/doctor`
  point at it.

## 0.2.0-alpha.4 — 2026-09-06 (batch d: profiles, fan-out, the override counter)

- `loopkit-init.sh --profile commerce` — templates and checks for a project
  built on Anthropic's commerce-agents blueprint, never a product: named block
  patterns (`no-live-keys`, `no-live-mode-flag`, `no-payout-refund-capture-from-shell`,
  `no-ledger-deletes`), protected `pricing/`/`catalog/`/`policies/`, recall
  triggers on checkout/refund/pricing code, EARS constraints appended to
  `constitution.md`, a snapshot-eval template, `check-snapshot.py` (end state,
  never path), and the `commerce-review` skill with its six-line checklist.
  Marker-guarded; a second run is a no-op.
- `scripts/fanout.sh` — one headless `claude -p` per brief, each in its own
  worktree, tools and turns scoped, one JSON result per brief, worktrees
  removed, nothing merged. `templates/brief.md` is the shape.
- The stop gate counts consecutive blocks per session: the seventh says the
  eighth will be overridden by Claude Code and records
  `gate_override_imminent`; a PASS resets. Stdin is read once, bounded.
- `docs/research/watchlist.md` — ads, ACP, AP2, GEO and the DeepSeek
  subagent packages: what is published (nothing, or ad-free), what is claimed,
  when to look again. Research only, by owner ruling.
- Deferred, stated plainly: a `claude -p` judge runner and PreToolUse
  `updatedInput` offload need live semantics not yet verified here.

## 0.2.0-alpha.3 — 2026-09-06 (batch c: OKF and the knowledge layer)

The thesis becomes testable: a project's rulings, traps and invariants as
typed, drift-checked concepts that a tick reads before acting and a check can
prove are enforced.

- `loopkit_memory/vendor/` — `okf_bundle.py` and `knowledge_actor.py`
  vendored verbatim (stdlib, deterministic mailbox actor, exit-code contract)
  with provenance headers; `loopkit_memory/okf.py` wraps them; a mutable
  queue is refused as a source at enqueue.
- `memory.py knowledge init|status|search|get|enqueue|drain|verify|reindex|scan-drift`;
  `recall` now spans notes AND concepts. `init` seeds ten loop-doctrine
  concepts citing the project's own constitution and contracts; three carry
  `enforced_by`.
- K1 `rulings-extract.py` — RESOLVED inbox sections, ADR decisions, ruled
  lines → one upsert each (dry run by default). K2 `ticks.py` +
  `loop-metrics.py` — stage, gate, transition events; verified-success,
  gate pass rate, re-asks, blocked rows, each with `n=`. K3
  `rulings-compile.py` — every Invariant/Gate names an artefact that exists;
  named extra block patterns (`#name`) carry `ruling:` in the BLOCKED line.
  K4 the tick doctrine injects the lane's Traps. K5 `knowledge` is a
  loop-assess layer.
- `protect_governance` guards the bundle once enabled (`KNOWLEDGE_EDIT_OK=1`).

## 0.2.0-alpha.2 — 2026-09-06 (batch b: memory adapters)

Memory as pluggable adapters instead of RAG, and the recall gate that makes
them matter.

- `loopkit_memory/` — a registry read from `.loopkit/memory.json` with three
  adapter kinds: graph (codebase-memory CLI, grep fallback), memory (mempalace
  CLI for recall/wake-up, note-then-mine for remember, files fallback),
  knowledge (OKF, arrives in alpha.3). Every adapter answers `available()`
  with a reason; every output begins `ADAPTER: <kind>=<name> [available|DEGRADED: …]`.
  In a git worktree the `.venv` and palace resolve from the main checkout.
- `scripts/memory.py` — `status | recall | remember | invalidate | wakeup |
  graph find/callers/callees/snippet/impact`, `--format concise` (30 lines,
  rest to `.loopkit/scratch/`) by default.
- `hooks/require_recall.py` — the recall gate, ported: a storage-invariant
  write (migration path, invariant SQL in code, a shell write into a
  migrations directory) is blocked until memory was consulted this session.
  Rules in `.loopkit/recall-triggers.txt`; what counts as recall comes from the
  registry, never a server name; audited outage escape for content-rule writes.
  Passive without `memory.json`.
- Session start prints the `MEMORY:` line; `protect_governance` guards the
  knowledge bundle when enabled; `init` lays down `memory.json` and
  `recall-triggers.txt`.
- `scripts/run-capped.sh` + `hooks/offload_nudge.py` — big tool output to a
  file with head/tail in context; a non-blocking nudge (and a metrics line)
  when a Bash result exceeds 8 KB.
- `skills/memory` — the protocol, with Gotchas.

## 0.2.0-alpha.1 — 2026-09-06 (batch a: the practice floor)

Anthropic's published practices as checks and hooks, plus the oversight
paper's one lesson. Sources in the README.

- `protect_tests.py` (PreToolUse): a test file's test count may not drop, a
  test path may not be `rm`/`mv`'d, and `state/features.json` may only have
  `passes` flipped — "It is unacceptable to remove or edit tests"
  (effective-harnesses-for-long-running-agents). Escape `TEST_EDIT_OK=1`.
- `progress.py` + `precompact.sh` (PreCompact) + SessionStart `resume|compact`:
  the deterministic half of session memory — Files Modified from git, an
  append-only `state/progress.md` written by the stop gate, a five-section
  pre-compaction snapshot under `.loopkit/session/`.
- `check-claude-md.py`, `check-skills.py`, `check-tools.py`,
  `check-duplicate-hooks.py`: the CLAUDE.md budget (standing instructions,
  one emphasised line, duplicates, derivable lines), skill frontmatter +
  Gotchas + run/read verbs, the MCP surface (no row no server, absolute
  paths, secret literals, count), and project hooks that duplicate plugin
  hooks. All wired into `/loopkit:doctor`.
- `count_approvals.py` (PermissionRequest, never decides) + a doctrine line
  past `LOOPKIT_APPROVAL_FATIGUE_N` (30) prompts: approval fatigue named,
  not ignored (Mitchell, Ghosh & Passi 2026).
- Reviewer and pr-review: judge from the diff and criteria BEFORE reading the
  implementer's summary; flag only gaps that affect correctness. The Stop
  agent prompt carries the same order.
- `references/judge.md`: pairwise twice with swapped positions, justification
  before score, judge ≠ generator. `templates/brief.md`: the four-part
  subagent brief.
- `## Gotchas` on every skill.

## 0.1.0 — 2026-09-06

First public cut, extracted from a production financial OS systems and stripped
of everything but core usage.

- Hooks: `block_dangerous` (destructive floor + merge/approve/stage-all refusal,
  per-project extras and disables), `protect_governance` (absolute-path guard on
  `constitution.md` and `specs/`), `require_contracts` (read FILES/TOOLS/COMMANDS
  before work; passive until `init`), `loop_doctrine` (tick discipline injected
  on `/loop`), `notify_needs_human` (webhook on inbox edits), `stop_gate`
  (precheck → regression diff → lint → typecheck → build, every command
  configurable, explicit-empty skips), `session_start`.
- Scripts: `loop-next.sh` + `loop_next_pick.py` (stage as a lookup, lanes,
  blocked rows, fan-out), `loop-scan.py` (two API calls, READY TO MERGE),
  `loop-watch.sh` (cheap PR poll, per-PR baseline), `triage_state.py`,
  `inbox_to_triage.py` (create-only bridge), `test-regressions.sh` (jest/vitest
  JSON or any runner via `--from-list`), `check-citations.py` (structural +
  pinned), `morning-triage.sh`, `loopkit-init.sh`.
- Skills: loop-tick, loop-scan, loop-assess (+ failure table, measurement,
  instruction audit), morning-triage, spec-writer, acceptance-review, pr-review,
  run-state-model (FizzBee / Quint / TLA+ behind one exit-code contract).
- Agents: planner, implementer, reviewer.
- Templates for `init`: constitution, the three contracts, mutation policy,
  triage queue, test baseline, inbox, CLAUDE.md rules block, `.loopkit/` config.
- `tests/selftest.sh`: every unit test plus an end-to-end pass in a scratch repo.
