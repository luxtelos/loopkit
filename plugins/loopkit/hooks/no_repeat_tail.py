#!/usr/bin/env python3
"""no_repeat_tail.py — an open question is asked once, not every tick.

The number this answers to, from a downstream 7-day retrospective: one
"who merges the release PR?" question appeared in about 200 coordinator
messages in 14 hours while the owner was away, beside about 125 copies of a
deploy question and about 130 of a third. The owner answered all of them in
one line when he returned. Repetition does not get answers sooner; it buries
the one message that matters.

On Stop, every question line in the final text (a line ending in "?") is
normalised and remembered for this session, together with how many human
prompts the transcript held at that moment. A later Stop that repeats a
remembered question while the human count is UNCHANGED — nobody has spoken,
so nothing can have been answered — is blocked: drop the repeat and say
"N question(s) still open" instead. Once a human speaks, every remembered
question is considered answerable again and the gate re-arms fresh.

Shares the ask gate's opt-in (.loopkit/ask-rules.txt) because it polices the
same conversation surface. Kill switch: `no-repeat` in block-disabled.txt.
A Stop block stands aside after two consecutive refusals.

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
# One parser, not two; and if the sibling cannot import, allow (crash = ALLOW).
try:
    from require_ask_context import final_assistant_text, sanitize  # noqa: E402
except Exception:
    sys.exit(0)

GATE_NAME = "no-repeat"
OPT_IN = "ask-rules.txt"


def _read_list(path: Path) -> list[str]:
    try:
        return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.strip().startswith("#")]
    except OSError:
        return []


def project_root() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    return Path(env) if env else Path.cwd()


def question_lines(text: str) -> list[str]:
    """Open question lines, in SANITIZED text: a question quoted back, shown
    in code or cited as a block quote is a mention — it is neither asked nor
    remembered. (The second review found the mention was REMEMBERED, so the
    later genuine first ask read as a repeat.)"""
    return [ln.strip() for ln in sanitize(text).splitlines()
            if ln.strip().endswith("?")]


def normalise(line: str) -> str:
    """Case, punctuation and spacing do not make a question new — but DIGITS
    DO: "close #3674?" and "close #9999?" are different questions. (Decided
    after the second review reproduced the collision.)"""
    squashed = re.sub(r"[^a-z0-9 ]+", " ", line.lower())
    squashed = re.sub(r"\s+", " ", squashed).strip()
    return hashlib.sha256(squashed.encode()).hexdigest()[:16]


def human_prompts(transcript_path: str) -> int:
    """How many real human prompts the transcript holds (loop re-fires are isMeta)."""
    n = 0
    try:
        lines = Path(transcript_path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return 0
    for ln in lines:
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("type") != "user" or e.get("isMeta"):
            continue
        content = (e.get("message") or {}).get("content")
        if isinstance(content, str) and content.strip():
            n += 1
        elif isinstance(content, list) and any(
            isinstance(b, dict) and b.get("type") == "text" for b in content
        ):
            n += 1
    return n


def decide(text: str, seen: dict, humans: int) -> tuple[list[str], dict]:
    """(repeated question lines, the state to store on an allow)."""
    repeats: list[str] = []
    new_seen = dict(seen)
    for ln in question_lines(text):
        h = normalise(ln)
        prev = seen.get(h)
        if isinstance(prev, dict) and prev.get("humans") == humans:
            repeats.append(ln)
        else:
            new_seen[h] = {"humans": humans, "line": ln[:120]}
    return repeats, new_seen


def _state_dir(payload: dict) -> Path:
    key = str(payload.get("session_id") or "")
    key = hashlib.sha256(key.encode()).hexdigest()[:16] if key else "nosession"
    d = Path(tempfile.gettempdir()) / f"loopkit-norepeat-{key}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0
    root = project_root()
    if not (root / ".loopkit" / OPT_IN).exists():
        return 0
    if GATE_NAME in set(_read_list(root / ".loopkit" / "block-disabled.txt")):
        return 0

    transcript = str(payload.get("transcript_path") or "")
    text = final_assistant_text(transcript)
    if not text.strip():
        return 0
    d = _state_dir(payload)
    seen_file = d / "asked.json"
    try:
        seen = json.loads(seen_file.read_text())
        if not isinstance(seen, dict):
            seen = {}
    except (OSError, ValueError):
        seen = {}
    humans = human_prompts(transcript)
    repeats, new_seen = decide(text, seen, humans)

    blocks_file = d / "consecutive-blocks"
    if not repeats:
        try:
            seen_file.write_text(json.dumps(new_seen))
            blocks_file.write_text("0")
        except OSError:
            pass
        return 0
    try:
        n = int(blocks_file.read_text().strip() or "0")
    except (OSError, ValueError):
        n = 0
    if payload.get("stop_hook_active") and n >= 2:
        try:
            blocks_file.write_text("0")  # re-arm for the next repeat
        except OSError:
            pass
        return 0
    try:
        blocks_file.write_text(str(n + 1))
    except OSError:
        pass
    shown = "\n  ".join(repeats[:5])
    print(
        "BLOCKED — this message repeats a question that is already on the table,"
        " and no human has spoken since it was first asked.\n\n  " + shown + "\n\n"
        f"Drop the repeat. Say \"{len(repeats)} question(s) still open\" (one line)"
        " instead — a repeated ask does not get answered sooner, it buries the"
        " messages that carry news. Kill switch: no-repeat in"
        " .loopkit/block-disabled.txt.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
