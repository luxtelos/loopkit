#!/usr/bin/env python3
"""require_cause_proof.py — a cause named to the owner carries Proof: or Guess:.

The class this kills, from a downstream 7-day retrospective: about 30 of 91
logged coordinator mistakes were a guess said as a fact — a wrong cause, a
wrong number, a wrong date, stated with full confidence and taken back hours
later ("the cause is the pooler" -> it was not; "SSH is blocked" -> the
password manager was locked). The written rule ("prove it first") existed the
whole time as a memory note. A note reads nothing; this hook reads the
message.

On Stop it reads the final assistant text; in tool mode it reads an outgoing
chat-post (same Slack-shaped MCP tools as the ask gate). When the text names
a cause — "root cause", "the cause is/was", "caused by", "fails/failed/broke
because", "the reason is/was" — it must also carry a "Proof:" line (what was
run or read, and what it showed) or label the claim "Guess:". Either word
anywhere in the message satisfies the gate: the point is that the reader can
tell evidence from belief, not where the label sits.

Passive until <project>/.loopkit/cause-words.txt exists (laid down by
/loopkit:init; extra regexes one per line, lines starting with # ignored).
Kill switch: `cause-proof` in .loopkit/block-disabled.txt. A Stop block
stands aside after two consecutive refusals, like the ask gate.

Exit 2 blocks; everything else allows; a crash in this file is an ALLOW.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HOOK_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOK_DIR))
# One definition of "the final text", "a chat-post tool" and "sanitized
# text", shared with the ask gate on purpose: two parsers drift, and a
# message that one gate reads and the other misses is a hole, not a feature.
# If the sibling cannot import, the gate allows (crash = ALLOW), the same
# contract as every other exit from this file.
try:
    from require_ask_context import (  # noqa: E402
        SLACK_TOOL, TEXT_FIELDS, final_assistant_text, sanitize,
    )
except Exception:
    sys.exit(0)

GATE_NAME = "cause-proof"
RULES_FILE = "cause-words.txt"

DEFAULT_CAUSE_PATTERNS = [
    r"(?i)\broot[- ]cause\b",
    r"(?i)\bthe cause (is|was)\b",
    r"(?i)\bcaused (it|this|the outage|the failure)?\s*by\b|\bcaused by\b",
    r"(?i)\b(fails?|failed|breaks?|broke|broken|crashed|died|stopped|happened)\s+because\b",
    r"(?i)\bthe reason (is|was)\b",
]

# At a word start: "bulletproof:" is not a Proof: label (first review of the
# sibling gate taught the substring lesson; the second review of THIS hook
# reproduced it here).
LABEL_RE = re.compile(r"(?i)(?<![a-z0-9])(proof|guess)\s*:")


def _read_list(path: Path) -> list[str]:
    try:
        return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.strip().startswith("#")]
    except OSError:
        return []


def project_root() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    return Path(env) if env else Path.cwd()


def cause_hit(text: str, patterns: list[str]) -> str:
    """The first cause-claim snippet found, or '' when there is none."""
    for p in patterns:
        try:
            m = re.search(p, text)
        except re.error:
            continue
        if m:
            lo = max(0, m.start() - 40)
            return text[lo:m.end() + 60].replace("\n", " ").strip()
    return ""


def decide(text: str, patterns: list[str]) -> str:
    """'' = pass; otherwise the offending snippet.

    The claim is hunted in SANITIZED text (the ask gate's sanitize: code,
    block quotes and quoted spans dropped), so quoting someone's "the cause
    is X" is a mention, not a claim. The label is read in the RAW text, at
    a word start, so "bulletproof:" satisfies nothing."""
    if not text.strip():
        return ""
    if LABEL_RE.search(text):
        return ""
    return cause_hit(sanitize(text), patterns)


def _marker(payload: dict) -> Path:
    key = str(payload.get("session_id") or "")
    key = hashlib.sha256(key.encode()).hexdigest()[:16] if key else "nosession"
    d = Path(tempfile.gettempdir()) / f"loopkit-causeproof-{key}"
    d.mkdir(parents=True, exist_ok=True)
    return d / "consecutive-blocks"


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
    patterns = DEFAULT_CAUSE_PATTERNS + _read_list(rules_file)

    mode = sys.argv[1] if len(sys.argv) > 1 else "stop"
    if mode == "tool":
        tool = str(payload.get("tool_name") or "")
        if not SLACK_TOOL.search(tool):
            return 0
        ti = payload.get("tool_input") or {}
        if not isinstance(ti, dict):
            return 0
        snippet = decide("\n".join(str(ti.get(f) or "") for f in TEXT_FIELDS), patterns)
        if not snippet:
            return 0
        print(_message(snippet, where="this chat post"), file=sys.stderr)
        return 2

    marker = _marker(payload)
    snippet = decide(final_assistant_text(str(payload.get("transcript_path") or "")), patterns)
    if not snippet:
        try:
            marker.write_text("0")
        except OSError:
            pass
        return 0
    try:
        n = int(marker.read_text().strip() or "0")
    except (OSError, ValueError):
        n = 0
    if payload.get("stop_hook_active") and n >= 2:
        try:
            marker.write_text("0")  # re-arm: the NEXT bad claim gets its two shows
        except OSError:
            pass
        return 0
    try:
        marker.write_text(str(n + 1))
    except OSError:
        pass
    print(_message(snippet, where="the message ending this turn"), file=sys.stderr)
    return 2


def _message(snippet: str, where: str) -> str:
    return (
        f"BLOCKED — {where} states a cause with neither proof nor a guess label.\n\n"
        f"  the claim: ...{snippet}...\n\n"
        'Add ONE of:\n'
        '  Proof: <what you ran or read, and what it showed>\n'
        '  Guess: <why you believe it, and what would confirm it>\n\n'
        "A wrong cause stated as fact costs the owner a retraction later;\n"
        "a labelled guess costs nothing. Kill switch: cause-proof in\n"
        ".loopkit/block-disabled.txt."
    )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
