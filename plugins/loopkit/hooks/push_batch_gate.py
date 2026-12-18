#!/usr/bin/env python3
"""push_batch_gate.py — a branch is pushed once per batch, not once per task.

Owner rule (adopting project CLAUDE.md, 2026-09-06): "Push ONCE per batch, never per
task. Commit locally as each task lands; push when the batch is done and the
gates have run on the whole of it. Twelve pushes to `payments` in one day is a
stream of half-states, not a history." It was prose. Owner, 18 Dec 2026:
"Rules should never be skipped."

A hook cannot see where a batch ends, so it enforces the measurable part: the
same branch of the same repository is not pushed again within WINDOW minutes of
its last SUCCESSFUL push, from any session on this machine.

  PostToolUse (Bash): when the output of a `git push` shows a ref update
    (`abc..def  x -> x`, `* [new branch]  x -> x`), record repo+branch+time.
    A failed, rejected or "Everything up-to-date" push records nothing, so a
    retry (SSH failed, try HTTPS) is never blocked.
  PreToolUse (Bash): a `git push` naming (or defaulting to) a recorded
    repo+branch inside the window is refused with the minutes left.

Window: `.loopkit/push-batch-minutes` in the project (an integer, 0 = off).
Opt-in: with no such file the gate is off. An unreadable or non-integer file
means the default, 20. Repo = the git toplevel of the directory the push runs in (`-C`,
a leading `cd`, or the session cwd). Fails open on an internal error.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time

DEFAULT_MIN = 20
STATE = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR", os.path.expanduser("~/.claude")), "state", "push-batch")
UPDATE_RE = re.compile(r"^\s*(?:[+*!=-]|\s)?\s*(?:[0-9a-f]+\.\.\.?[0-9a-f]+|\[new branch\]|\[new tag\])\s+\S+\s+->\s+(\S+)", re.M)


def project_dir(data):
    return os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()


def window_s(pdir):
    p = os.path.join(pdir, ".loopkit", "push-batch-minutes")
    if not os.path.isfile(p):
        return 0  # opt-in: no file, no gate
    try:
        return max(0, int(open(p).read().strip())) * 60
    except Exception:
        return DEFAULT_MIN * 60


def tokens(text):
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>")
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return text.split()


def git(cwd, *args):
    try:
        return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=3).stdout.strip()
    except Exception:
        return ""


def pushes(cmd, cwd):
    """Yield (repo_toplevel, [dst branches]) for each `git push` in the command."""
    seps = {";", "&&", "||", "|", "&", "(", ")"}
    segs, cur = [], []
    for t in tokens(cmd):
        if t in seps:
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        segs.append(cur)
    here = cwd
    for seg in segs:
        if seg[0] == "cd" and len(seg) > 1:
            here = os.path.join(here, os.path.expanduser(seg[1]))
            continue
        i = 0
        while i < len(seg) and re.match(r"^[A-Za-z_]\w*=", seg[i]):
            i += 1
        s = seg[i:]
        if not s or os.path.basename(s[0]) != "git":
            continue
        j, d = 1, here
        while j < len(s) and s[j].startswith("-"):
            if s[j] == "-C" and j + 1 < len(s):
                d = os.path.join(here, os.path.expanduser(s[j + 1]))
                j += 2
            elif s[j] == "-c" and j + 1 < len(s):
                j += 2
            else:
                j += 1
        if j >= len(s) or s[j] != "push":
            continue
        args = s[j + 1:]
        pos, k = [], 0
        while k < len(args):
            a = args[k]
            if a in ("-o", "--push-option", "--repo", "--receive-pack", "--exec"):
                k += 2
                continue
            if not a.startswith("-"):
                pos.append(a)
            k += 1
        refspecs = pos[1:]
        top = git(d, "rev-parse", "--show-toplevel") or d
        if not refspecs:
            br = git(d, "symbolic-ref", "--quiet", "--short", "HEAD")
            yield top, [br] if br else []
            continue
        dsts = []
        for r in refspecs:
            r = r.lstrip("+")
            dst = r.split(":", 1)[1] if ":" in r else r
            if dst == "HEAD":
                dst = git(d, "symbolic-ref", "--quiet", "--short", "HEAD")
            dst = re.sub(r"^refs/heads/", "", dst)
            if dst:
                dsts.append(dst)
        yield top, dsts


def load():
    os.makedirs(STATE, exist_ok=True)
    try:
        return json.load(open(os.path.join(STATE, "pushes.json")))
    except Exception:
        return {}


def save(marks):
    json.dump(marks, open(os.path.join(STATE, "pushes.json"), "w"))


def main():
    data = json.load(sys.stdin)
    if data.get("tool_name") != "Bash":
        return 0
    cmd = str((data.get("tool_input") or {}).get("command") or "")
    if not re.search(r"\bpush\b", cmd):
        return 0
    cwd = data.get("cwd") or project_dir(data)
    marks = load()
    event = data.get("hook_event_name") or ("PostToolUse" if "tool_response" in data else "PreToolUse")
    if event == "PostToolUse":
        resp = data.get("tool_response")
        out = json.dumps(resp) if not isinstance(resp, str) else resp
        out = out.replace("\\n", "\n")
        updated = {re.sub(r"^refs/heads/", "", m.group(1)) for m in UPDATE_RE.finditer(out)}
        if not updated:
            return 0
        now = time.time()
        for top, dsts in pushes(cmd, cwd):
            for b in set(dsts) & updated or updated:
                marks[f"{top}::{b}"] = now
        save(marks)
        return 0
    win = window_s(project_dir(data))
    if not win:
        return 0
    now = time.time()
    hits = []
    for top, dsts in pushes(cmd, cwd):
        for b in dsts:
            last = marks.get(f"{top}::{b}")
            if last and now - last < win:
                hits.append((b, int((win - (now - last)) // 60) + 1))
    if not hits:
        return 0
    names = ", ".join(f"{b} (wait {m} min)" for b, m in hits)
    sys.stderr.write(
        "PUSH-BATCH GATE (CLAUDE.md, owner 2026-09-06: \"Push ONCE per batch, never per task ... Twelve pushes to "
        f"`payments` in one day is a stream of half-states\"): {names} was pushed less than {win // 60} min ago. "
        "Keep committing locally, run the gates on the whole batch, and push once when the batch is done. "
        "(Window: .loopkit/push-batch-minutes; a failed push is never counted, so a retry is not blocked.)\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
