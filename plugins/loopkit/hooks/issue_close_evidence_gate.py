#!/usr/bin/env python3
"""issue_close_evidence_gate.py — PreToolUse: closing an issue as done needs the commit and the proof it shipped.

Owner rule (adopting project CLAUDE.md, corrected 2026-09-07): "When you close one by
hand, cite the commit AND prove it shipped (`git merge-base --is-ancestor <sha>
<remote head>`) in the close comment — a closure with no evidence is a guess
with a green checkmark." It was prose. Owner, 18 Dec 2026: "Rules should never
be skipped."

Blocks a COMPLETED close unless the evidence is there:
  * `gh issue close N -c/--comment "<text>"`: the text carries a commit SHA
    (7-40 hex) and the word "ancestor" (the merge-base proof);
  * otherwise, an evidence comment on the same issue earlier in this session:
    `gh issue comment N --body/-b "<text>"` or the GitHub MCP add_issue_comment,
    with the same SHA + "ancestor" content (recorded when it is sent);
  * GitHub MCP issue_write / update_issue with state "closed" follows the same
    rule (it has no comment field, so the comment must come first).
A close as "not planned" or as a duplicate is not a claim that work shipped and
is not gated. Fails open on an internal error.
"""
import json
import os
import re
import shlex
import sys
import time

STATE = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR", os.path.expanduser("~/.claude")), "state", "issue-close-evidence")
SHA_RE = re.compile(r"\b[0-9a-f]{7,40}\b")
PROOF_RE = re.compile(r"ancestor", re.I)
NUM_RE = re.compile(r"(?:^|/issues/|#)(\d+)$")


def evidence(text):
    t = text or ""
    return bool(SHA_RE.search(t) and PROOF_RE.search(t))


def tokens(text):
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>")
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return text.split()


def segments(cmd):
    seps = {";", "&&", "||", "|", "&", "(", ")"}
    cur = []
    for t in tokens(cmd):
        if t in seps:
            if cur:
                yield cur
            cur = []
        else:
            cur.append(t)
    if cur:
        yield cur


def issue_num(tok):
    m = NUM_RE.search(tok or "")
    return m.group(1) if m else None


def parse_gh_issue(seg):
    """-> (verb, number, text, reason, repo) for `gh issue close|comment`, else None."""
    i = 0
    while i < len(seg) and re.match(r"^[A-Za-z_]\w*=", seg[i]):
        i += 1
    s = seg[i:]
    if len(s) < 3 or os.path.basename(s[0]) != "gh" or s[1] != "issue" or s[2] not in ("close", "comment"):
        return None
    verb, args = s[2], s[3:]
    num = text = reason = repo = None
    dup = False
    j = 0
    while j < len(args):
        a = args[j]
        nxt = args[j + 1] if j + 1 < len(args) else None
        if a in ("-c", "--comment", "-b", "--body") and nxt is not None:
            text = nxt
            j += 2
            continue
        if a.startswith(("--comment=", "--body=")):
            text = a.split("=", 1)[1]
        elif a in ("-r", "--reason") and nxt is not None:
            reason = nxt.lower()
            j += 2
            continue
        elif a.startswith("--reason="):
            reason = a.split("=", 1)[1].lower()
        elif a in ("--duplicate-of",) or a.startswith("--duplicate-of="):
            dup = True
            if a == "--duplicate-of":
                j += 2
                continue
        elif a in ("-R", "--repo") and nxt is not None:
            repo = nxt.lower()
            j += 2
            continue
        elif not a.startswith("-") and num is None:
            num = issue_num(a)
        j += 1
    if dup:
        reason = "duplicate"
    return verb, num, text, reason, repo


def main():
    data = json.load(sys.stdin)
    sid = re.sub(r"[^A-Za-z0-9_.-]", "_", str(data.get("session_id") or "nosession"))
    tool = str(data.get("tool_name") or "")
    tin = data.get("tool_input") or {}
    os.makedirs(STATE, exist_ok=True)
    path = os.path.join(STATE, sid + ".json")
    try:
        marks = json.load(open(path))
    except Exception:
        marks = {}

    def save():
        json.dump(marks, open(path, "w"))

    blocked = []
    if tool == "Bash":
        for seg in segments(str(tin.get("command") or "")):
            p = parse_gh_issue(seg)
            if not p or not p[1]:
                continue
            verb, num, text, reason, _repo = p
            if verb == "comment":
                if evidence(text):
                    marks[num] = time.time()
                    save()
                continue
            if reason and ("not" in reason or "dup" in reason):
                continue
            if evidence(text) or num in marks:
                continue
            blocked.append(num)
    elif re.search(r"add_issue_comment$", tool):
        num = str(tin.get("issue_number") or "")
        if num and evidence(str(tin.get("body") or "")):
            marks[num] = time.time()
            save()
        return 0
    elif re.search(r"(issue_write|update_issue)$", tool):
        if str(tin.get("state") or "").lower() != "closed":
            return 0
        reason = str(tin.get("state_reason") or "").lower()
        if "not_planned" in reason or "duplicate" in reason:
            return 0
        num = str(tin.get("issue_number") or "")
        if num and num not in marks:
            blocked.append(num)
    if not blocked:
        return 0
    sys.stderr.write(
        "ISSUE-CLOSE GATE (CLAUDE.md: \"cite the commit AND prove it shipped (`git merge-base --is-ancestor <sha> "
        "<remote head>`) in the close comment — a closure with no evidence is a guess with a green checkmark\"): "
        f"issue(s) {', '.join('#' + n for n in blocked)} would close as done with no evidence. Run "
        "`git merge-base --is-ancestor <sha> <remote>/<branch> && echo shipped`, then close with "
        "`gh issue close N -c \"Fixed by <sha>; <sha> is an ancestor of <remote>/<branch> (merge-base --is-ancestor: shipped)\"`. "
        "A close as not planned or duplicate is not gated.\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
