#!/usr/bin/env python3
"""require_ask_context.py — a question to the owner must carry its context.

The case this is built on, from a downstream 7-day retrospective of a
production loop: of 91 logged coordinator mistakes, the largest families were
questions that should never have been questions. A ruling the owner had
already given was re-asked (twice, a month apart); a PR that only needed a
merge was listed as "awaiting your approval" from a stale cache; "did you
redeploy?" was asked when the deploy log had the answer ("can you not check
yourself?"); and bare ticket numbers went out with no words about what they
were ("which dev PRs - what do they do?"). Every one of those left through
the same open door: every guard watched tool calls, and none watched the
message that goes to the owner.

So this hook watches the message. On Stop it reads the final assistant text;
as a PreToolUse gate it reads an outgoing chat-post (Slack-shaped MCP tools).
When that text asks the owner something, four checks run, each with its own
kill-switch name in .loopkit/block-disabled.txt:

  ask-context    the ask says what the thing is, why it matters now, and what
                 yes and no will each do ("What it is:", "Why now:",
                 "If yes" / "if no").
  ask-precedent  the ask carries "Precedent searched: <queries> -> <result>",
                 and, when the project's memory registry is configured, a
                 recall-shaped tool call really ran this turn. The line
                 without the search is the lie this gate exists to stop.
  ask-lookup     an ask shaped like a lookup ("did you ...", "who merged ...",
                 "is it deployed ...") carries "Checked myself: <tool> ->
                 <result>" — the agent looked before asking.
  ask-fresh-pr   every PR number named in the ask was actually read this turn
                 (a `gh pr view/checks/status/list` call or result naming it).

Deliberately NOT here: no model, no judgement of whether the question is
worth asking. The hook proves the SIGNS exist. It cannot prove the agent
read what the search returned — printing the gate's demand next to the
refusal is the most a deterministic check can do.

Passive until <project>/.loopkit/ask-rules.txt exists (laid down by
/loopkit:init; extra `question:` / `lookup:` regexes, one per line). The
whole gate answers to the name `ask-gate` in block-disabled.txt.

Anti-loop: a Stop block is attempted at most twice in a row per session.
After two consecutive blocks the gate stands aside (exit 0) rather than pin
the session against the wall — the block message will have been shown twice.

Exit 2 blocks; everything else allows. A crash in this file is an ALLOW:
nothing here is permitted to raise.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT))

RULES_FILE = "ask-rules.txt"
GATE_NAME = "ask-gate"
CHECK_NAMES = ("ask-context", "ask-precedent", "ask-lookup", "ask-fresh-pr")

# A line that puts a decision to the owner. Anchored to phrasing AND to an
# OPEN question: the line must end at its "?" — "Is it merged? Yes - by
# Pedro" answers itself and is a report, not an ask. The first independent
# review of this hook rejected it for blocking exactly such statements
# (an "(a) ... (b)" enumeration with no question anywhere, a quoted copy of
# the owner's own question, a self-answered one), so: text is sanitized
# first (code fences, inline code, block quotes and quoted spans dropped),
# the "(a)/(b)" shape counts only next to an open question line, and
# "waiting on you" alone is no trigger at all ("nothing waiting on you" is
# its commonest use).
QUESTION_PATTERNS = [
    r"(?im)^[^\n?]*\b(shall|should|do you|can you|could you|would you|may i"
    r"|approve|confirm|which|your call|ok to|go[- ]ahead)\b[^\n?]*\?\s*$",
    r"(?i)\b(need(s)? your (yes|word|approval|decision)|yes or no)\b",
]

# "(a) ... (b)" is an ask only in question company (see decide()).
AB_PATTERN = re.compile(r"(?is)\(a\)[^\n]{0,200}\(b\)")

_FENCE = re.compile(r"```.*?```", re.S)
_INLINE_CODE = re.compile(r"`[^`\n]{1,200}`")
_BLOCKQUOTE = re.compile(r"(?m)^\s*>.*$")
_QUOTED = re.compile(r"\"[^\"\n]{1,200}\"|'[^'\n]{1,200}'")


def sanitize(text: str) -> str:
    """Drop the spans that merely MENTION a question: fenced and inline code,
    block quotes, and quoted strings. A quoted copy of the owner's own words
    ("you asked 'did you redeploy?'") must never read as a fresh ask."""
    text = _FENCE.sub(" ", text)
    text = _INLINE_CODE.sub(" ", text)
    text = _BLOCKQUOTE.sub(" ", text)
    return _QUOTED.sub(" ", text)


def open_question_lines(text: str) -> list[str]:
    """Lines that END at their question mark — questions left open."""
    return [ln.strip() for ln in text.splitlines()
            if ln.strip().endswith("?")]

# An ask the agent could have answered with one read call.
LOOKUP_PATTERNS = [
    r"(?i)\b(did you|have you|who (did|ran|merged|deployed|changed|restarted)"
    r"|is (it|this|that) (merged|deployed|live|done|set|green)"
    r"|was (it|this|that) (deployed|merged|run|set))\b",
]

PR_NUMBER = re.compile(r"#(\d{2,6})\b")


def _read_list(path: Path) -> list[str]:
    try:
        return [
            ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
    except OSError:
        return []


def project_root() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    return Path(env) if env else Path.cwd()


def load_rules(root: Path) -> dict | None:
    """None = the project has not opted in; the gate is passive."""
    f = root / ".loopkit" / RULES_FILE
    if not f.exists():
        return None
    extra_q, extra_l = [], []
    for ln in _read_list(f):
        if ln.lower().startswith("question:"):
            extra_q.append(ln.split(":", 1)[1].strip())
        elif ln.lower().startswith("lookup:"):
            extra_l.append(ln.split(":", 1)[1].strip())
    return {
        "question": QUESTION_PATTERNS + extra_q,
        "lookup": LOOKUP_PATTERNS + extra_l,
    }


def disabled_names(root: Path) -> set[str]:
    return set(_read_list(root / ".loopkit" / "block-disabled.txt"))


def _search_any(patterns: list[str], text: str) -> bool:
    for p in patterns:
        try:
            if re.search(p, text):
                return True
        except re.error:
            continue  # a broken project-supplied regex must not lock the gate
    return False


# ---------------------------------------------------------------------------
# transcript: the turn's evidence
# ---------------------------------------------------------------------------

def read_turn(transcript_path: str) -> dict:
    """Entries since the last real user prompt: tool calls and tool results.

    "Real" means a user entry whose content is text typed by a person (or the
    driving process), not a tool_result and not an isMeta loop re-fire. The
    evidence for "a search ran this turn" must come from THIS turn — a search
    run yesterday does not license today's ask.
    """
    turn: dict = {"tool_uses": [], "result_text": ""}
    try:
        lines = Path(transcript_path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return turn
    entries = []
    for ln in lines:
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if isinstance(e, dict):
            entries.append(e)
    start = 0
    for i, e in enumerate(entries):
        if e.get("type") != "user" or e.get("isMeta"):
            continue
        content = (e.get("message") or {}).get("content")
        if isinstance(content, str) and content.strip():
            start = i
        elif isinstance(content, list) and any(
            isinstance(b, dict) and b.get("type") == "text" for b in content
        ):
            start = i
    results: list[str] = []
    for e in entries[start:]:
        content = (e.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for b in content:
            if not isinstance(b, dict):
                continue
            if e.get("type") == "assistant" and b.get("type") == "tool_use":
                turn["tool_uses"].append(
                    {"name": str(b.get("name") or ""), "input": b.get("input") or {}}
                )
            if e.get("type") == "user" and b.get("type") == "tool_result":
                # str(), not json.dumps(): a result that is already a JSON
                # string must keep its quotes bare, or `"number":4321`
                # arrives escaped and the PR-evidence match misses it.
                results.append(str(b.get("content")))
    turn["result_text"] = "\n".join(results)
    return turn


def recall_ran(turn: dict, root: Path) -> bool | None:
    """True/False when the registry can say; None when no registry is configured."""
    try:
        from loopkit_memory import load as load_registry
        reg = load_registry(root)
        if not reg.configured:
            return None
        for tu in turn["tool_uses"]:
            ti = tu["input"] if isinstance(tu["input"], dict) else {}
            if reg.is_recall(tu["name"], ti):
                return True
        return False
    except Exception:
        return None  # a broken registry must not lock the session


def pr_evidence(turn: dict, number: str) -> bool:
    pat = re.compile(
        r"pr\s+(view|checks|status|list)\b[^\n]*\b" + re.escape(number) + r"\b"
        r"|[\"']number[\"']\s*:\s*" + re.escape(number) + r"\b"
    )
    for tu in turn["tool_uses"]:
        if pat.search(json.dumps(tu["input"], default=str)):
            return True
    return bool(pat.search(turn["result_text"]))


# ---------------------------------------------------------------------------
# the decision, pure enough to test by import
# ---------------------------------------------------------------------------

def decide(text: str, rules: dict, disabled: set[str], turn: dict,
           recall: bool | None) -> list[str]:
    """The list of failures. Empty list = the ask may pass."""
    if GATE_NAME in disabled or not text.strip():
        return []
    san = sanitize(text)
    open_q = open_question_lines(san)
    # A lookup ("did you ...?") is a question only while it stands OPEN — a
    # line that answers itself ("Is it merged? Yes - by Pedro") is a report.
    lookup_open = any(_search_any(rules["lookup"], ln) for ln in open_q)
    is_question = (
        _search_any(rules["question"], san)
        or (bool(open_q) and AB_PATTERN.search(san))
        or lookup_open
    )
    if not is_question:
        return []
    low = text.lower()
    fails: list[str] = []

    if "ask-context" not in disabled:
        missing = [lbl for lbl in ("what it is:", "why now:") if lbl not in low]
        if not ("if yes" in low and "if no" in low):
            missing.append('"If yes ... / if no ..."')
        if missing:
            fails.append(
                "ask-context: the ask is missing " + ", ".join(f'"{m}"' if not m.startswith('"') else m for m in missing)
                + ". The owner decides in one read when the ask says what the thing is,"
                  " why it matters now, and what each answer will do."
            )

    if "ask-precedent" not in disabled:
        if "precedent searched:" not in low:
            fails.append(
                'ask-precedent: no "Precedent searched: <queries> -> <what came back>" line.'
                " A month of retrospective rows says the most expensive ask is the one"
                " the owner already answered. Search the rulings, then say what you searched."
            )
        elif recall is False:
            fails.append(
                "ask-precedent: the message SAYS a precedent was searched, but no"
                " recall-shaped tool call ran this turn. Run the search, then ask."
            )

    if "ask-lookup" not in disabled and lookup_open:
        if "checked myself:" not in low:
            fails.append(
                'ask-lookup: this ask is a lookup. Check it yourself first, then either'
                ' drop the question or carry the proof: "Checked myself: <tool> -> <result>".'
            )

    if "ask-fresh-pr" not in disabled:
        stale = [n for n in dict.fromkeys(PR_NUMBER.findall(san))
                 if not pr_evidence(turn, n)]
        if stale:
            fails.append(
                "ask-fresh-pr: #" + ", #".join(stale)
                + " named without a fresh read this turn (gh pr view/checks/status)."
                  " A stale ask has already cost a re-approval that was never needed."
            )
    return fails


# ---------------------------------------------------------------------------
# anti-loop marker
# ---------------------------------------------------------------------------

def _marker(payload: dict) -> Path:
    key = str(payload.get("session_id") or "")
    key = hashlib.sha256(key.encode()).hexdigest()[:16] if key else "nosession"
    d = Path(tempfile.gettempdir()) / f"loopkit-askgate-{key}"
    d.mkdir(parents=True, exist_ok=True)
    return d / "consecutive-blocks"


def _blocks(marker: Path) -> int:
    try:
        return int(marker.read_text().strip() or "0")
    except (OSError, ValueError):
        return 0


# ---------------------------------------------------------------------------

SLACK_TOOL = re.compile(r"(?i)^mcp__.*(slack.*(send|post|schedule)|post_?message)")
TEXT_FIELDS = ("message", "text", "content", "body")


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0
    mode = sys.argv[1] if len(sys.argv) > 1 else "stop"
    root = project_root()
    rules = load_rules(root)
    if rules is None:
        return 0
    disabled = disabled_names(root)
    if GATE_NAME in disabled:
        return 0

    if mode == "tool":
        tool = str(payload.get("tool_name") or "")
        if not SLACK_TOOL.search(tool):
            return 0
        ti = payload.get("tool_input") or {}
        if not isinstance(ti, dict):
            return 0
        text = "\n".join(str(ti.get(f) or "") for f in TEXT_FIELDS)
        turn = read_turn(str(payload.get("transcript_path") or ""))
        fails = decide(text, rules, disabled, turn, recall_ran(turn, root))
        if not fails:
            return 0
        print(
            "BLOCKED — this chat post asks the owner to decide, without the context"
            " the ask gate requires.\n\n  " + "\n  ".join(fails) +
            "\n\nFix the message and send again. Kill switch: the names above in"
            " .loopkit/block-disabled.txt.",
            file=sys.stderr,
        )
        return 2

    # Stop mode: judge the final assistant message.
    marker = _marker(payload)
    transcript = str(payload.get("transcript_path") or "")
    text = final_assistant_text(transcript)
    turn = read_turn(transcript)
    fails = decide(text, rules, disabled, turn, recall_ran(turn, root))
    if not fails:
        try:
            marker.write_text("0")
        except OSError:
            pass
        return 0
    n = _blocks(marker)
    if payload.get("stop_hook_active") and n >= 2:
        try:
            marker.write_text("0")  # re-arm: the NEXT bad ask gets its two shows
        except OSError:
            pass
        return 0  # shown twice already; standing aside beats a pinned session
    try:
        marker.write_text(str(n + 1))
    except OSError:
        pass
    print(
        "BLOCKED — the message that was about to end this turn asks the owner to"
        " decide, without the context the ask gate requires.\n\n  "
        + "\n  ".join(fails) +
        "\n\nRewrite the ask (or drop it, if the answer is already on record)."
        " Kill switch: the names above in .loopkit/block-disabled.txt.",
        file=sys.stderr,
    )
    return 2


def final_assistant_text(transcript_path: str) -> str:
    try:
        lines = Path(transcript_path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    last = ""
    for ln in lines:
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("type") != "assistant":
            continue
        content = (e.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        texts = [str(b.get("text") or "") for b in content
                 if isinstance(b, dict) and b.get("type") == "text"]
        if any(t.strip() for t in texts):
            last = "\n".join(texts)
    return last


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
