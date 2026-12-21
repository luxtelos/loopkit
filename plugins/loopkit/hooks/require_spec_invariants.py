#!/usr/bin/env python3
"""require_spec_invariants.py — a NEW spec carries its invariant catalog.

The class this kills: a spec that lists features and never states the facts —
what must always be true, what must never happen. EARS lines verify behaviour
per trigger; nothing in that shape asks for the properties that hold across
every trigger, so "inventory never goes negative" and "never shipped before
paid" live in nobody's head until a reviewer meets the bug. The spec-writer
skill says to write the catalog; a skill reads nothing. This hook reads the
spec.

On PreToolUse (Write|Edit|MultiEdit) it looks at a write that would CREATE a
file matching `specs/*.md`. The content must carry either:

  ## Invariants                 a heading (any level), under which the catalog
                                table lives: ID | statement | kind |
                                enforced by | verified by
  Invariants: none — <why>      the explicit opt-out, reason required, visible
                                in the artifact forever

Amendments pass untouched: an Edit/MultiEdit to an existing spec, or a Write
over one, is the append-a-dated-section path and is judged by the reviewer,
not here. Only the moment of creation is gated, because that is the one moment
the whole catalog question is cheap to answer.

GOVERNANCE_EDIT_OK does NOT bypass this gate, on purpose: every legitimate
spec write sets it (protect_governance requires it), so honouring it here
would make this gate fire never. The doors are in the content (the opt-out
line) and in config (the kill switch), both visible.

Known limit, documented rather than hidden: Bash writes (`tee`, `cat >`) are
not inspected here. They already have to walk through protect_governance's
Bash matcher with a visible override to touch `specs/` at all; one door, one
guard.

Passive until <project>/.loopkit/spec-sections.txt exists (laid down by
/loopkit:init). Extra REQUIRED-content regexes go in that file one per line
(lines starting with # ignored); each must match a new spec's content, and
the block message quotes the one that did not.
Kill switch: `spec-invariants` in .loopkit/block-disabled.txt.

Exit 2 blocks; everything else allows; a crash in this file is an ALLOW.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import sys
from pathlib import Path

GATE_NAME = "spec-invariants"
RULES_FILE = "spec-sections.txt"

SPEC_PATH = re.compile(r"(?:^|/)specs/[^/]+\.md$")
EDIT_TOOLS = {"Write", "Edit", "MultiEdit"}

# A heading at any level whose first word is "Invariants" ("## Invariants",
# "### Invariants (catalog)"), or the opt-out line at a line start with a
# non-empty reason after the dash. (?<![a-z0-9]) is the word-start lesson from
# the cause-proof gate: "non-invariants" satisfies nothing.
HAS_CATALOG = re.compile(
    r"(?im)^#{1,6}\s*invariants\b"
    r"|^invariants:\s*none\s*(?:—|--?)\s*\S+"
)

BLOCK_MSG = """SPEC GATE: a new spec needs its invariant catalog ({path}).
Add a `## Invariants` section — a table of the facts the feature must keep:
  | ID | statement | kind | enforced by | verified by |
kinds: value, entity, aggregate, cross-aggregate, safety, liveness.
TBD is allowed in the last two columns at spec time; the reviewer grades them.
A `safety` or `liveness` row routes the design to loopkit:run-state-model.
If this spec genuinely has no invariants, say so where every future reader
sees it: a line `Invariants: none — <why>`.
(require_spec_invariants.py; kill switch: `spec-invariants` in
.loopkit/block-disabled.txt)"""


def _read_list(path: Path) -> list[str]:
    try:
        return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.strip().startswith("#")]
    except OSError:
        return []


def project_root() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    return Path(env) if env else Path.cwd()


def creates_new_spec(tool: str, ti: dict) -> str:
    """The path of a specs/*.md file this call would CREATE, else ''."""
    if tool not in EDIT_TOOLS:
        return ""
    path = str(ti.get("file_path") or "")
    # Normalize BEFORE matching: `specs/./evil.md` and `specs//evil.md` name
    # the same new spec and walked straight past the un-normalized regex —
    # found live in review of this very commit. normpath also collapses
    # `specs/../specs/x.md` to `specs/x.md` (still gated) and leaves
    # `specs/sub/deep.md` excluded (flat specs/ contract).
    if not SPEC_PATH.search(posixpath.normpath(path.replace(os.sep, "/"))):
        return ""
    try:
        if Path(path).exists():
            return ""  # amendment or overwrite — judged elsewhere
    except OSError:
        return ""
    # Edit/MultiEdit on a file that does not exist fails in the tool itself;
    # only Write can create. Gate Write alone, but AFTER the existence check,
    # so the reasoning above stays true if that tool behaviour ever changes.
    if tool != "Write":
        return ""
    return path


def missing_sections(content: str, extra_patterns: list[str]) -> list[str]:
    """Human-readable names of required shapes the content lacks."""
    out: list[str] = []
    if not HAS_CATALOG.search(content):
        out.append("## Invariants (or `Invariants: none — <why>`)")
    for p in extra_patterns:
        try:
            if not re.search(p, content):
                out.append(p)
        except re.error:
            continue  # a bad regex in config must not block every spec
    return out


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0
    root = project_root()
    rules_file = root / ".loopkit" / RULES_FILE
    if not rules_file.exists():
        return 0
    if GATE_NAME in set(_read_list(root / ".loopkit" / "block-disabled.txt")):
        return 0

    tool = str(payload.get("tool_name") or "")
    ti = payload.get("tool_input") or {}
    if not isinstance(ti, dict):
        return 0
    path = creates_new_spec(tool, ti)
    if not path:
        return 0

    content = str(ti.get("content") or "")
    missing = missing_sections(content, _read_list(rules_file))
    if not missing:
        return 0
    msg = BLOCK_MSG.format(path=path)
    if len(missing) > 1 or "Invariants" not in missing[0]:
        msg += "\nAlso required by .loopkit/spec-sections.txt and not found: " + \
               "; ".join(m for m in missing if "Invariants" not in m)
    print(msg, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
